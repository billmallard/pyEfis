# AER-9369 / PACKSIZE1 (pyEfis#1099): install picker evidence

`picker_800x480.png`: the "Select data to install" picker rendered offscreen
from the `SIZED` test catalog in `tests/instruments/test_data_status.py`
(installed_bytes present), with `terrain-us-east` checked. It shows both
sizes per row, the room the selection needs (10 GB installed + the 4 GB zip
held while it unpacks = 14 GB; the two current packs are skipped), and the
installed total on the storage line (7.0 GB + 100 MB).

This is a synthetic catalog, not a bench screenshot. The bench screenshots
(Pi 5, Beelink) wait on a published manifest carrying `installed_bytes`.

```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=src:tests/instruments python3 - <<'PY'
import glob
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QFontDatabase
app = QApplication([])
for f in glob.glob("<matplotlib>/mpl-data/fonts/ttf/DejaVuSans*.ttf"):
    QFontDatabase.addApplicationFont(f)
from pyefis.instruments import data_status
import test_data_status as t
pk = data_status.PackPicker(doc=t.SIZED, on_change_storage=lambda: None,
                            font_family="DejaVu Sans")
pk.checks["terrain-us-east"].setChecked(True)
pk.resize(800, 480); pk.grab().save("picker_800x480.png")
PY
```
