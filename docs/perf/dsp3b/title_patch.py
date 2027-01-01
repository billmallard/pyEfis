# DSP3b (AER-8906): the DSP3j probe titles every gui.Main "DDB-MAIN" before
# show. Give each display's window its own title back, as pyEfis sets it.
from PyQt6.QtWidgets import QMainWindow
from pyefis import gui


def _title(self, title):
    if title == "DDB-MAIN" and getattr(self, "display", None) is not None:
        title = "pyEFIS %s" % self.display["name"]
    QMainWindow.setWindowTitle(self, title)


gui.Main.setWindowTitle = _title
