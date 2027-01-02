#include "automation.hpp"

#include "entry_model.hpp"
#include "launcher.hpp"

#include <QCoreApplication>
#include <QDir>
#include <QElapsedTimer>
#include <QFile>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QQmlApplicationEngine>
#include <QQuickWindow>
#include <QTextStream>
#include <QTimer>
#include <QUrl>

#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <memory>

namespace nl {
namespace {
std::atomic<int> qml_warnings{0};

void automation_message(QtMsgType type, const QMessageLogContext& context, const QString& message) {
    const char* name = "debug";
    switch (type) {
    case QtInfoMsg: name = "info"; break;
    case QtWarningMsg: name = "warning"; break;
    case QtCriticalMsg: name = "critical"; break;
    case QtFatalMsg: name = "fatal"; break;
    default: break;
    }
    const bool from_qml = message.contains(QLatin1String("qrc:/")) || message.contains(QLatin1String(".qml")) ||
                          (context.file != nullptr && QByteArray(context.file).endsWith(".qml"));
    if (type != QtDebugMsg && type != QtInfoMsg && from_qml) ++qml_warnings;
    std::fprintf(stderr, "qt %s: %s\n", name, message.toUtf8().constData());
    std::fflush(stderr);
    if (type == QtFatalMsg) std::abort();
}
QTextStream& out() {
    static QTextStream stream(stdout);
    return stream;
}
QQuickWindow* window_of(QQmlApplicationEngine& engine) {
    const auto roots = engine.rootObjects();
    return roots.isEmpty() ? nullptr : qobject_cast<QQuickWindow*>(roots.first());
}
} // namespace

void install_automation_message_handler() { qInstallMessageHandler(automation_message); }

Automation::Automation(Launcher& launcher, QQmlApplicationEngine& engine, AutomationOptions options, QObject* parent)
    : QObject(parent), launcher_(launcher), engine_(engine), options_(std::move(options)) {
    pages_ = {QStringLiteral("home"), QStringLiteral("library"), QStringLiteral("library-detail"), QStringLiteral("library-list"),
              QStringLiteral("firmware"), QStringLiteral("settings"), QStringLiteral("about")};
}

void Automation::start() {
    out() << "automation: data directory " << QDir::toNativeSeparators(launcher_.dataDir()) << Qt::endl;
    wait_idle([this] {
        const int entries = launcher_.gameCount() + launcher_.firmware()->count();
        out() << "automation: loaded " << entries << " entries (" << launcher_.gameCount() << " games)" << Qt::endl;
        const QString word = QCoreApplication::translate("Main", "Library");
        if ((launcher_.language() == QLatin1String("pt-BR") && word == QLatin1String("Library")) ||
            (launcher_.language() == QLatin1String("en") && word != QLatin1String("Library")))
            fail(QStringLiteral("the saved language was not applied"));
        if (!launcher_.toolchain().value(QStringLiteral("pythonReady")).toBool())
            fail(QStringLiteral("Python was not found: ") + launcher_.toolchain().value(QStringLiteral("problem")).toString());
        if (!options_.imports.isEmpty()) launcher_.importPaths(options_.imports);
        wait_idle([this] {
            check_saves();
            step();
        });
    });
}

// Battery-save export/import and keyboard bindings, against the CLI data directory.
void Automation::check_saves() {
    const QString id = launcher_.games()->idAt(0);
    const QDir work(QDir(launcher_.dataDir()).filePath(QStringLiteral("save-check")));
    const auto put = [](const QString& path, const QByteArray& data) {
        QFile f(path);
        return f.open(QIODevice::WriteOnly) && f.write(data) == data.size();
    };
    const auto get = [](const QString& path) {
        QFile f(path);
        return f.open(QIODevice::ReadOnly) ? f.readAll() : QByteArray();
    };
    if (id.isEmpty() || !work.mkpath(QStringLiteral("."))) return fail(QStringLiteral("save check: no game"));
    const QString save = launcher_.saveInfo(id).value(QStringLiteral("path")).toString();
    QDir().mkpath(QFileInfo(save).path());
    const QString exported = work.filePath(QStringLiteral("exported.ram")), wrong = work.filePath(QStringLiteral("wrong.ram")),
                  incoming = work.filePath(QStringLiteral("incoming.ram"));
    put(save, QByteArray(8, 'A'));
    put(incoming, QByteArray(8, 'B'));
    put(wrong, QByteArray(9, 'C'));
    if (!launcher_.exportSave(id, QUrl::fromLocalFile(exported)) || get(exported) != QByteArray(8, 'A'))
        fail(QStringLiteral("save check: export"));
    if (launcher_.importSave(id, QUrl::fromLocalFile(wrong)) || get(save) != QByteArray(8, 'A'))
        fail(QStringLiteral("save check: a save of another size was imported"));
    const QStringList before = QDir(QFileInfo(save).path()).entryList({QStringLiteral("*.bak")});
    if (!launcher_.importSave(id, QUrl::fromLocalFile(incoming)) || get(save) != QByteArray(8, 'B'))
        fail(QStringLiteral("save check: import"));
    const QStringList after = QDir(QFileInfo(save).path()).entryList({QStringLiteral("*.bak")});
    if (after.size() != before.size() + 1) fail(QStringLiteral("save check: no backup of the previous save"));
    launcher_.setControl(QStringLiteral("Start"), QStringLiteral("K"));
    launcher_.setControl(QStringLiteral("Start"), QStringLiteral("NoSuchKey"));
    if (launcher_.controls().value(QStringLiteral("Start")) != QStringLiteral("K")) fail(QStringLiteral("controls: binding"));
    launcher_.resetControls();
    if (launcher_.controls().value(QStringLiteral("Start")) != QStringLiteral("Return")) fail(QStringLiteral("controls: reset"));
    out() << "automation: saves and controls ok" << Qt::endl;
}

void Automation::wait_idle(const std::function<void()>& next, int timeout_ms) {
    auto clock = std::make_shared<QElapsedTimer>();
    clock->start();
    auto timer = new QTimer(this);
    timer->setInterval(50);
    auto idle_ticks = std::make_shared<int>(0);
    connect(timer, &QTimer::timeout, this, [this, timer, clock, idle_ticks, next, timeout_ms] {
        if (launcher_.loaded() && launcher_.pendingTasks() == 0 && !launcher_.jobRunning()) ++*idle_ticks;
        else *idle_ticks = 0;
        if (*idle_ticks >= 3) {
            timer->stop();
            timer->deleteLater();
            next();
        } else if (clock->elapsed() > timeout_ms) {
            timer->stop();
            timer->deleteLater();
            fail(QStringLiteral("timed out waiting for background work"));
            finish();
        }
    });
    timer->start();
}

void Automation::step() {
    auto* window = window_of(engine_);
    if (window == nullptr) {
        fail(QStringLiteral("no window"));
        return finish();
    }
    if (pages_.isEmpty()) return run_job();
    const QString page = pages_.takeFirst();
    QVariant ok;
    if (!QMetaObject::invokeMethod(window, "automationShow", Q_RETURN_ARG(QVariant, ok), Q_ARG(QVariant, page)) || !ok.toBool())
        fail(QStringLiteral("page '%1' could not be shown").arg(page));
    QTimer::singleShot(options_.screenshot_dir.isEmpty() ? 150 : 900, this, [this, page] {
        auto* current = window_of(engine_);
        const QString shown = current ? current->property("currentPageName").toString() : QString();
        if (!page.startsWith(shown)) fail(QStringLiteral("expected page '%1', window shows '%2'").arg(page, shown));
        else out() << "automation: page " << page << " ok" << Qt::endl;
        capture(page);
        step();
    });
}

void Automation::run_job() {
    if (options_.job_id.isEmpty()) return finish();
    const QString id = options_.job_id;
    options_.job_id.clear();
    const bool started = options_.job_mode == QLatin1String("play") ? launcher_.play(id) : launcher_.prepare(id);
    if (!started) {
        fail(QStringLiteral("job refused: ") + launcher_.actions(id).value(QStringLiteral("reason")).toString());
        return finish();
    }
    out() << "automation: job started " << id << Qt::endl;
    auto* window = window_of(engine_);
    QVariant ok;
    if (window) QMetaObject::invokeMethod(window, "automationShow", Q_RETURN_ARG(QVariant, ok), Q_ARG(QVariant, QStringLiteral("job")));
    QTimer::singleShot(4000, this, [this] { capture(QStringLiteral("job-running")); });
    wait_idle([this] {
        out() << "automation: job " << launcher_.jobState() << ": " << launcher_.jobMessage() << Qt::endl;
        capture(QStringLiteral("job-finished"));
        if (launcher_.jobState() == QLatin1String("failed")) fail(QStringLiteral("job failed"));
        finish();
    }, 3600000);
}

void Automation::capture(const QString& name) {
    if (options_.screenshot_dir.isEmpty()) return;
    auto* window = window_of(engine_);
    if (window == nullptr) return;
    QDir().mkpath(options_.screenshot_dir);
    const QString file = QDir(options_.screenshot_dir).filePath(name + QStringLiteral(".png"));
    const QImage image = window->grabWindow();
    if (image.isNull() || !image.save(file)) fail(QStringLiteral("could not capture %1").arg(file));
    else out() << "automation: captured " << QDir::toNativeSeparators(file) << " (" << image.width() << "x" << image.height() << ")" << Qt::endl;
}

void Automation::fail(const QString& message) {
    ++failures_;
    out() << "automation: FAIL " << message << Qt::endl;
}

void Automation::finish() {
    const QString previous = launcher_.language();
    launcher_.setLanguage(QStringLiteral("pt-BR"));
    if (QCoreApplication::translate("Main", "Library") != QString::fromUtf8("Biblioteca"))
        fail(QStringLiteral("Portuguese translation unavailable"));
    launcher_.setLanguage(QStringLiteral("en"));
    if (QCoreApplication::translate("Main", "Library") != QStringLiteral("Library"))
        fail(QStringLiteral("English translation unavailable"));
    launcher_.setLanguage(previous);

    launcher_.flush();
    // The library read back from disk is what the next start restores.
    QFile file(QDir(launcher_.dataDir()).filePath(QStringLiteral("library.json")));
    if (!file.open(QIODevice::ReadOnly)) {
        fail(QStringLiteral("library.json was not written"));
    } else {
        const auto entries = QJsonDocument::fromJson(file.readAll()).object().value(QStringLiteral("entries")).toArray();
        int ready = 0;
        for (const auto& value : entries) ready += value.toObject().value(QStringLiteral("status")).toString() == QLatin1String("ready");
        out() << "automation: persisted " << entries.size() << " entries (" << ready << " ready)" << Qt::endl;
        if (options_.expect_entries >= 0 && entries.size() != options_.expect_entries)
            fail(QStringLiteral("expected %1 persisted entries").arg(options_.expect_entries));
        if (options_.expect_ready >= 0 && ready != options_.expect_ready)
            fail(QStringLiteral("expected %1 ready entries").arg(options_.expect_ready));
        // Adapter media slots come from the backend and feed the CLI's --<role> options.
        for (const auto& value : entries) {
            const auto o = value.toObject();
            const QString role = o.value(QStringLiteral("role")).toString(), path = o.value(QStringLiteral("path")).toString();
            const QString id = entry_id(path);
            if (role == QLatin1String("sgb1")) {
                if (launcher_.mediaSlots(id).size() != 2) fail(QStringLiteral("SGB entry lacks its two media slots"));
                // Without a session adapter (Linux/macOS) the host is reported before the media.
                if (launcher_.hostSupported() && launcher_.actions(id).value(QStringLiteral("reason")).toString() !=
                                                     QLatin1String("Select the required media for this cartridge"))
                    fail(QStringLiteral("SGB entry without media is not explained"));
            } else if (role == QLatin1String("sufami-turbo")) {
                launcher_.setMedia(id, QStringLiteral("slot-b"), QUrl::fromLocalFile(path));
                const auto slots_now = launcher_.mediaSlots(id);
                if (slots_now.size() != 2 || slots_now.at(1).toMap().value(QStringLiteral("path")).toString().isEmpty())
                    fail(QStringLiteral("Sufami slot B selection was not kept"));
                launcher_.clearMedia(id, QStringLiteral("slot-b"));
                if (!launcher_.mediaSlots(id).at(1).toMap().value(QStringLiteral("path")).toString().isEmpty())
                    fail(QStringLiteral("Sufami slot B selection was not cleared"));
            }
        }
    }
    if (const int warnings = qml_warnings.load(); warnings > 0) fail(QStringLiteral("%1 QML warning(s) reported").arg(warnings));
    out() << (failures_ == 0 ? "automation: passed" : "automation: failed") << Qt::endl;
    QCoreApplication::exit(failures_ == 0 ? 0 : 1);
}
} // namespace nl
