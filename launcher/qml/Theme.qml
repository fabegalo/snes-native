pragma Singleton
import QtQuick
import NativeLauncher.Backend

// Design tokens: night-violet surfaces lit by Super Nintendo purple, with the
// four face-button colours as the only decorative accents.
QtObject {
    readonly property color bg: "#09060f"
    readonly property color bgRaised: "#0d0916"
    readonly property color sidebar: "#0b0813"
    readonly property color surface: "#130e20"
    readonly property color surfaceHigh: "#1a142b"
    readonly property color surfaceHover: "#231b3a"
    readonly property color surfaceSunken: "#0e0a18"
    readonly property color border: "#261e3d"
    readonly property color borderStrong: "#3a2e5c"
    readonly property color accent: "#7c4dff"
    readonly property color accentMid: "#9b6bff"
    readonly property color accentBright: "#a985ff"
    readonly property color accentAlt: "#c19bff"
    readonly property color accentDeep: "#4c22b8"
    readonly property color highlight: "#cbb6ff"
    readonly property color text: "#f1ecff"
    readonly property color textMuted: "#a99fc6"
    readonly property color textFaint: "#6f6590"
    readonly property color success: "#3fcf8e"
    readonly property color warning: "#f5c04a"
    readonly property color danger: "#ff5f6d"
    readonly property color info: "#8fb1ff"
    // Face-button colours (decoration only).
    readonly property var deco: ["#e5484d", "#f5c33b", "#3fbf6f", "#4d7cff"]
    readonly property color backdropA: "#7c4dff"
    readonly property color backdropB: "#4d7cff"

    readonly property real coverAspect: 1.12  // cartridge height / width
    readonly property int radiusSmall: 6
    readonly property int radius: 10
    readonly property int radiusLarge: 16
    readonly property int gap: 16
    readonly property int pagePadding: 32

    readonly property int captionSize: 12
    readonly property int bodySize: 14
    readonly property int subtitleSize: 16
    readonly property int titleSize: 20
    readonly property int headlineSize: 28

    readonly property bool reduceMotion: Launcher.reduceMotion
    readonly property int fast: reduceMotion ? 0 : 130
    readonly property int normal: reduceMotion ? 0 : 220

    // Accepts colour values and "#rrggbb" strings; a string has no .r/.g/.b and drew black.
    function alpha(c, a) { const q = Qt.lighter(c, 1); return Qt.rgba(q.r, q.g, q.b, a) }
    function hex(c) { return c.toString().slice(1, 7) }
    // Texts produced by the backend and the importer are English; the catalog translates them.
    function tr(text) { return text ? qsTranslate("Backend", text) : "" }

    function statusLabel(status) {
        switch (status) {
        case "pending": return qsTr("Identifying…")
        case "ready": return qsTr("Ready")
        case "unsupported": return qsTr("Not supported yet")
        case "invalid": return qsTr("Not recognized")
        case "missing": return qsTr("File missing")
        }
        return status
    }
    function statusColor(status) {
        switch (status) {
        case "ready": return success
        case "unsupported": return warning
        case "invalid":
        case "missing": return danger
        }
        return textMuted
    }
    function statusIcon(status) {
        switch (status) {
        case "pending": return "clock"
        case "ready": return "check-circle"
        case "unsupported": return "layers"
        case "invalid": return "alert"
        case "missing": return "x-circle"
        }
        return "info"
    }
    function reasonText(code, arg) {
        switch (code) {
        case "coprocessor": return qsTr("%1 cartridges use hardware the native machine does not implement yet.").arg(arg)
        case "region": return qsTr("Region %1 is not an implemented console profile.").arg(arg)
        case "adapter": return qsTr("This %1 adapter cartridge has a size or region its profile does not accept.").arg(arg)
        }
        return ""
    }
    function statusDescription(entry) {
        if (!entry || !entry.status) return ""
        switch (entry.status) {
        case "pending": return qsTr("The project's importer is reading the file header.")
        case "ready": return qsTr("Identified by the importer. Prepare compiles a native machine offline; Play starts it. Compatibility of each game is not certified.")
        case "unsupported": return reasonText(entry.reasonCode, entry.reasonArg)
        case "invalid": return tr(entry.error) || qsTr("The importer did not accept this file.")
        case "missing": return qsTr("The registered file is not accessible. Reconnect its drive or remove the entry.")
        }
        return ""
    }
    function resultLabel(result) {
        switch (result) {
        case "ok": return qsTr("Last run finished normally")
        case "aot-miss": return qsTr("Last session stopped at unprepared code")
        case "failed": return qsTr("Last run failed")
        case "stopped": return qsTr("Last run was stopped")
        }
        return ""
    }
    function regionName(region) {
        switch (region) {
        case "NTSC-U": return qsTr("North America")
        case "NTSC-J": return qsTr("Japan")
        case "PAL": return qsTr("Europe / PAL")
        case "NTSC-KR": return qsTr("South Korea")
        case "NTSC-BR": return qsTr("Brazil")
        case "NTSC-ROC": return qsTr("Taiwan")
        }
        return region
    }
    function regionShort(region) {
        switch (region) {
        case "NTSC-U": return "USA"
        case "NTSC-J": return "JPN"
        case "PAL": return "PAL"
        case "NTSC-KR": return "KOR"
        case "NTSC-BR": return "BRA"
        }
        return region
    }
    function systemName(system) { return system === "snes" ? "Super Nintendo" : system }
}
