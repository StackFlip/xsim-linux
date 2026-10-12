#include "protocol.h"

#include <QApplication>
#include <QCommandLineParser>
#include <QFile>
#include <QImage>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLocalServer>
#include <QLocalSocket>
#include <QPainter>
#include <QTimer>
#include <QWidget>
#include <cstdio>
#include <memory>

class DisplayWindow : public QWidget {
public:
    QImage frame;
    bool diagnostic = false;

    DisplayWindow() {
        setWindowTitle("iOS runtime display - waiting for framebuffer");
        resize(480, 800);
    }

protected:
    void paintEvent(QPaintEvent *) override {
        QPainter painter(this);
        painter.fillRect(rect(), Qt::black);
        if (frame.isNull()) {
            painter.setPen(Qt::white);
            painter.drawText(rect(), Qt::AlignCenter, "Waiting for a runtime framebuffer");
            return;
        }
        QSize fitted = frame.size().scaled(size(), Qt::KeepAspectRatio);
        QRect destination(QPoint((width() - fitted.width()) / 2,
                                 (height() - fitted.height()) / 2), fitted);
        painter.drawImage(destination, frame);
    }
};

int main(int argc, char **argv) {
    QApplication app(argc, argv);
    QCommandLineParser options;
    options.setApplicationDescription("Displays frames exported from a Darwin IOSurface");
    options.addHelpOption();
    options.addOptions({
        {QStringList{"s", "socket"}, "Unix socket path", "path"},
        {"save-frame", "Save the latest received framebuffer as PNG", "path"},
        {"report", "Write JSON describing the latest received framebuffer", "path"},
        {"exit-after-frame", "Exit after receiving and saving the first frame"},
        {"exit-after-frames", "Exit after receiving this many frames", "count", "0"},
        {"timeout", "Exit if no frame arrives within this many seconds", "seconds", "0"},
    });
    options.process(app);
    bool countValid = false;
    uint64_t exitAfter = options.value("exit-after-frames").toUInt(&countValid);
    if (!countValid || (options.isSet("exit-after-frame") && options.isSet("exit-after-frames"))) {
        std::fprintf(stderr, "Invalid frame count options\n");
        return 2;
    }
    if (options.isSet("exit-after-frame")) exitAfter = 1;
    uint64_t receivedFrames = 0;
    QString path = options.value("socket");
    if (path.isEmpty()) {
        std::fprintf(stderr, "--socket is required\n");
        return 2;
    }
    QLocalServer server;
    server.setSocketOptions(QLocalServer::UserAccessOption);
    if (!server.listen(path)) {
        std::fprintf(stderr, "Cannot listen: %s\n", qPrintable(server.errorString()));
        return 2;
    }
    DisplayWindow window;
    window.show();
    bool connected = false;
    QObject::connect(&server, &QLocalServer::newConnection, &app, [&] {
        QLocalSocket *socket = server.nextPendingConnection();
        if (connected) { socket->abort(); socket->deleteLater(); return; }
        connected = true;
        socket->setReadBufferSize(XSIM_FRAME_MAX_BYTES + XSIM_FRAME_HEADER_SIZE);
        auto buffer = std::make_shared<QByteArray>();
        auto lastSequence = std::make_shared<uint64_t>(0);
        auto haveSequence = std::make_shared<bool>(false);
        QObject::connect(socket, &QLocalSocket::readyRead, &app,
            [&, socket, buffer, lastSequence, haveSequence] {
            buffer->append(socket->readAll());
            for (;;) {
                if (buffer->size() < static_cast<int>(XSIM_FRAME_HEADER_SIZE)) return;
                auto h = reinterpret_cast<const unsigned char *>(buffer->constData());
                uint32_t flags = xsim_read_u32(h + 12);
                uint64_t sequence = xsim_read_u64(h + 16);
                uint32_t width = xsim_read_u32(h + 24), height = xsim_read_u32(h + 28);
                uint32_t stride = xsim_read_u32(h + 32), format = xsim_read_u32(h + 36);
                uint64_t bytes = xsim_read_u64(h + 40);
                bool valid = xsim_read_u32(h) == XSIM_FRAME_MAGIC &&
                    xsim_read_u32(h + 4) == XSIM_FRAME_VERSION &&
                    xsim_read_u32(h + 8) == XSIM_FRAME_HEADER_SIZE &&
                    !(flags & ~XSIM_FRAME_DIAGNOSTIC) && width && height &&
                    width <= XSIM_FRAME_MAX_DIMENSION && height <= XSIM_FRAME_MAX_DIMENSION &&
                    static_cast<uint64_t>(stride) >= static_cast<uint64_t>(width) * 4 &&
                    bytes == static_cast<uint64_t>(stride) * height &&
                    bytes <= XSIM_FRAME_MAX_BYTES &&
                    (format == XSIM_FRAME_BGRA || format == XSIM_FRAME_RGBA) &&
                    (!*haveSequence || sequence > *lastSequence);
                if (!valid) {
                    std::fprintf(stderr, "Rejected invalid framebuffer header\n");
                    app.exit(3);
                    return;
                }
                uint64_t messageSize = XSIM_FRAME_HEADER_SIZE + bytes;
                if (static_cast<uint64_t>(buffer->size()) < messageSize) return;
                const auto *pixels = reinterpret_cast<const unsigned char *>(buffer->constData()) +
                                     XSIM_FRAME_HEADER_SIZE;
                QImage image(pixels, static_cast<int>(width), static_cast<int>(height),
                    static_cast<int>(stride), format == XSIM_FRAME_BGRA ?
                    QImage::Format_ARGB32 : QImage::Format_RGBA8888);
                window.frame = image.copy();
                window.diagnostic = flags & XSIM_FRAME_DIAGNOSTIC;
                window.setWindowTitle(window.diagnostic ? "IOSurface transport diagnostic" :
                                      "iOS runtime display");
                window.update();
                *lastSequence = sequence;
                *haveSequence = true;
                ++receivedFrames;
                if (options.isSet("save-frame") && !window.frame.save(options.value("save-frame"))) {
                    std::fprintf(stderr, "Could not save framebuffer\n");
                    app.exit(4);
                    return;
                }
                if (options.isSet("report")) {
                    QJsonObject report{{"width", static_cast<int>(width)},
                        {"height", static_cast<int>(height)}, {"bytes_per_row", static_cast<int>(stride)},
                        {"pixel_format", QString::number(format, 16)},
                        {"sequence", QString::number(sequence)}, {"diagnostic", window.diagnostic},
                        {"received_frames", QString::number(receivedFrames)},
                        {"simulator_boot_verified", false}};
                    QFile output(options.value("report"));
                    if (!output.open(QIODevice::WriteOnly) ||
                        output.write(QJsonDocument(report).toJson()) < 0) {
                        std::fprintf(stderr, "Could not write framebuffer report\n");
                        app.exit(4);
                        return;
                    }
                }
                buffer->remove(0, static_cast<int>(messageSize));
                if (exitAfter && receivedFrames >= exitAfter) { app.quit(); return; }
            }
        });
        QObject::connect(socket, &QLocalSocket::disconnected, &app, [&, socket, buffer] {
            if (!buffer->isEmpty()) {
                std::fprintf(stderr, "Producer disconnected with an incomplete frame\n");
                app.exit(3);
            }
            connected = false;
            socket->deleteLater();
        });
    });
    bool timeoutValid;
    double timeout = options.value("timeout").toDouble(&timeoutValid);
    if (!timeoutValid || timeout < 0 || timeout > 86400) {
        std::fprintf(stderr, "Invalid --timeout\n");
        return 2;
    }
    if (timeout > 0) QTimer::singleShot(static_cast<int>(timeout * 1000), &app, [&] {
        if (window.frame.isNull() || (exitAfter && receivedFrames < exitAfter)) {
            std::fprintf(stderr, "Expected runtime framebuffers did not arrive\n");
            app.exit(5);
        }
    });
    int result = app.exec();
    server.close();
    return result;
}
