import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs
import NativeLauncher
import NativeLauncher.Backend

Rectangle {
    id: panel
    property string entryId: ""
    signal closeRequested()

    readonly property var entry: Launcher.revision >= 0 && entryId.length > 0 ? Launcher.entry(entryId) : ({})
    readonly property var actions: Launcher.revision >= 0 && entryId.length > 0 ? Launcher.actions(entryId) : ({})
    readonly property var mediaSlots: Launcher.revision >= 0 && entryId.length > 0 ? Launcher.mediaSlots(entryId) : []
    readonly property var save: Launcher.revision >= 0 && entryId.length > 0 ? Launcher.saveInfo(entryId) : ({})
    readonly property bool thisJob: Launcher.jobVisible && Launcher.jobEntryId === entryId
    property bool editing: false

    radius: Theme.radiusLarge
    color: Theme.surface
    border.color: Theme.border
    onEntryIdChanged: editing = false

    ConfirmDialog {
        id: removeDialog
        title: qsTr("Remove “%1” from the library?").arg(panel.entry.title || "")
        message: qsTr("Only the library entry is removed. The file, its saves and prepared caches stay on disk.")
        confirmText: qsTr("Remove")
        destructive: true
        onConfirmed: Launcher.removeEntry(panel.entryId)
    }

    FileDialog {
        id: exportDialog
        title: qsTr("Export the save")
        fileMode: FileDialog.SaveFile
        defaultSuffix: "srm"
        onAccepted: Launcher.exportSave(panel.entryId, selectedFile)
    }
    FileDialog {
        id: importDialog
        title: qsTr("Import a save")
        onAccepted: Launcher.importSave(panel.entryId, selectedFile)
    }

    FileDialog {
        id: mediaDialog
        property string role: ""
        title: qsTr("Choose adapter media")
        onAccepted: Launcher.setMedia(panel.entryId, role, selectedFile)
    }

    Flickable {
        anchors.fill: parent
        anchors.margins: 1
        contentHeight: body.implicitHeight + 40
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: AppScrollBar {}

        ColumnLayout {
            id: body
            x: 20
            y: 18
            width: parent.width - 40
            spacing: 16

            RowLayout {
                Layout.fillWidth: true
                Text {
                    Layout.fillWidth: true
                    text: Theme.systemName(panel.entry.system || "").toUpperCase()
                    color: Theme.highlight
                    font.pixelSize: 11
                    font.weight: Font.Bold
                    font.letterSpacing: 1.4
                }
                IconButton { iconName: "x"; size: 30; tooltip: qsTr("Close"); onClicked: panel.closeRequested() }
            }

            CoverArt {
                Layout.alignment: Qt.AlignHCenter
                Layout.preferredWidth: Math.min(body.width, 220)
                Layout.preferredHeight: Math.round(Math.min(body.width, 220) * aspect)
                cover: panel.entry.cover || ""
                title: panel.entry.title || ""
                region: Theme.regionShort(panel.entry.region || "")
                caption: (panel.entry.badges || []).slice(0, 1).join("")
                dimmed: panel.entry.status !== "ready" && panel.entry.status !== "pending"
            }

            // Title, editable
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Text {
                    visible: !panel.editing
                    Layout.fillWidth: true
                    text: panel.entry.title || ""
                    color: Theme.text
                    font.pixelSize: Theme.titleSize + 2
                    font.weight: Font.Bold
                    wrapMode: Text.WordWrap
                }
                TextField {
                    id: titleField
                    visible: panel.editing
                    Layout.fillWidth: true
                    text: panel.entry.title || ""
                    color: Theme.text
                    font.pixelSize: Theme.subtitleSize
                    selectByMouse: true
                    background: Rectangle { radius: Theme.radius; color: Theme.surfaceHigh; border.color: Theme.alpha(Theme.highlight, 0.6) }
                    onAccepted: { Launcher.renameEntry(panel.entryId, text); panel.editing = false }
                    Keys.onEscapePressed: panel.editing = false
                }
                IconButton {
                    iconName: panel.editing ? "check" : "pencil"
                    size: 30
                    tooltip: panel.editing ? qsTr("Save title") : qsTr("Rename")
                    onClicked: {
                        if (panel.editing) Launcher.renameEntry(panel.entryId, titleField.text)
                        else { titleField.text = panel.entry.title; titleField.forceActiveFocus() }
                        panel.editing = !panel.editing
                    }
                }
            }
            Flow {
                Layout.fillWidth: true
                spacing: 6
                StatusBadge { status: panel.entry.status || "pending" }
                Badge { visible: (panel.entry.region || "").length > 0; text: Theme.regionName(panel.entry.region || ""); iconName: "globe" }
                Repeater {
                    model: panel.entry.badges || []
                    Badge { required property string modelData; text: modelData; tone: Theme.textMuted }
                }
            }
            Text {
                Layout.fillWidth: true
                visible: text.length > 0
                text: Theme.statusDescription(panel.entry)
                color: panel.entry.status === "ready" ? Theme.textMuted : Theme.statusColor(panel.entry.status)
                font.pixelSize: Theme.captionSize + 1
                wrapMode: Text.WordWrap
                lineHeight: 1.2
            }

            // Actions
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 10
                visible: panel.entry.kind === "game"
                AppButton {
                    Layout.fillWidth: true
                    text: panel.thisJob && Launcher.jobRunning && Launcher.jobMode === "play" ? qsTr("Running") : qsTr("Play")
                    iconName: "play"
                    variant: "primary"
                    busy: panel.thisJob && Launcher.jobRunning && Launcher.jobMode === "play"
                    available: panel.actions.canPlay === true
                    reason: Theme.tr(panel.actions.reason || "")
                    tooltip: qsTr("Prepares if needed, then starts the native machine in its own window")
                    onClicked: Launcher.play(panel.entryId)
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    AppButton {
                        Layout.fillWidth: true
                        text: qsTr("Prepare")
                        iconName: "bolt"
                        busy: panel.thisJob && Launcher.jobRunning && Launcher.jobMode === "prepare"
                        available: panel.actions.canPrepare === true
                        reason: Theme.tr(panel.actions.reason || "")
                        tooltip: qsTr("Translates the game offline and compiles its native machine, without starting it")
                        onClicked: Launcher.prepare(panel.entryId)
                    }
                    IconButton {
                        iconName: "star"
                        checked: panel.entry.favorite === true
                        tooltip: panel.entry.favorite ? qsTr("Remove from favorites") : qsTr("Add to favorites")
                        onClicked: Launcher.setFavorite(panel.entryId, !panel.entry.favorite)
                    }
                    IconButton { iconName: "folder"; tooltip: qsTr("Show file"); onClicked: Launcher.openFolder(panel.entry.path) }
                    IconButton { iconName: "refresh"; tooltip: qsTr("Identify again"); available: !panel.thisJob || !Launcher.jobRunning; onClicked: Launcher.reidentify(panel.entryId) }
                    IconButton { iconName: "trash"; tooltip: qsTr("Remove from library"); available: !(panel.thisJob && Launcher.jobRunning); tint: Theme.danger; onClicked: removeDialog.open() }
                }
            }

            // Live job for this entry
            Rectangle {
                Layout.fillWidth: true
                visible: panel.thisJob
                implicitHeight: jobColumn.implicitHeight + 24
                radius: Theme.radius
                color: Theme.surfaceSunken
                border.color: Theme.alpha(Theme.accentBright, 0.35)
                ColumnLayout {
                    id: jobColumn
                    anchors.fill: parent
                    anchors.margins: 12
                    spacing: 8
                    RowLayout {
                        Layout.fillWidth: true
                        Spinner { visible: Launcher.jobRunning; size: 14 }
                        Text {
                            Layout.fillWidth: true
                            text: Launcher.jobRunning ? Theme.tr(Launcher.jobStage) : Theme.tr(Launcher.jobMessage)
                            color: Theme.text
                            font.pixelSize: Theme.captionSize + 1
                            font.weight: Font.DemiBold
                            wrapMode: Text.WordWrap
                        }
                    }
                    ProgressLine { Layout.fillWidth: true; visible: Launcher.jobRunning; value: Launcher.jobProgress }
                }
            }

            // Adapter media: references passed to scripts/snes.py, which validates them.
            SectionTitle { text: qsTr("Adapter media"); iconName: "cartridge"; Layout.fillWidth: true; Layout.topMargin: 6; visible: panel.mediaSlots.length > 0 }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 8
                visible: panel.mediaSlots.length > 0
                Repeater {
                    model: panel.mediaSlots
                    RowLayout {
                        required property var modelData
                        Layout.fillWidth: true
                        spacing: 8
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text {
                                Layout.fillWidth: true
                                text: Theme.tr(modelData.title) + (modelData.required ? " *" : "")
                                color: Theme.textMuted
                                font.pixelSize: Theme.captionSize
                            }
                            Text {
                                Layout.fillWidth: true
                                text: modelData.path.length > 0 ? modelData.path : qsTr("Not selected")
                                color: modelData.missing ? Theme.danger : (modelData.path.length > 0 ? Theme.text : Theme.textFaint)
                                font.pixelSize: Theme.captionSize + 1
                                elide: Text.ElideMiddle
                            }
                        }
                        IconButton {
                            iconName: "folder"
                            size: 30
                            tooltip: qsTr("Choose file")
                            available: !Launcher.jobRunning
                            onClicked: { mediaDialog.role = modelData.role; mediaDialog.open() }
                        }
                        IconButton {
                            iconName: "x"
                            size: 30
                            tooltip: qsTr("Clear")
                            visible: modelData.path.length > 0
                            available: !Launcher.jobRunning
                            onClicked: Launcher.clearMedia(panel.entryId, modelData.role)
                        }
                    }
                }
                Text {
                    Layout.fillWidth: true
                    text: qsTr("Media files are only read. Compatibility is checked when preparing; Game Boy Color-only cartridges and unknown mappers are refused.")
                    color: Theme.textFaint
                    font.pixelSize: Theme.captionSize
                    wrapMode: Text.WordWrap
                }
            }

            SectionTitle { text: qsTr("History"); iconName: "clock"; Layout.fillWidth: true; Layout.topMargin: 6 }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 8
                InfoRow { Layout.fillWidth: true; label: qsTr("Added"); value: Launcher.formatDate(panel.entry.added || 0) }
                InfoRow { Layout.fillWidth: true; label: qsTr("Last played"); value: panel.entry.lastPlayed > 0 ? Launcher.formatDate(panel.entry.lastPlayed) : qsTr("Never") }
                InfoRow { Layout.fillWidth: true; label: qsTr("Sessions"); value: String(panel.entry.playCount || 0) }
                InfoRow { Layout.fillWidth: true; label: qsTr("Last prepared"); value: panel.entry.preparedAt > 0 ? Launcher.formatDate(panel.entry.preparedAt) : qsTr("Not yet") }
                InfoRow { Layout.fillWidth: true; label: qsTr("Last result"); value: Theme.resultLabel(panel.entry.lastResult || "") }
            }

            SectionTitle { text: qsTr("Save data"); iconName: "memory"; Layout.fillWidth: true; Layout.topMargin: 6; visible: panel.save.path !== undefined }
            ColumnLayout {
                Layout.fillWidth: true
                visible: panel.save.path !== undefined
                spacing: 8
                InfoRow { Layout.fillWidth: true; label: qsTr("Save file"); value: panel.save.exists ? (panel.save.path || "") : qsTr("None yet"); mono: panel.save.exists === true; copyable: panel.save.exists === true }
                InfoRow { Layout.fillWidth: true; label: qsTr("Size"); value: panel.save.exists ? Launcher.formatSize(panel.save.bytes) : "" }
                InfoRow { Layout.fillWidth: true; label: qsTr("Modified"); value: panel.save.exists ? Launcher.formatDate(panel.save.modified) : "" }
                Flow {
                    Layout.fillWidth: true
                    spacing: 8
                    AppButton { text: qsTr("Open folder"); iconName: "folder"; compact: true; enabled: panel.save.exists === true; onClicked: Launcher.openFolder(panel.save.folder) }
                    AppButton { text: qsTr("Export…"); iconName: "external"; compact: true; enabled: panel.save.exists === true; onClicked: exportDialog.open() }
                    AppButton { text: qsTr("Import…"); iconName: "plus"; compact: true; variant: "ghost"; enabled: panel.save.exists === true && !panel.save.locked; onClicked: importDialog.open() }
                }
                Text {
                    Layout.fillWidth: true
                    text: qsTr("Import accepts a file of the same size and keeps the previous save beside it as a .bak file.")
                    color: Theme.textFaint
                    font.pixelSize: Theme.captionSize
                    wrapMode: Text.WordWrap
                }
            }

            SectionTitle { text: qsTr("Cartridge"); iconName: "cartridge"; Layout.fillWidth: true; Layout.topMargin: 6; visible: (panel.entry.details || []).length > 0 }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 8
                Repeater {
                    model: panel.entry.details || []
                    InfoRow {
                        required property var modelData
                        Layout.fillWidth: true
                        label: Theme.tr(modelData.label)
                        value: Theme.tr(modelData.value)
                        mono: modelData.mono === true
                        copyable: modelData.mono === true
                    }
                }
            }

            SectionTitle { text: qsTr("File"); iconName: "file"; Layout.fillWidth: true; Layout.topMargin: 6 }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 8
                InfoRow { Layout.fillWidth: true; label: qsTr("Location"); value: panel.entry.path || ""; mono: true; copyable: true }
                InfoRow { Layout.fillWidth: true; label: qsTr("Size"); value: panel.entry.size > 0 ? Launcher.formatSize(panel.entry.size) : "" }
            }
            Text {
                Layout.fillWidth: true
                Layout.topMargin: 4
                text: qsTr("The original file is only read. Preparation output, saves and diagnostics stay in %1.").arg(Launcher.cliDataDir)
                color: Theme.textFaint
                font.pixelSize: Theme.captionSize
                wrapMode: Text.WordWrap
            }
        }
    }
}
