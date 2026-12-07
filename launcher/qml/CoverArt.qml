import QtQuick
import NativeLauncher
import NativeLauncher.Backend

// Local artwork when the user has some, otherwise a generated cartridge: a grey
// shell with a coloured label derived from the title. Original artwork only.
Item {
    id: art
    property string cover: ""
    property string title: ""
    property string region: ""
    property string caption: ""   // memory map, chip...
    property bool dimmed: false
    property bool compact: false  // thumbnails: shapes only
    property real radius: Theme.radius
    readonly property real aspect: Theme.coverAspect
    readonly property bool hasImage: cover.length > 0 && image.status === Image.Ready

    readonly property var labelPalettes: [
        ["#7c4dff", "#26106b"], ["#e5484d", "#4f0d1c"], ["#2f8cff", "#0a2560"], ["#18b47b", "#063c2a"],
        ["#f59e0b", "#5f2504"], ["#d946ef", "#430b55"], ["#06b6d4", "#05364a"], ["#ef4444", "#3d0b2e"]
    ]
    function hash(text) {
        let h = 7
        for (let i = 0; i < text.length; ++i) h = (h * 31 + text.charCodeAt(i)) | 0
        return Math.abs(h)
    }
    readonly property var colors: labelPalettes[hash(title) % labelPalettes.length]

    // Cartridge shell
    Rectangle {
        id: shell
        anchors.fill: parent
        visible: !art.hasImage
        radius: art.radius
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#dcd8e8" }
            GradientStop { position: 0.55; color: "#c3bed4" }
            GradientStop { position: 1.0; color: "#a29db6" }
        }
        border.color: Theme.alpha("#ffffff", 0.5)

        // Grip ridges across the top edge
        Column {
            anchors.top: parent.top
            anchors.topMargin: parent.height * 0.035
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Math.max(2, parent.height * 0.018)
            Repeater {
                model: 3
                Rectangle {
                    width: shell.width * 0.62
                    height: Math.max(1, shell.height * 0.008)
                    radius: height / 2
                    color: Theme.alpha("#5a5470", 0.35)
                }
            }
        }
        // Label
        Rectangle {
            id: label
            x: parent.width * 0.09
            y: parent.height * 0.15
            width: parent.width * 0.82
            height: parent.height * 0.66
            radius: Math.max(3, art.radius * 0.6)
            clip: true
            gradient: Gradient {
                GradientStop { position: 0.0; color: art.colors[0] }
                GradientStop { position: 1.0; color: art.colors[1] }
            }
            border.color: Theme.alpha("#000000", 0.25)

            // Horizon motif: a low sun and receding lines
            Rectangle {
                width: label.width * 0.7
                height: width
                radius: width / 2
                x: label.width * 0.45
                y: -label.height * 0.12
                color: Theme.alpha("#ffffff", 0.10)
                border.color: Theme.alpha("#ffffff", 0.14)
            }
            Repeater {
                model: 4
                Rectangle {
                    required property int index
                    x: 0
                    width: label.width
                    y: label.height * (0.42 + index * index * 0.035)
                    height: Math.max(1, label.height * 0.012)
                    color: Theme.alpha("#ffffff", 0.08 + index * 0.02)
                }
            }
            Row {
                visible: !art.compact
                x: label.width * 0.07
                y: label.height * 0.07
                spacing: Math.max(2, label.width * 0.02)
                Repeater {
                    model: 4
                    Rectangle {
                        required property int index
                        width: Math.max(4, label.width * 0.055)
                        height: width
                        radius: width / 2
                        color: Theme.deco[index]
                        border.color: Theme.alpha("#ffffff", 0.4)
                    }
                }
            }
            Text {
                anchors.right: parent.right
                anchors.rightMargin: label.width * 0.06
                y: label.height * 0.055
                visible: !art.compact
                text: art.region
                color: Theme.alpha("#ffffff", 0.8)
                font.pixelSize: Math.max(8, label.width * 0.075)
                font.weight: Font.Bold
                font.letterSpacing: 0.5
            }
            Text {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                anchors.margins: label.width * 0.07
                visible: !art.compact
                text: art.title
                color: "#ffffff"
                style: Text.Raised
                styleColor: Theme.alpha("#000000", 0.35)
                font.pixelSize: Math.max(10, label.width * 0.105)
                font.weight: Font.Black
                wrapMode: Text.WordWrap
                maximumLineCount: 3
                elide: Text.ElideRight
                lineHeight: 0.95
            }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.top: label.bottom
            anchors.topMargin: parent.height * 0.035
            visible: !art.compact
            text: art.caption
            color: Theme.alpha("#3c3652", 0.75)
            font.family: Launcher.monoFamily
            font.pixelSize: Math.max(8, parent.width * 0.055)
            font.weight: Font.DemiBold
        }
    }
    Rectangle {
        anchors.fill: parent
        visible: art.hasImage
        radius: art.radius
        color: Theme.surfaceSunken
        border.color: Theme.alpha("#ffffff", 0.08)
    }
    Image {
        id: image
        anchors.fill: parent
        anchors.margins: 1
        visible: art.hasImage
        source: art.cover
        asynchronous: true
        fillMode: Image.PreserveAspectCrop
        sourceSize.width: Math.ceil(width * Screen.devicePixelRatio)
        smooth: true
        mipmap: true
    }
    Rectangle {
        anchors.fill: parent
        radius: art.radius
        visible: art.dimmed
        color: Theme.alpha("#000000", 0.5)
    }
}
