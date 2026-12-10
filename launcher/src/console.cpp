// Super Nintendo / Super Famicom: raw cartridges and the SPC700 IPL, driven
// through scripts/snes.py prepare|play. Ordinary consoles have no system BIOS.
#include "console.hpp"

#include <QDir>
#include <QFileInfo>
#include <QRegularExpression>

#include <utility>

namespace nl::console {
QVariantMap brand() {
    return {{QStringLiteral("id"), QStringLiteral("snes")},
            {QStringLiteral("name"), QStringLiteral("snes-native")},
            {QStringLiteral("system"), QStringLiteral("Super Nintendo / Super Famicom")},
            {QStringLiteral("tagline"), QStringLiteral("Original Super Nintendo software, offline native execution.")},
            {QStringLiteral("firmwarePage"), QStringLiteral("Firmware")},
            {QStringLiteral("contentWord"), QStringLiteral("cartridges")},
            {QStringLiteral("emptyHint"),
             QStringLiteral("Add raw .sfc / .smc dumps of cartridges you own, or a folder of them. Drag and drop works too.")},
            {QStringLiteral("searchHint"), QStringLiteral("Search title, header or chip")},
            {QStringLiteral("repository"), QStringLiteral("https://github.com/fabegalo/snes-native")},
            {QStringLiteral("bannerAspect"), 6.1},
            {QStringLiteral("gameFolder"), QStringLiteral("content/roms/snes")},
            {QStringLiteral("evidence"), QStringLiteral("docs/evidence.md")},
            {QStringLiteral("usesBuildDir"), false},
            {QStringLiteral("cpu"), QStringLiteral("65C816 · SPC700")}};
}

QStringList scan_suffixes() { return {QStringLiteral("sfc"), QStringLiteral("smc"), QStringLiteral("rom")}; }
QStringList default_folders() { return {QStringLiteral("content/roms/snes"), QStringLiteral("content/firmware/spc700")}; }
QStringList build_tools() {
#ifdef Q_OS_WIN
    return {QStringLiteral("cmake"), QStringLiteral("ninja"), QStringLiteral("clang-cl")};
#else
    return {QStringLiteral("cmake"), QStringLiteral("ninja"), QStringLiteral("clang++")};
#endif
}
QStringList file_filters() {
    return {QStringLiteral("SNES cartridges and SPC700 IPL (*.sfc *.smc *.rom)"), QStringLiteral("All files (*)")};
}

// Without a choice, prefer verified dumps over ones tagged bad, hacked or overdumped.
static int dump_rank(const QString& path) {
    const QString name = QFileInfo(path).fileName().toLower();
    if (name.contains(QLatin1String("[!]"))) return 0;
    return name.contains(QLatin1Char('[')) || name.contains(QLatin1String("non-working")) ? 2 : 1;
}

const Entry* active_firmware(const QVector<Entry>& entries, const QVariantMap& active, const QString& role) {
    const QString chosen = active.value(role).toString();
    const Entry* first = nullptr;
    for (const auto& e : entries) {
        if (e.kind != QLatin1String("firmware") || e.role != role || !e.ready()) continue;
        if (e.id == chosen) return &e;
        if (!first || std::pair(dump_rank(e.path), e.path) < std::pair(dump_rank(first->path), first->path)) first = &e;
    }
    return first;
}

QVariantList firmware_slots(const QVector<Entry>& entries, const QVariantMap& active, const QString& root) {
    const Entry* ipl = active_firmware(entries, active, QStringLiteral("spc700-ipl"));
    int count = 0;
    for (const auto& e : entries) count += e.kind == QLatin1String("firmware") && e.role == QLatin1String("spc700-ipl");
    return {QVariantMap{
        {QStringLiteral("role"), QStringLiteral("spc700-ipl")},
        {QStringLiteral("title"), QStringLiteral("SPC700 IPL")},
        {QStringLiteral("icon"), QStringLiteral("speaker")},
        {QStringLiteral("description"),
         QStringLiteral("The sound processor's 64-byte boot ROM. Ordinary consoles have no separate system BIOS; "
                        "this IPL is required to prepare and run every cartridge.")},
        {QStringLiteral("expected"), QStringLiteral("Exactly 64 bytes")},
        {QStringLiteral("requiredFor"), QStringLiteral("All cartridges")},
        {QStringLiteral("folder"), QDir::toNativeSeparators(QDir(root).filePath(QStringLiteral("content/firmware/spc700")))},
        {QStringLiteral("ready"), ipl != nullptr},
        {QStringLiteral("activeId"), ipl ? ipl->id : QString()},
        {QStringLiteral("activePath"), ipl ? QDir::toNativeSeparators(ipl->path) : QString()},
        {QStringLiteral("count"), count},
    }};
}

QVariantList media_roles(const QString& profile) {
    const auto slot = [](const char* role, const char* title, bool required) {
        return QVariantMap{{QStringLiteral("role"), QString::fromLatin1(role)},
                           {QStringLiteral("title"), QString::fromLatin1(title)},
                           {QStringLiteral("required"), required}};
    };
    if (profile == QLatin1String("sgb1") || profile == QLatin1String("sgb2"))
        return {slot("gb-rom", "Game Boy cartridge", true), slot("gb-boot", "SGB boot ROM (256 bytes)", true)};
    if (profile == QLatin1String("bsx"))
        return {slot("bs-memory", "BS Memory pack (mask ROM)", false), slot("bs-flash", "BS Memory pack (flash)", false),
                slot("bs-flash-info", "Flash chip identity", false)};
    if (profile == QLatin1String("necdsp"))
        return {slot("dsp-firmware", "DSP firmware (8 KiB uPD7725 program and data)", true)};
    if (profile == QLatin1String("sufami-turbo"))
        return {slot("slot-a", "Slot A cartridge", false), slot("slot-b", "Slot B cartridge", false)};
    return {};
}

Command command(const Entry& entry, const QString& mode, const QVector<Entry>& entries, const QVariantMap& active,
                const QJsonObject& settings, const QString& root) {
    if (entry.kind != QLatin1String("game") || !entry.ready()) return {{}, QStringLiteral("This cartridge cannot be prepared")};
    const Entry* ipl = active_firmware(entries, active, QStringLiteral("spc700-ipl"));
    if (!ipl) return {{}, QStringLiteral("Add the SPC700 IPL on the Firmware page first")};
    QStringList arguments{QDir(root).filePath(QStringLiteral("scripts/snes.py")), mode, entry.path, QStringLiteral("--ipl"), ipl->path};
    // Media compatibility is validated by the CLI (scripts/family.py); only presence is checked here.
    const auto chosen = settings.value(QStringLiteral("media")).toObject().value(entry.id).toObject();
    for (const auto& value : media_roles(entry.role)) {
        const auto slot = value.toMap();
        const QString role = slot.value(QStringLiteral("role")).toString();
        const QString path = chosen.value(role).toString();
        if (!path.isEmpty()) arguments << QStringLiteral("--") + role << path;
        else if (slot.value(QStringLiteral("required")).toBool())
            return {{}, QStringLiteral("Select the required media for this cartridge")};
    }
    return {arguments, {}};
}

QString initial_stage(const QString& mode) {
    Q_UNUSED(mode)
    return QStringLiteral("Checking the preparation cache");
}

QString stage(const QString& line, const QString& mode) {
    static const QRegularExpression ninja(QStringLiteral(R"(^\[\d+/\d+\])"));
    if (line.contains(QLatin1String("session started"))) return QStringLiteral("Running");
    if (ninja.match(line).hasMatch()) return QStringLiteral("Compiling the native machine");
    if (line.startsWith(QLatin1String("-- "))) return QStringLiteral("Configuring the native machine");
    if (mode == QLatin1String("prepare") && QFileInfo(line.trimmed()).fileName().startsWith(QLatin1String("snn-machine")))
        return QStringLiteral("Prepared");
    return {};
}

bool host_supported() {
#if defined(Q_OS_WIN) || defined(Q_OS_LINUX) || defined(Q_OS_MACOS)
    return true;
#else
    return false;
#endif
}
} // namespace nl::console
