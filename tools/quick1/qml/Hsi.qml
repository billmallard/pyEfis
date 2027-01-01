// QUICK1 (AER-9542): the HSI as scene-graph items. A view only: every
// property is set from the HSI controller (tools/quick1/views.py, HsiView).
// Draw order follows HSI.paintEvent.
import QtQuick
import QtQuick.Shapes

Item {
    id: hsi
    width: w; height: h
    // static, set when the controller rebuilds its scene
    property real w: 1; property real h: 1
    property real cx; property real cy; property real r; property real fs; property real tick
    property real cdippw; property real gsipph
    property color fg: "white"
    property string fontFamily: "DejaVu Sans Condensed"
    property string roseSrc; property string overlaySrc; property string chromeSrc
    property int numeralSize: 10; property real numeralR
    property var labelCounts: []; property var labelTexts: []
    property bool cdiEnabled; property bool gsiEnabled
    property real needleWidth: 3
    property var bugPoly: []; property var trackPoly: []
    property color trackColor: "#ff00ff"; property color trendColor: "#ff00ff"
    property real trendR; property var trendMarks: []; property real trendStd
    property string panelLayout: "top_panel"
    property real px; property real py; property real pw; property real ph
    property int labelPx: 9; property int valuePx: 12
    property int flagPx: 10; property real flagPen: 2
    property real flagHDGW; property real flagHDGH; property real flagNAVW; property real flagNAVH
    property real flagGSW; property real flagGSH
    // dynamic
    property real heading; property bool headingValid: true
    property bool bugVisible; property real bug; property color bugColor
    property bool trackVisible; property real track
    property bool trendShown; property real trendDeg; property bool trendCapped
    property bool courseValid; property real course; property bool showCDI; property real cdi
    property int tofrom; property color pointerColor
    property bool gsExpected; property bool showGSI; property real gsi; property color gsColor
    property bool hdgFlag; property bool navFlag; property bool gsFlag
    property string l0; property string l1; property string l2
    property string v0; property string v1; property string v2
    property color lc0; property color lc1; property color lc2
    property color vc0; property color vc1; property color vc2

    function pts(list) {
        var out = [];
        for (var i = 0; i < list.length; i++) out.push(Qt.point(list[i][0], list[i][1]));
        if (list.length) out.push(Qt.point(list[0][0], list[0][1]));
        return out;
    }

    // The rose: the controller's own 2x bake, turned by the card.
    Image {
        source: hsi.roseSrc; width: hsi.w; height: hsi.h
        smooth: true; mipmap: true
        transform: Rotation { origin.x: hsi.cx; origin.y: hsi.cy; angle: -hsi.heading }
    }

    // Heading bug and track diamond, on the card.
    Item {
        x: hsi.cx; y: hsi.cy; rotation: -hsi.heading
        Shape {
            visible: hsi.bugVisible && hsi.bugPoly.length > 0
            rotation: hsi.bug; transformOrigin: Item.TopLeft
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: hsi.bugColor; fillColor: hsi.bugColor; strokeWidth: 1
                PathPolyline { path: hsi.pts(hsi.bugPoly) }
            }
        }
        Shape {
            visible: hsi.trackVisible && hsi.trackPoly.length > 0
            rotation: hsi.track; transformOrigin: Item.TopLeft
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: hsi.trackColor; fillColor: hsi.trackColor; strokeWidth: 1
                PathPolyline { path: hsi.pts(hsi.trackPoly) }
            }
        }
    }

    // Turn-rate trend at the lubber (screen-fixed).
    Item {
        visible: hsi.trendShown
        x: hsi.cx; y: hsi.cy
        Repeater {
            model: hsi.trendMarks
            Rectangle {
                property real r0: hsi.r + hsi.fs * 0.08
                property real r1: hsi.trendR + hsi.fs * (Math.abs(modelData) >= hsi.trendStd - 1e-9 ? 0.4 : 0.15)
                // a square-capped line from r0 to r1: the cap adds half the pen each end
                width: Math.max(1.0, hsi.fs * 0.08); height: r1 - r0 + width
                x: -width / 2; y: -r1 - width / 2
                color: hsi.fg; antialiasing: true
                transform: Rotation { origin.x: width / 2; origin.y: r1 + width / 2; angle: modelData }
            }
        }
        Shape {
            visible: Math.abs(hsi.trendDeg) >= 1e-6
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: hsi.trendColor; fillColor: "transparent"
                strokeWidth: Math.max(2.0, hsi.fs * 0.2); capStyle: ShapePath.FlatCap
                PathAngleArc { radiusX: hsi.trendR; radiusY: hsi.trendR; startAngle: -90; sweepAngle: hsi.trendDeg }
            }
        }
        Shape {
            id: trendArrow
            visible: hsi.trendCapped
            rotation: hsi.trendDeg; transformOrigin: Item.TopLeft
            preferredRendererType: Shape.CurveRenderer
            property real s: hsi.fs * 0.4
            property real sg: hsi.trendDeg > 0 ? 1 : -1
            ShapePath {
                strokeColor: hsi.trendColor; fillColor: hsi.trendColor; strokeWidth: 1
                PathPolyline {
                    path: [Qt.point(trendArrow.sg * trendArrow.s, -hsi.trendR),
                           Qt.point(0, -hsi.trendR - trendArrow.s * 0.6),
                           Qt.point(0, -hsi.trendR + trendArrow.s * 0.6),
                           Qt.point(trendArrow.sg * trendArrow.s, -hsi.trendR)]
                }
            }
        }
    }

    // The static overlay (ring, lubber, aircraft): the controller's own image.
    Image { source: hsi.overlaySrc; width: hsi.w; height: hsi.h; smooth: true }

    // Numerals, screen-upright at (count - heading).
    Repeater {
        model: hsi.labelCounts.length
        Text {
            visible: hsi.headingValid
            property real th: (hsi.labelCounts[index] - hsi.heading) * Math.PI / 180.0
            width: hsi.numeralSize * 3.0; height: hsi.numeralSize * 1.6
            x: hsi.cx + hsi.numeralR * Math.sin(th) - width / 2
            y: hsi.cy - hsi.numeralR * Math.cos(th) - height / 2
            text: index < hsi.labelTexts.length ? hsi.labelTexts[index] : ""; color: hsi.fg
            font.family: hsi.fontFamily; font.pixelSize: hsi.numeralSize
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        }
    }

    // Course pointer, deviation scale and bar, TO/FROM: one assembly turned to
    // (course - heading). Local x = lateral, local y = along (-y = the head).
    Item {
        id: crsAsm
        visible: hsi.cdiEnabled && hsi.courseValid
        x: hsi.cx; y: hsi.cy; rotation: hsi.course - hsi.heading
        property real ext: hsi.r - hsi.fs * 2.0
        property real bar: hsi.cdippw
        property real arr: hsi.tick
        property real dotr: Math.max(1.5, hsi.tick * 0.16)
        Repeater {
            model: [-1.0, -2.0 / 3.0, -1.0 / 3.0, 1.0 / 3.0, 2.0 / 3.0, 1.0]
            Rectangle {
                width: 2 * crsAsm.dotr + 1; height: width; radius: width / 2
                x: modelData * crsAsm.bar - width / 2; y: -height / 2
                color: hsi.fg; antialiasing: true
            }
        }
        Shape {
            preferredRendererType: Shape.CurveRenderer
            ShapePath {   // tail and head
                strokeColor: hsi.pointerColor; fillColor: "transparent"
                strokeWidth: hsi.needleWidth; capStyle: ShapePath.SquareCap
                startX: 0; startY: crsAsm.bar
                PathLine { x: 0; y: crsAsm.ext }
                PathMove { x: 0; y: -crsAsm.bar }
                PathLine { x: 0; y: -crsAsm.ext + crsAsm.arr }
            }
            ShapePath {   // arrowhead
                strokeColor: hsi.pointerColor; fillColor: hsi.pointerColor
                strokeWidth: hsi.needleWidth; joinStyle: ShapePath.BevelJoin
                PathPolyline {
                    path: [Qt.point(0, -crsAsm.ext), Qt.point(crsAsm.arr * 0.55, -crsAsm.ext + crsAsm.arr),
                           Qt.point(-crsAsm.arr * 0.55, -crsAsm.ext + crsAsm.arr), Qt.point(0, -crsAsm.ext)]
                }
            }
        }
        Shape {   // CDI bar
            visible: hsi.showCDI
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: hsi.pointerColor; fillColor: "transparent"
                strokeWidth: hsi.needleWidth; capStyle: ShapePath.SquareCap
                startX: hsi.cdi * crsAsm.bar; startY: -crsAsm.bar
                PathLine { x: hsi.cdi * crsAsm.bar; y: crsAsm.bar }
            }
        }
        Shape {   // TO/FROM
            id: tf
            visible: hsi.showCDI && (hsi.tofrom === 1 || hsi.tofrom === 2)
            preferredRendererType: Shape.CurveRenderer
            property real rr: hsi.r * 0.42
            property real s: hsi.tick * 0.6
            property real len: hsi.tick * 1.1
            property real apex: hsi.tofrom === 1 ? -(rr + len) : -(rr - len)
            ShapePath {
                strokeColor: hsi.pointerColor; fillColor: hsi.pointerColor
                strokeWidth: hsi.needleWidth; joinStyle: ShapePath.BevelJoin
                PathPolyline {
                    path: [Qt.point(0, tf.apex), Qt.point(tf.s, -tf.rr),
                           Qt.point(-tf.s, -tf.rr), Qt.point(0, tf.apex)]
                }
            }
        }
    }

    // Glideslope scale and diamond, right of the rose.
    Item {
        id: gs
        visible: (hsi.cdiEnabled || hsi.gsiEnabled) && hsi.gsExpected
        property real gx: hsi.cx + hsi.r * 0.72
        property real gdot: Math.max(1.5, hsi.tick * 0.16)
        Rectangle {
            x: Math.round(gs.gx - hsi.tick * 0.55); y: Math.round(hsi.cy) - 0.5
            width: Math.round(gs.gx + hsi.tick * 0.55) - Math.round(gs.gx - hsi.tick * 0.55); height: 1
            color: hsi.fg
        }
        Repeater {
            model: [-1.0, -0.5, 0.5, 1.0]
            Rectangle {
                width: 2 * gs.gdot + 1; height: width; radius: width / 2
                x: gs.gx - width / 2; y: hsi.cy - modelData * hsi.gsipph - height / 2
                color: hsi.fg; antialiasing: true
            }
        }
        Shape {
            id: gsd
            visible: hsi.showGSI
            preferredRendererType: Shape.CurveRenderer
            property real gy: hsi.cy - hsi.gsi * hsi.gsipph
            property real ds: hsi.tick * 0.6
            ShapePath {
                strokeColor: hsi.gsColor; fillColor: hsi.gsColor; strokeWidth: 1
                PathPolyline {
                    path: [Qt.point(gs.gx, gsd.gy - gsd.ds),
                           Qt.point(gs.gx + gsd.ds, gsd.gy),
                           Qt.point(gs.gx, gsd.gy + gsd.ds),
                           Qt.point(gs.gx - gsd.ds, gsd.gy),
                           Qt.point(gs.gx, gsd.gy - gsd.ds)]
                }
            }
        }
    }

    // Red flags: a black box with a red border, the pen centred on the edge
    // as QPainter strokes it.
    component Flag: Rectangle {
        property string label; property real fx; property real fy; property real bw; property real bh
        x: fx - bw / 2 - hsi.flagPen / 2; y: fy - bh / 2 - hsi.flagPen / 2
        width: bw + hsi.flagPen; height: bh + hsi.flagPen
        color: "black"; border.color: "#ff0000"; border.width: hsi.flagPen
        Text {
            anchors.fill: parent; text: parent.label; color: "#ff0000"
            font.family: hsi.fontFamily; font.pixelSize: hsi.flagPx; font.bold: true
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        }
    }
    Flag {
        visible: hsi.hdgFlag; label: "HDG"; bw: hsi.flagHDGW; bh: hsi.flagHDGH
        fx: hsi.cx + hsi.r * 0.42; fy: hsi.cy - hsi.r * 0.5
    }
    Flag { visible: hsi.navFlag; label: "NAV"; bw: hsi.flagNAVW; bh: hsi.flagNAVH; fx: hsi.cx - hsi.r * 0.4; fy: hsi.cy }
    Flag { visible: hsi.gsFlag; label: "GS"; bw: hsi.flagGSW; bh: hsi.flagGSH; fx: hsi.cx + hsi.r * 0.72; fy: hsi.cy }

    // The HDG | MAG | CRS panel: its shell, tabs and edit icons are one
    // texture the controller paints on a change; the text is live.
    Image { visible: hsi.panelLayout === "top_panel"; source: hsi.chromeSrc; width: hsi.w; height: hsi.h }
    Repeater {
        model: hsi.panelLayout === "top_panel" ? 3 : 0
        Item {
            x: hsi.px + hsi.pw * index / 3.0; y: hsi.py; width: hsi.pw / 3.0; height: hsi.ph
            Text {
                y: parent.height * 0.12; width: parent.width; height: parent.height * 0.36
                text: [hsi.l0, hsi.l1, hsi.l2][index]; color: [hsi.lc0, hsi.lc1, hsi.lc2][index]
                font.family: hsi.fontFamily; font.pixelSize: hsi.labelPx; font.bold: true
                horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
            }
            Text {
                y: parent.height * 0.40; width: parent.width; height: parent.height * 0.56
                text: [hsi.v0, hsi.v1, hsi.v2][index]; color: [hsi.vc0, hsi.vc1, hsi.vc2][index]
                font.family: hsi.fontFamily; font.pixelSize: hsi.valuePx
                horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
            }
        }
    }
}
