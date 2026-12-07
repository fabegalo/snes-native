import QtQuick
import NativeLauncher

// The launcher's mark: four face-button dots in a diamond on a violet tile.
Item {
    id: mark
    property real size: 38
    width: size
    height: size

    Rectangle {
        anchors.fill: parent
        radius: mark.size * 0.26
        gradient: Gradient {
            GradientStop { position: 0; color: "#3a1f86" }
            GradientStop { position: 1; color: "#160b33" }
        }
        border.color: Theme.alpha(Theme.accentBright, 0.55)
        border.width: Math.max(1, mark.size / 38)
    }
    Rectangle {
        anchors.fill: parent
        anchors.margins: mark.size * 0.08
        radius: mark.size * 0.2
        color: "transparent"
        border.color: Theme.alpha("#ffffff", 0.06)
    }
    Repeater {
        // top, right, bottom, left: blue/X, red/A, yellow/B, green/Y
        model: [[0, -1, 3], [1, 0, 0], [0, 1, 1], [-1, 0, 2]]
        delegate: Rectangle {
            required property var modelData
            readonly property real d: mark.size * 0.22
            width: d
            height: d
            radius: d / 2
            x: mark.size / 2 + modelData[0] * mark.size * 0.2 - d / 2
            y: mark.size / 2 + modelData[1] * mark.size * 0.2 - d / 2
            color: Theme.deco[modelData[2]]
            border.color: Theme.alpha("#ffffff", 0.35)
            border.width: Math.max(1, mark.size / 60)
        }
    }
}
