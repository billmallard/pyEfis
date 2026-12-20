"""AER-8477 (XPDR3): sheet.png from this run's frames. Each frame is the
Beelink's 1920x1080 x11grab; the cell is the xpdr instrument's area
(x 60-1110, y 70-690, from render_screen.py's geometry) at 1:2, captioned
with its case and verdict from steps.jsonl.

    IFLAG_FONT_DIR=<dir of DejaVu TTFs, if not installed> QT_QPA_PLATFORM=offscreen \\
      python docs/images/aer8477_xpdr/bench_run2/make_sheet.py
"""
import json
import os

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter
from PyQt6.QtWidgets import QApplication

HERE = os.path.dirname(os.path.abspath(__file__))
CELLS = [
    ("00_start", "start: X-Plane's 1200, ALT, replying"),
    ("A_pending", "A: keypad, 452- pending, nothing sent"),
    ("A", "A: 4521 sent once, X-Plane reports it"),
    ("B", "B: IDENT lit from XPDRIDENT"),
    ("C", "C: STBY reported, STBY key lit"),
    ("D", "D: 7700 entered, XPDRSPECIAL 3: EMERG"),
    ("E", "E: VFR, X-Plane's 1200"),
    ("F_knob_edit", "F: knob edit 2345, cursor, not sent"),
    ("G", "G: rel_xpndr failed in X-Plane"),
]
CROP = QRect(60, 70, 1050, 620)

app = QApplication.instance() or QApplication([])
font_dir = os.environ.get("IFLAG_FONT_DIR")
for f in sorted(os.listdir(font_dir)) if font_dir else ():
    if f.lower().endswith(".ttf"):
        QFontDatabase.addApplicationFont(os.path.join(font_dir, f))
verdicts = {}
for line in open(os.path.join(HERE, "steps.jsonl")):
    step = json.loads(line)["step"]
    if step.startswith(("PASS ", "FAIL ")):
        verdicts[step.split()[1]] = step.split()[0]
cw, ch, lab, cols = CROP.width() // 2, CROP.height() // 2, 24, 3
rows = (len(CELLS) + cols - 1) // cols
sheet = QImage(cols * cw, rows * (ch + lab), QImage.Format.Format_RGB32)
sheet.fill(QColor("#3a3f47"))
p = QPainter(sheet)
font = QFont("DejaVu Sans")
font.setPixelSize(14)
p.setFont(font)
for i, (name, caption) in enumerate(CELLS):
    x, y = (i % cols) * cw, (i // cols) * (ch + lab)
    case = name.split("_")[0]
    text = caption + ("  [%s]" % verdicts[case] if case in verdicts else "")
    p.setPen(QColor("#ffffff"))
    p.drawText(QRect(x, y, cw, lab), Qt.AlignmentFlag.AlignCenter, text)
    frame = QImage(os.path.join(HERE, "frames", name + ".png")).copy(CROP)
    p.drawImage(x, y + lab, frame.scaled(
        cw, ch, Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation))
p.end()
sheet.save(os.path.join(HERE, "sheet.png"))
print("wrote", os.path.join(HERE, "sheet.png"))
