// SPDX-License-Identifier: GPL-2.0-or-later
// RENDER1 (pyEfis#1145): spike.paint() as compiled code, the "compiled
// drawing core" candidate. A line-for-line port: same geometry, same QPainter
// calls, same order. Python keeps the model and calls in through ctypes, which
// releases the GIL for the call, so spike_render() can run on worker threads.
//
// Build (build.sh): g++ -O2 -fPIC -shared against the Qt the PyQt in use links.

#include <QtCore/QPointF>
#include <QtCore/QRectF>
#include <QtGui/QFont>
#include <QtGui/QFontMetricsF>
#include <QtGui/QImage>
#include <QtGui/QPainter>
#include <QtGui/QPainterPath>
#include <QtGui/QPen>
#include <QtGui/QPolygonF>
#include <algorithm>
#include <cmath>

extern "C" {
struct SpikeState {
    double w, h, hdg, bug, crs, cdi, tofrom;
    const char *texts[5];
};
}

namespace {

const QColor WHITE(255, 255, 255), CYAN(0, 255, 255), MAGENTA(255, 0, 255), BLACK(0, 0, 0);

struct Geo {
    double w, h, s, cx, cy, R, needle_w;
    int rose_px, label_px, read_px, hdg_px;
    Geo(double w_, double h_) : w(w_), h(h_)
    {
        s = std::min(w, h);
        cx = w / 2.0;
        cy = h * 0.56;
        R = 0.36 * s;
        rose_px = int(std::ceil(2 * R + 4));
        // Python round() is banker's rounding; match it for the sizes in use
        auto pyround = [](double v) { return int(std::nearbyint(v)); };
        label_px = std::max(8, pyround(0.075 * s));
        read_px = std::max(7, pyround(0.05 * s));
        hdg_px = std::max(8, pyround(0.07 * s));
        needle_w = std::max(2.0, 0.018 * s);
    }
};

QFont font(int px)
{
    QFont f(QStringLiteral("DejaVu Sans Condensed"));
    f.setPixelSize(px);
    return f;
}

QPolygonF bugPoly(const Geo &g)
{
    double r = g.R, w = g.s * 0.045;
    return QPolygonF({QPointF(-w, -r - w * 0.6), QPointF(-w * 0.35, -r - w * 0.6), QPointF(0, -r),
                      QPointF(w * 0.35, -r - w * 0.6), QPointF(w, -r - w * 0.6),
                      QPointF(w, -r + w * 0.15), QPointF(-w, -r + w * 0.15)});
}

QPolygonF arrowPoly(const Geo &g)
{
    double a = g.s * 0.05;
    return QPolygonF({QPointF(0, -g.R * 0.86 - a * 0.2), QPointF(a * 0.6, -g.R * 0.86 + a),
                      QPointF(-a * 0.6, -g.R * 0.86 + a)});
}

QPainterPath aircraftPath(const Geo &g)
{
    double s = g.s;
    QPainterPath path;
    path.setFillRule(Qt::WindingFill);
    path.addRect(QRectF(-s * 0.008, -s * 0.07, s * 0.016, s * 0.12));
    path.addRect(QRectF(-s * 0.06, -s * 0.02, s * 0.12, s * 0.014));
    path.addRect(QRectF(-s * 0.025, s * 0.04, s * 0.05, s * 0.01));
    return path;
}

void paint(QPainter &p, const SpikeState &st, const QImage &rose)
{
    Geo g(st.w, st.h);
    p.setRenderHint(QPainter::Antialiasing);
    p.setRenderHint(QPainter::SmoothPixmapTransform);
    p.fillRect(QRectF(0, 0, g.w, g.h), BLACK);
    p.save();
    p.translate(g.cx, g.cy);
    p.rotate(-st.hdg);
    p.drawImage(QPointF(-g.rose_px / 2.0, -g.rose_px / 2.0), rose);
    p.rotate(st.bug);
    p.setPen(Qt::NoPen);
    p.setBrush(CYAN);
    p.drawPolygon(bugPoly(g));
    p.restore();

    p.save();
    p.translate(g.cx, g.cy);
    p.rotate(st.crs - st.hdg);
    double R = g.R, nw = g.needle_w;
    p.setPen(Qt::NoPen);
    p.setBrush(MAGENTA);
    p.drawRect(QRectF(-nw / 2, -R * 0.86, nw, R * 0.51));
    p.drawRect(QRectF(-nw / 2, R * 0.35, nw, R * 0.51));
    p.drawPolygon(arrowPoly(g));
    double dx = st.cdi * R * 0.5, tf = st.tofrom;
    p.drawRect(QRectF(dx - nw / 2, -R * 0.30, nw, R * 0.60));
    p.drawPolygon(QPolygonF({QPointF(dx, -R * 0.2 * tf - g.s * 0.03 * tf),
                             QPointF(dx + g.s * 0.025, -R * 0.2 * tf),
                             QPointF(dx - g.s * 0.025, -R * 0.2 * tf)}));
    p.setBrush(Qt::NoBrush);
    p.setPen(QPen(WHITE, std::max(1.5, g.s * 0.004)));
    double dr = g.s * 0.012;
    for (double k : {-0.5, -0.25, 0.25, 0.5})
        p.drawEllipse(QPointF(k * R, 0), dr, dr);
    p.restore();

    p.save();
    p.translate(g.cx, g.cy);
    p.setPen(Qt::NoPen);
    p.setBrush(WHITE);
    p.drawPath(aircraftPath(g));
    double a = g.s * 0.03;
    p.drawPolygon(QPolygonF({QPointF(0, -g.R + a * 0.9), QPointF(a * 0.5, -g.R - a * 0.1),
                             QPointF(-a * 0.5, -g.R - a * 0.1)}));
    p.restore();

    QPen pen(WHITE, std::max(1.0, g.s * 0.004));
    double bw = g.s * 0.30, bh = g.read_px * 1.6, m = g.s * 0.02;
    double hw = g.s * 0.20, hh = g.hdg_px * 1.4;
    struct Box { QRectF r; int ti, px; bool centred; } boxes[5] = {
        {QRectF(g.cx - hw / 2, g.cy - g.R - g.s * 0.055 - hh, hw, hh), 0, g.hdg_px, true},
        {QRectF(m, m, bw, bh), 1, g.read_px, false},
        {QRectF(g.w - m - bw, m, bw, bh), 2, g.read_px, false},
        {QRectF(m, g.h - m - bh, bw, bh), 3, g.read_px, false},
        {QRectF(g.w - m - bw, g.h - m - bh, bw, bh), 4, g.read_px, false},
    };
    for (const Box &b : boxes) {
        p.setPen(pen);
        p.setBrush(BLACK);
        p.drawRect(b.r);
        p.setFont(font(b.px));
        int flags = Qt::AlignVCenter | (b.centred ? Qt::AlignHCenter : Qt::AlignLeft);
        p.drawText(b.centred ? b.r : b.r.adjusted(b.px * 0.3, 0, 0, 0), flags,
                   QString::fromUtf8(st.texts[b.ti]));
    }
}

} // namespace

extern "C" {

// Paint through a QPainter the caller already holds (a widget's paintEvent).
void spike_paint(void *painter, const SpikeState *st, const void *rose)
{
    paint(*static_cast<QPainter *>(painter), *st, *static_cast<const QImage *>(rose));
}

// Render into a QImage with a QPainter of our own (safe on any thread).
void spike_render(void *image, const SpikeState *st, const void *rose)
{
    QPainter p(static_cast<QImage *>(image));
    paint(p, *st, *static_cast<const QImage *>(rose));
}
}
