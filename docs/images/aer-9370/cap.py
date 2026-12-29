import json, sys
from PyQt6.QtWidgets import QApplication, QScrollArea
app = QApplication(sys.argv)
from pyefis.instruments import data_status
s = open("/tmp/aer9370_cat.json").read()
doc = json.loads(s[s.find("{"):])
pk = data_status.PackPicker(doc=doc)
pk.setStyleSheet("background:#0B1015;")
pk.resize(1024, 600)
pk.show(); app.processEvents()
area = [a for a in pk.findChildren(QScrollArea)][0]
area.verticalScrollBar().setValue(area.verticalScrollBar().maximum())
app.processEvents()
pk.grab().save(sys.argv[1])
print(sorted(r for r in pk.rows if r.startswith("charts")))
