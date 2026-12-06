#include "protocol.h"
#include "input_protocol.h"

#include <QApplication>
#include <QCommandLineParser>
#include <QCryptographicHash>
#include <QFile>
#include <QImage>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLocalServer>
#include <QLocalSocket>
#include <QPainter>
#include <QMouseEvent>
#include <QKeyEvent>
#include <QSet>
#include <QTimer>
#include <QWidget>
#include <cstdio>
#include <memory>
#include <functional>

class DisplayWindow : public QWidget {
public:
    QImage frame;
    bool diagnostic = false;
    bool reportPaint = false;
    uint64_t frameSequence = 0, paintCount = 0;
    QByteArray frameRgbaHash;
    // Non-empty while the shown frame is from a producer that disconnected.
    QString staleReason;
    std::function<void(uint32_t, double, double, uint32_t, uint32_t)> input;
    bool touchDown = false;
    QPointF lastTouch;
    QSet<uint32_t> heldKeys;
    QSet<uint32_t> heldButtons;

    DisplayWindow() {
        setWindowTitle("iOS runtime display - waiting for framebuffer");
        resize(480, 800);
        setFocusPolicy(Qt::StrongFocus);
    }

protected:
    QRect frameRectangle() const {
        QSize fitted = frame.size().scaled(size(), Qt::KeepAspectRatio);
        return QRect(QPoint((width() - fitted.width()) / 2,
                            (height() - fitted.height()) / 2), fitted);
    }
    bool touchPosition(QPoint position, bool clamp, QPointF &normalized) const {
        if (frame.isNull()) return false;
        QRect destination = frameRectangle();
        if (!clamp && !destination.contains(position)) return false;
        normalized = QPointF(qBound(0.0, (position.x() - destination.x()) / double(destination.width()), 1.0),
                             qBound(0.0, (position.y() - destination.y()) / double(destination.height()), 1.0));
        return true;
    }
    static uint32_t keyboardUsage(int key) {
        if (key >= Qt::Key_A && key <= Qt::Key_Z) return 4 + key - Qt::Key_A;
        if (key >= Qt::Key_1 && key <= Qt::Key_9) return 30 + key - Qt::Key_1;
        switch (key) {
        case Qt::Key_0: return 39; case Qt::Key_Return: case Qt::Key_Enter: return 40;
        case Qt::Key_Escape: return 41; case Qt::Key_Backspace: return 42;
        case Qt::Key_Tab: return 43; case Qt::Key_Space: return 44;
        case Qt::Key_Minus: return 45; case Qt::Key_Equal: return 46;
        case Qt::Key_BracketLeft: return 47; case Qt::Key_BracketRight: return 48;
        case Qt::Key_Backslash: return 49; case Qt::Key_Semicolon: return 51;
        case Qt::Key_Apostrophe: return 52; case Qt::Key_QuoteLeft: return 53;
        case Qt::Key_Comma: return 54; case Qt::Key_Period: return 55; case Qt::Key_Slash: return 56;
        case Qt::Key_Delete: return 76; case Qt::Key_Right: return 79; case Qt::Key_Left: return 80;
        case Qt::Key_Down: return 81; case Qt::Key_Up: return 82;
        case Qt::Key_Control: return 224; case Qt::Key_Shift: return 225;
        case Qt::Key_Alt: return 226; case Qt::Key_Meta: return 227;
        default: return 0;
        }
    }
    static bool buttonSource(int key, uint32_t &source) {
        if (key == Qt::Key_Home) { source = XSIM_BUTTON_HOME; return true; }
        return false;
    }
    void mousePressEvent(QMouseEvent *event) override {
        if (event->button() != Qt::LeftButton || !input || touchDown ||
            !touchPosition(event->pos(), false, lastTouch)) return;
        touchDown = true;
        input(XSIM_INPUT_TOUCH, lastTouch.x(), lastTouch.y(), 0, XSIM_INPUT_DOWN);
    }
    void mouseMoveEvent(QMouseEvent *event) override {
        if (!input || !touchDown || !touchPosition(event->pos(), true, lastTouch)) return;
        input(XSIM_INPUT_TOUCH, lastTouch.x(), lastTouch.y(), 0, XSIM_INPUT_MOVE);
    }
    void mouseReleaseEvent(QMouseEvent *event) override {
        if (event->button() != Qt::LeftButton || !input || !touchDown ||
            !touchPosition(event->pos(), true, lastTouch)) return;
        touchDown = false;
        input(XSIM_INPUT_TOUCH, lastTouch.x(), lastTouch.y(), 0, XSIM_INPUT_UP);
    }
    void keyPressEvent(QKeyEvent *event) override {
        uint32_t button = 0;
        if (buttonSource(event->key(), button)) {
            if (!input || event->isAutoRepeat() || heldButtons.contains(button)) return;
            heldButtons.insert(button);
            input(XSIM_INPUT_BUTTON, 0, 0, button, XSIM_INPUT_DOWN);
            return;
        }
        uint32_t usage = keyboardUsage(event->key());
        if (!input || event->isAutoRepeat() || !usage || heldKeys.contains(usage)) return;
        heldKeys.insert(usage);
        input(XSIM_INPUT_KEYBOARD, 0, 0, usage, XSIM_INPUT_DOWN);
    }
    void keyReleaseEvent(QKeyEvent *event) override {
        uint32_t button = 0;
        if (buttonSource(event->key(), button)) {
            if (!input || event->isAutoRepeat() || !heldButtons.remove(button)) return;
            input(XSIM_INPUT_BUTTON, 0, 0, button, XSIM_INPUT_UP);
            return;
        }
        uint32_t usage = keyboardUsage(event->key());
        if (!input || event->isAutoRepeat() || !heldKeys.remove(usage)) return;
        input(XSIM_INPUT_KEYBOARD, 0, 0, usage, XSIM_INPUT_UP);
    }
    void focusOutEvent(QFocusEvent *) override {
        if (input) {
            if (touchDown) input(XSIM_INPUT_TOUCH, lastTouch.x(), lastTouch.y(), 0, XSIM_INPUT_UP);
            for (uint32_t usage : heldKeys) input(XSIM_INPUT_KEYBOARD, 0, 0, usage, XSIM_INPUT_UP);
            for (uint32_t button : heldButtons) input(XSIM_INPUT_BUTTON, 0, 0, button, XSIM_INPUT_UP);
        }
        touchDown = false; heldKeys.clear(); heldButtons.clear();
    }
    void paintEvent(QPaintEvent *) override {
        QPainter painter(this);
        painter.fillRect(rect(), Qt::black);
        if (frame.isNull()) {
            painter.setPen(Qt::white);
            painter.drawText(rect(), Qt::AlignCenter, "Waiting for a runtime framebuffer");
            return;
        }
        painter.drawImage(frameRectangle(), frame);
        if (!staleReason.isEmpty()) {
            painter.fillRect(rect(), QColor(0, 0, 0, 160));
            painter.setPen(Qt::white);
            painter.drawText(rect(), Qt::AlignCenter | Qt::TextWordWrap, staleReason);
        }
        const bool ended = painter.end();
        if (reportPaint) {
            std::fprintf(stderr, "Qt paint observation: sequence=%llu rgba_sha256=%s count=%llu painter_end=%d stale=%d diagnostic=%d\n",
                static_cast<unsigned long long>(frameSequence), frameRgbaHash.constData(),
                static_cast<unsigned long long>(++paintCount), ended, !staleReason.isEmpty(), diagnostic);
            std::fflush(stderr);
        }
    }
};

int main(int argc, char **argv) {
    QApplication app(argc, argv);
    QCommandLineParser options;
    options.setApplicationDescription("Displays frames exported from a Darwin IOSurface");
    options.addHelpOption();
    options.addOptions({
        {QStringList{"s", "socket"}, "Unix socket path", "path"},
        {"input-socket", "Unix socket for the actual Darwin Indigo sender", "path"},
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
    window.reportPaint = options.isSet("report");
    QLocalServer inputServer;
    QLocalSocket *inputSocket = nullptr;
    uint64_t inputSequence = 0;
    if (options.isSet("input-socket")) {
        inputServer.setSocketOptions(QLocalServer::UserAccessOption);
        if (!inputServer.listen(options.value("input-socket"))) {
            std::fprintf(stderr, "Cannot listen for input: %s\n", qPrintable(inputServer.errorString())); return 2;
        }
        QObject::connect(&inputServer, &QLocalServer::newConnection, &app, [&] {
            QLocalSocket *peer = inputServer.nextPendingConnection();
            if (inputSocket) { peer->abort(); peer->deleteLater(); return; }
            inputSocket = peer;
            window.input = [&, peer](uint32_t type, double x, double y, uint32_t code, uint32_t state) {
                if (!inputSocket) return;
                if (inputSocket->bytesToWrite() > 64 * 1024) {
                    std::fprintf(stderr, "Indigo input channel exceeded its bounded queue\n");
                    QTimer::singleShot(0, peer, [peer] { peer->abort(); });
                    return;
                }
                unsigned char bytes[XSIM_INPUT_SIZE] = {0};
                xsim_write_u32(bytes, XSIM_INPUT_MAGIC); xsim_write_u32(bytes + 4, XSIM_INPUT_VERSION);
                xsim_write_u32(bytes + 8, XSIM_INPUT_SIZE); xsim_write_u32(bytes + 12, type);
                xsim_write_u64(bytes + 16, ++inputSequence);
                union { double value; uint64_t bits; } horizontal = {x}, vertical = {y};
                xsim_write_u64(bytes + 24, horizontal.bits); xsim_write_u64(bytes + 32, vertical.bits);
                xsim_write_u32(bytes + 40, code); xsim_write_u32(bytes + 44, state);
                if (inputSocket->write(reinterpret_cast<const char *>(bytes), sizeof(bytes)) != sizeof(bytes))
                    QTimer::singleShot(0, peer, [peer] { peer->abort(); });
                std::fprintf(stderr, "Qt input emitted: sequence=%llu type=%u state=%u code=%u\n", static_cast<unsigned long long>(inputSequence), type, state, code);
            };
            QObject::connect(peer, &QLocalSocket::disconnected, &app, [&, peer] {
                window.input = {}; window.touchDown = false; window.heldKeys.clear(); window.heldButtons.clear();
                inputSocket = nullptr; peer->deleteLater();
            });
            std::fprintf(stderr, "Darwin Indigo input sender connected\n");
        });
    }
    window.show();
    bool connected = false;
    QObject::connect(&server, &QLocalServer::newConnection, &app, [&] {
        QLocalSocket *socket = server.nextPendingConnection();
        if (connected) { socket->abort(); socket->deleteLater(); return; }
        connected = true;
        if (!window.staleReason.isEmpty()) {
            std::fprintf(stderr, "Producer reconnected; last frame stays stale until a new frame\n");
            window.staleReason = "Producer reconnected\nLast frame is stale until a new frame arrives";
            window.update();
        }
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
                window.staleReason.clear();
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
                    const QByteArray payloadHash = QCryptographicHash::hash(
                        QByteArray(reinterpret_cast<const char *>(pixels), static_cast<int>(bytes)), QCryptographicHash::Sha256).toHex();
                    const QImage rgba = window.frame.convertToFormat(QImage::Format_RGBA8888);
                    const QByteArray rgbaHash = QCryptographicHash::hash(
                        QByteArray(reinterpret_cast<const char *>(rgba.constBits()), rgba.bytesPerLine() * rgba.height()), QCryptographicHash::Sha256).toHex();
                    window.frameSequence = sequence;
                    window.frameRgbaHash = rgbaHash;
                    QJsonObject report{{"width", static_cast<int>(width)},
                        {"height", static_cast<int>(height)}, {"bytes_per_row", static_cast<int>(stride)},
                        {"pixel_format", QString::number(format, 16)},
                        {"sequence", QString::number(sequence)}, {"diagnostic", window.diagnostic},
                        {"payload_sha256", QString::fromLatin1(payloadHash)}, {"rgba_sha256", QString::fromLatin1(rgbaHash)},
                        {"received_frames", QString::number(receivedFrames)},
                        {"simulator_boot_verified", false}};
                    std::fprintf(stderr, "Qt frame provenance: sequence=%llu payload_sha256=%s rgba_sha256=%s\n",
                        static_cast<unsigned long long>(sequence), payloadHash.constData(), rgbaHash.constData());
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
        // Scoped to the window: server teardown after exec() disconnects sockets
        // once the window is gone.
        QObject::connect(socket, &QLocalSocket::disconnected, &window, [&, socket, buffer] {
            if (!buffer->isEmpty()) {
                std::fprintf(stderr, "Producer disconnected with an incomplete frame\n");
                app.exit(3);
            } else if (!window.frame.isNull()) {
                std::fprintf(stderr, "Producer disconnected; marking the last frame stale\n");
                window.staleReason = "Producer disconnected\nLast frame is stale";
                window.update();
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
    inputServer.close();
    return result;
}
