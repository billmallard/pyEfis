#!/usr/bin/env python3
"""GOMISS1 (pyEfis#1091, AER-9376): mock-ups of what the pilot would see under
each option of docs/going_missed_spike.md. Not the widgets: drawn with QPainter
in the widgets' own colours and font (B612), so each option can be judged as a
picture before anything is built.

    QT_QPA_PLATFORM=offscreen python mockups.py OUTDIR

Each picture is one band of the glass at one moment of the KTRI RNAV (GPS)
RWY 9 missed: the PFD's mode strip with a leg line under it, and the FPL
page's strip at the missed approach point.
"""
import os
import sys

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter, QPen
from PyQt6.QtWidgets import QApplication

GREEN = QColor("#00ff00")      # fma.py active_color
WHITE = QColor("#ffffff")      # fma.py armed_color
AMBER = QColor("#ffaa00")      # fma.py caution_color; the FPL strip's border
CYAN = QColor("#00ffff")
MAGENTA = QColor("#ff00ff")
GREY = QColor("#808080")
BLACK = QColor("#000000")
STRIP_BG = QColor("#302000")   # the FPL page's MAP strip
FONT = "B612"
W = 800


def font(px, bold=False):
    f = QFont(FONT)
    f.setPixelSize(px)
    f.setBold(bold)
    return f


def canvas(h):
    img = QImage(W, h, QImage.Format.Format_RGB32)
    img.fill(BLACK)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    return img, p


def text(p, rect, s, color, px, align=Qt.AlignmentFlag.AlignCenter, bold=False):
    p.setPen(QPen(color))
    p.setFont(font(px, bold))
    p.drawText(QRectF(*rect), align | Qt.AlignmentFlag.AlignVCenter, s)


def box(p, rect, color, width=2):
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(color, width))
    p.drawRect(QRectF(*rect))


def fma(p, y, ap, lat, lat_arm, vert, vert_arm, boxed=()):
    """The mode strip, AP | lateral | vertical (fma.py's default order):
    active green, armed white, a new active mode boxed."""
    h = 44
    p.fillRect(QRectF(0, y, W, h), BLACK)
    p.setPen(QPen(GREY, 1))
    for x in (W * 0.18, W * 0.59):
        p.drawLine(int(x), int(y + 4), int(x), int(y + h - 4))
    text(p, (0, y, W * 0.18, h), ap, GREEN, 26, bold=True)
    cells = ((W * 0.18, lat, lat_arm, "lat"), (W * 0.59, vert, vert_arm, "vert"))
    for x0, act, arm, key in cells:
        width = W * 0.41
        text(p, (x0 + 8, y, width * 0.55, h), act, GREEN, 26, Qt.AlignmentFlag.AlignLeft, bold=True)
        if key in boxed:
            box(p, (x0 + 4, y + 4, width * 0.55, h - 8), GREEN)
        text(p, (x0 + width * 0.58, y, width * 0.40, h), arm, WHITE, 22, Qt.AlignmentFlag.AlignLeft)
    return y + h


def leg_line(p, y, now, then, now_color=MAGENTA):
    """The proposed leg line under the mode strip: the leg flown and what ends
    it, then what comes next."""
    h = 34
    p.fillRect(QRectF(0, y, W, h), QColor("#101010"))
    text(p, (10, y, W * 0.56, h), now, now_color, 22, Qt.AlignmentFlag.AlignLeft, bold=True)
    text(p, (W * 0.57, y, W * 0.43 - 10, h), then, WHITE, 20, Qt.AlignmentFlag.AlignLeft)
    return y + h


def fpl_strip(p, y, words, sub, button, color=AMBER):
    """The FPL page's strip at the missed approach point (flight_plan
    _paint_map_susp_banner's shape), with the proposed words."""
    h = 74
    p.setBrush(STRIP_BG)
    p.setPen(QPen(color, 2))
    p.drawRect(QRectF(1, y, W - 2, h - 1))
    text(p, (10, y + 4, W * 0.55, h * 0.5), words, color, 22, Qt.AlignmentFlag.AlignLeft, bold=True)
    text(p, (10, y + h * 0.48, W * 0.55, h * 0.5), sub, WHITE, 17, Qt.AlignmentFlag.AlignLeft)
    btn = (W * 0.58, y + 9, W * 0.42 - 10, h - 18)
    p.setBrush(color)
    p.drawRect(QRectF(*btn))
    text(p, btn, button, BLACK, 24, bold=True)
    return y + h


def caption(p, y, s):
    text(p, (10, y, W - 20, 26), s, GREY, 15, Qt.AlignmentFlag.AlignLeft)
    return y + 26


def save(img, p, out, name):
    p.end()
    img.save(os.path.join(out, name))
    print(name)


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    app = QApplication(sys.argv)
    fonts = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "src", "pyefis", "fonts")
    for name in ("B612-Regular.ttf", "B612-Bold.ttf"):
        if QFontDatabase.addApplicationFont(os.path.join(fonts, name)) < 0:
            raise SystemExit("no %s in %s" % (name, fonts))
    scenes(out)
    del app


def chip(p, y, s):
    """Today's nav_status chip (FROM > TO > NEXT), where a screen has one."""
    h = 30
    p.fillRect(QRectF(0, y, W, h), QColor("#101010"))
    text(p, (10, y, W - 20, h), s, WHITE, 19, Qt.AlignmentFlag.AlignLeft)
    return y + h


def message(p, y, s, color=AMBER):
    """The guidance computer's APMSG line, as the control head shows it."""
    h = 28
    text(p, (10, y, W - 20, h), s, color, 18, Qt.AlignmentFlag.AlignLeft)
    return y + h


def head(p, y, keys, lit=(), new=()):
    """A row of control head keys; lit keys green-edged, a proposed key cyan."""
    h = 46
    kw = (W - 20) / len(keys)
    for i, k in enumerate(keys):
        if not k:
            continue
        r = (10 + i * kw + 3, y + 4, kw - 6, h - 8)
        p.setBrush(QColor("#202020"))
        p.setPen(QPen(CYAN if k in new else (GREEN if k in lit else GREY), 3 if k in new or k in lit else 1))
        p.drawRect(QRectF(*r))
        text(p, r, k, CYAN if k in new else WHITE, 15 if len(k) > 4 else 18, bold=k in new)
    return y + h


def panel(out, name, title, moments):
    """One picture: a title, then for each moment a caption and its bands."""
    h = 40 + sum(26 + sum(b[0] for b in bands) + 14 for _cap, bands in moments)
    img, p = canvas(h)
    text(p, (10, 4, W - 20, 32), title, WHITE, 21, Qt.AlignmentFlag.AlignLeft, bold=True)
    y = 40
    for cap, bands in moments:
        y = caption(p, y, cap)
        for _h, draw in bands:
            y = draw(p, y)
        y += 14
    save(img, p, out, name)


def B(h, fn, *args, **kw):
    return (h, lambda p, y: fn(p, y, *args, **kw))


FMA_H, LEG_H, STRIP_H, CHIP_H, MSG_H, HEAD_H = 44, 34, 74, 30, 28, 46
KEYS = ("AP", "LVL", "HDG", "NAV", "VS", "ALT")


def scenes(out):
    # Today, as flown in m1 (KTRI RNAV 09, 2026-12-29): the modes and words on
    # the bus at each moment, drawn in the widgets' shapes.
    panel(out, "today.png", "Today (flown, m1): KTRI RNAV 09, the missed approach point", [
        ("At the MAP: the plan suspends, NAV drops to ROL, wings level", [
            B(FMA_H, fma, "AP", "ROL", "", "ALT 2120", ""),
            B(MSG_H, message, "NAV lost: SUSP"),
            B(CHIP_H, chip, "[SUSP]  CODAM > RW09 > ____    LNAV"),
            B(STRIP_H, fpl_strip, "SUSP AT MAP", "", "Fly the missed")]),
        ("8 actions later (23 s): power, LVL, ALT SEL, Fly the missed, VS rate, VS, NAV, ALT SEL", [
            B(FMA_H, fma, "AP", "GPS", "", "VS +700", "ALT"),
            B(CHIP_H, chip, "[LEG]  ____ > BOYVA > BOYVA    TERM  TURN R"),
            B(MSG_H, message, "Nothing on the PFD says what the leg does or what ends it", GREY)]),
    ])

    words_at_map = B(STRIP_H, fpl_strip, "MAP: STRAIGHT AHEAD 096\u00b0",
                     "Fly the missed: right turn to BOYVA", "Fly the missed")
    # From either KTRI MDA the coded climb leg (096 to 2000) ends at the press,
    # so the first leg flown is the turn (m1). The climb leg is drawn only for
    # a go-around from below 2,000 ft (Design review, AER-9397, finding 1).
    turn_leg = B(LEG_H, leg_line, "RIGHT TURN DIRECT BOYVA", "then hold at BOYVA, 4600 FT")
    climb_leg = B(LEG_H, leg_line, "096\u00b0 TO 2000 FT", "then RIGHT turn direct BOYVA")
    missed_ahead = B(LEG_H, leg_line, "STRAIGHT AHEAD 096\u00b0", "Missed: RIGHT to BOYVA, 4600 FT")
    # Option 1: the words, a leg line, and NAV kept through the MAP's suspend.
    panel(out, "option1.png", "Option 1: say it plainly, keep NAV on (no new mode)", [
        ("At the MAP: NAV stays on the final course; the strip says what the airplane does", [
            B(FMA_H, fma, "AP", "GPS", "", "ALT 2120", ""),
            missed_ahead,
            words_at_map]),
        ("After the pilot's climb and Fly the missed: still coupled, the right turn starts at once (as in m1)", [
            B(FMA_H, fma, "AP", "GPS", "", "VS +700", "ALT"),
            turn_leg]),
        ("Only from below 2,000 ft (a balked landing): the climb leg first", [
            B(FMA_H, fma, "AP", "GPS", "", "VS +700", "ALT"),
            climb_leg]),
    ])

    # Option 2: option 1, and Fly the missed also loads the missed approach
    # altitude into ALT SEL, at or past the MAP and never while descending.
    panel(out, "option2.png", "Option 2: Fly the missed also sets the missed approach altitude", [
        ("At the MAP: as option 1, and the strip says what the button sets", [
            B(FMA_H, fma, "AP", "GPS", "", "ALT 2120", ""),
            missed_ahead,
            B(STRIP_H, fpl_strip, "MAP: STRAIGHT AHEAD 096\u00b0",
              "Fly the missed: right turn, ALT SEL 4600", "Fly the missed")]),
        ("Fly the missed: ALT SEL reads 4600 and the PFD says who set it; the turn starts at once", [
            B(FMA_H, fma, "AP", "GPS", "", "VS +700", "ALT 4600"),
            turn_leg,
            B(MSG_H, message, "ALT SEL 4600: the missed approach altitude", CYAN)]),
        ("Pressed while descending: ALT SEL is not changed; the airplane levels at the MDA", [
            B(FMA_H, fma, "AP", "GPS", "", "VS -700", "ALT 2120"),
            B(MSG_H, message, "Descending: ALT SEL left at 2120", AMBER)]),
    ])

    # Option 3: one GO AROUND key: the climb, the missed and the altitude.
    # The key is drawn apart from the mode keys and in no proposed colour:
    # its place and look are Bill's (Design review, finding 6).
    panel(out, "option3.png", "Option 3: one GO AROUND key (a new mode, after IAS mode)", [
        ("A GO AROUND key, apart from the mode keys (place and look not proposed here)", [
            B(HEAD_H, head, KEYS, lit=("AP", "NAV", "ALT")),
            B(HEAD_H, head, ("", "", "", "", "", "GO AROUND"))]),
        ("Pressed at the MAP: power is still the pilot's; everything else starts", [
            B(FMA_H, fma, "AP", "GPS", "", "CLIMB 90 KT", "ALT 4600", boxed=("vert",)),
            turn_leg,
            B(MSG_H, message, "GOING MISSED: ADD POWER (until power is set)", AMBER)]),
        ("Pressed 2 nm early: it climbs at once; the missed starts at the MAP, once climbing above the MDA", [
            B(FMA_H, fma, "AP", "GPS", "", "CLIMB 90 KT", "ALT 4600", boxed=("vert",)),
            B(LEG_H, leg_line, "TO RW09 (MAP), NO TURN", "then RIGHT turn BOYVA, 4600 FT")]),
        ("With the autopilot off: the flight director comes on in the same modes; AP not engaged", [
            B(FMA_H, fma, "FD", "GPS", "", "CLIMB 90 KT", "ALT 4600", boxed=("vert",))]),
    ])

    # The word for the MAP strip, side by side.
    panel(out, "map_words.png", "The strip at the missed approach point: today and proposed", [
        ("Today", [B(STRIP_H, fpl_strip, "SUSP AT MAP", "", "Fly the missed")]),
        ("Proposed: what the airplane is doing, and what the button does", [words_at_map]),
    ])


if __name__ == "__main__":
    main()
