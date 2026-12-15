"""Render the About screen with each MAGMODEL value (MAGVAR2).

    LD_LIBRARY_PATH=<qt libs> QT_QPA_PLATFORM=offscreen PYTHONPATH=src \
        python3 docs/images/magvar2/render.py docs/images/magvar2
"""
import json
import os
import sys
import tempfile

from PyQt6.QtWidgets import QApplication

import pyavtools.fix as fix
from pyefis import build_identity
from pyefis.instruments import about


class DB:
    def __init__(self, **values):
        self.values = values

    def get_item(self, key, wait=True):
        if key not in self.values:
            raise KeyError(key)
        return type("Item", (), {"value": self.values[key]})()


out = sys.argv[1]
app = QApplication([])
build_identity.pyefis_build = lambda: "baseline-2026-12-11"
status = os.path.join(tempfile.mkdtemp(), "status.json")
with open(status, "w") as f:
    json.dump({"installed": [], "updater": {"version": "0.9.0", "build": "v0.9.0"}}, f)
for name, value in (("builtin", "WMM2025 BUILTIN"), ("pack", "WMM2025v2 PACK"), ("none", None)):
    vals = {"GATEWAY_VERSION": "2.3.0", "GATEWAY_BUILD": "commit 0123456789ab"}
    if value is not None:
        vals["MAGMODEL"] = value
    fix.db = DB(**vals)
    w = about.AboutSystem(status_path=status)
    w.resize(1024, 600)
    w.show()
    app.processEvents()
    w.reload()
    app.processEvents()
    w.grab().save(os.path.join(out, "about-%s.png" % name))
