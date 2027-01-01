"""AIGLYPH1 (AER-9373, pyEfis#1095): tools/svs_capture.py with the horizon
heading marks on (svs_capture leaves them at the AI's default, off), so the
labels this item changes are in the captured frame. Same arguments as
svs_capture; run it from the checkout under test with PYTHONPATH=<it>/src.
"""
import os
import sys

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, "..", "..", "..", "tools"))

# svs_capture swaps in the mock FIX client at import: it must come first.
import svs_capture  # noqa: E402
from pyefis.instruments.ai import ai_widget  # noqa: E402

_init = ai_widget.AI.__init__


def _init_with_marks(self, *a, **k):
    _init(self, *a, **k)
    self.horizon_heading_marks = True
    self.horizon_heading_label_interval = 30   # the Pi's served screen


ai_widget.AI.__init__ = _init_with_marks

sys.exit(svs_capture.main(sys.argv[1:]))
