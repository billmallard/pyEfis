import hashlib, sys
sys.path.insert(0, ".")
import tests.mock_db.client, tests.mock_db.scheduler
sys.modules["pyavtools.fix.client"] = tests.mock_db.client
sys.modules["pyavtools.scheduler"] = tests.mock_db.scheduler
sys.path.insert(0, "tools")
from PyQt6.QtWidgets import QApplication
app = QApplication([])
import render_instrument as ri
ri._setup_fix()
from pyefis.instruments import hsi
for layout in ("top_panel", "corners", "split", "none"):
    for size in ((400, 400), (528, 403)):
        w = hsi.HSI(font_percent=0.06)
        w.readout_layout = layout
        w.resize(*size)
        w.navsrcdb = object(); w._navsrc = 2
        for n in (1, 2):
            setattr(w, "bearing%d_enabled" % n, True)
            w.brgdb[n] = object(); w.brgsrcdb[n] = object(); w._brgOn[n] = True
            w._brg[n] = 30.0 * n; w._brgOld[n] = w._brgBad[n] = w._brgFail[n] = False
            w._brgSrc[n] = n - 1
        img = w.grab().toImage()
        b = img.constBits(); b.setsize(img.sizeInBytes())
        print(layout, size, hashlib.sha256(bytes(b)).hexdigest()[:16])
