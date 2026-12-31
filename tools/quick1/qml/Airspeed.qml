// QUICK1 (AER-9542): the airspeed dial as scene-graph items. A view only:
// every property is set from the Airspeed controller (views.py, AirspeedView).
import QtQuick
import QtQuick.Shapes

Item {
    id: asi
    width: w; height: h
    property real w: 1; property real h: 1
    property string faceSrc
    property real radius: 1
    property string fontFamily: "DejaVu Sans Condensed"
    property bool failed
    property color markColor: "white"
    property real needle

    Image { source: asi.faceSrc; width: asi.w; height: asi.h }

    // The needle: Airspeed.paintEvent's polygon, turned about the centre.
    Shape {
        visible: !asi.failed
        x: asi.w / 2; y: asi.h / 2; rotation: asi.needle; transformOrigin: Item.TopLeft
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: asi.markColor; fillColor: asi.markColor; strokeWidth: 1
            PathPolyline {
                path: [Qt.point(5, 0), Qt.point(0, 5), Qt.point(-5, 0),
                       Qt.point(0, -(asi.radius - 15)), Qt.point(5, 0)]
            }
        }
    }

    Text {
        visible: asi.failed
        anchors.fill: parent; text: "XXX"; color: "#ff0000"
        font.family: asi.fontFamily; font.pointSize: 30; font.bold: true
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
    }
}
