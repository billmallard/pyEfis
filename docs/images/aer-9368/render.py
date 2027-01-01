import sys
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QPalette, QColor
app = QApplication([])
from pyefis.instruments import data_status
status, out, w, h = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
kw = {}
if len(sys.argv) > 5:
    kw["data_config_path"] = sys.argv[5]
ds = data_status.DataStatus(status_path=status, **kw)
pal = ds.palette(); pal.setColor(QPalette.ColorRole.Window, QColor(0, 0, 0)); ds.setPalette(pal); ds.setAutoFillBackground(True)
ds.resize(w, h); ds.show(); app.processEvents()
ds.grab().save(out)
print(out, ds._pack_span, ds.btn_continue.y())
