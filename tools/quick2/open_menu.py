#  SPDX-License-Identifier: GPL-2.0-or-later
"""QUICK2 (AER-9674): a DDB_PATCH that opens the system menu 38 s after it is
built, so a capture run shows the overlay over the main window's HSI under
each way (tools/quick2/bl.sh and pi.sh, the cap-menu-* runs)."""
from PyQt6.QtCore import QTimer

from pyefis import system_menu

_init = system_menu.SystemMenu.__init__


def _init_and_open(self, *a, **k):
    _init(self, *a, **k)
    QTimer.singleShot(38000, self.open_menu)


system_menu.SystemMenu.__init__ = _init_and_open
