/* Report the actual Qt output's refresh rate. Device geometry is supplied
 * separately from an explicitly selected, unchanged Apple device profile. */
#include <QGuiApplication>
#include <QScreen>
#include <QJsonDocument>
#include <QJsonObject>
#include <cmath>
#include <cstdio>

int main(int argc, char **argv)
{
    QGuiApplication app(argc, argv);
    QScreen *screen = app.primaryScreen();
    if (!screen) return 2;
    double hz = screen->refreshRate();
    bool available = std::isfinite(hz) && hz >= 30 && hz <= 1000;
    QJsonObject value{{"screen_name", screen->name()},
                      {"screen_width", screen->size().width()},
                      {"screen_height", screen->size().height()},
                      {"refresh_hz", hz}, {"refresh_available", available},
                      {"refresh_centihz", available ? int(std::llround(hz * 100)) : 0},
                      {"qt_platform", QGuiApplication::platformName()},
                      {"refresh_source", "QScreen::refreshRate"}};
    QByteArray bytes = QJsonDocument(value).toJson(QJsonDocument::Compact);
    std::printf("%s\n", bytes.constData());
    return available ? 0 : 3;
}
