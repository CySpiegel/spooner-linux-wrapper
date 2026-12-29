"""First launch: get Spooner Systems from its official page, or point at a folder you already have."""
import os
import shutil
import sys
import tarfile
import threading
import urllib.request

os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QLabel, QMessageBox, QProgressBar,  # noqa: E402
                               QPushButton, QVBoxLayout, QWidget)

OFFICIAL = "https://github.com/citizenspooner/SpoonerSystems-Beta/archive/refs/tags/v%s.tar.gz"
CONF = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "spooner-systems-linux")
DEST = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "spooner-systems-linux", "app")
GUESS = 940 * 10**6                                # GitHub doesn't say how big it is


def is_app(d):
    return os.path.isfile(os.path.join(d, "app", "index.html")) and os.path.isdir(os.path.join(d, "server"))


def remember(d):
    os.makedirs(CONF, exist_ok=True)
    with open(os.path.join(CONF, "app-folder"), "w", encoding="utf-8") as f:
        f.write(d + "\n")


def wanted():
    """The app version this wrapper was tested with."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "APP-VERSION"), encoding="utf-8") as f:
        return f.read().strip()


class Stopped(Exception):
    pass


class Counted:
    """The download as a file, counting as it goes."""

    def __init__(self, r, tell, stop):
        self.r, self.tell, self.stop, self.n = r, tell, stop, 0

    def read(self, size=-1):
        if self.stop.is_set():
            raise Stopped
        b = self.r.read(size)
        self.n += len(b)
        self.tell(self.n)
        return b


def fetch(tell, stop, url=None):
    """Download and unpack into DEST. Only a complete download ever gets that name."""
    url = url or OFFICIAL % wanted()
    part = DEST + ".part"
    shutil.rmtree(part, ignore_errors=True)
    os.makedirs(part)
    if shutil.disk_usage(part).free < 3 * 10**9:
        raise OSError("there isn't enough room: about 3 GB is needed in " + os.path.dirname(DEST))
    try:
        with urllib.request.urlopen(url, timeout=60) as r, tarfile.open(fileobj=Counted(r, tell, stop), mode="r|gz") as t:
            for m in t:
                m.name = m.name.partition("/")[2]  # GitHub puts everything in one folder
                if m.name:
                    t.extract(m, part, filter="data")
        if not is_app(part):
            raise OSError("the download wasn't what was expected")
        shutil.rmtree(DEST, ignore_errors=True)
        os.rename(part, DEST)
    finally:
        shutil.rmtree(part, ignore_errors=True)


class Window(QWidget):
    moved = Signal(int)
    ended = Signal(str)

    def __init__(self):
        super().__init__()
        self.ok, self.stop, self.busy = False, threading.Event(), False
        self.setWindowTitle("Spooner Systems - first start")
        self.setMinimumWidth(520)
        text = QLabel("<b>Spooner Systems isn't on this PC yet.</b><br><br>It can be downloaded from its official GitHub page now: about 940 MB, "
                      "and 2 GB once unpacked. It belongs to CitizenSpooner, who holds all rights to it, under its own "
                      "<a href='https://github.com/citizenspooner/SpoonerSystems-Beta/blob/main/LICENSE'>license</a>.<br><br>"
                      "This Linux wrapper is unofficial and not supported by them.")
        text.setWordWrap(True)
        text.setOpenExternalLinks(True)
        self.bar, self.say = QProgressBar(), QLabel()
        self.bar.setRange(0, 1000)
        self.bar.hide()
        self.get, self.have, self.no = QPushButton("Download"), QPushButton("I already have it..."), QPushButton("Cancel")
        self.get.setDefault(True)
        self.get.clicked.connect(self.start)
        self.have.clicked.connect(self.pick)
        self.no.clicked.connect(self.close)
        row = QHBoxLayout()
        for b in (self.have, self.no, self.get):
            row.addWidget(b)
        lay = QVBoxLayout(self)
        for w in (text, self.bar, self.say):
            lay.addWidget(w)
        lay.addLayout(row)
        self.moved.connect(self.show_moved)
        self.ended.connect(self.finish)

    def show_moved(self, mb):
        self.bar.setValue(min(990, mb * 10**9 // GUESS))
        self.say.setText("%d MB of about 940 MB" % mb)

    def start(self):
        self.busy = True
        self.get.setEnabled(False)
        self.have.setEnabled(False)
        self.bar.show()
        last = [-1]

        def tell(n):
            if n // 10**6 != last[0]:
                last[0] = n // 10**6
                self.moved.emit(last[0])

        def run():
            try:
                fetch(tell, self.stop, os.environ.get("SPOONER_APP_URL"))
                self.ended.emit("")
            except Stopped:
                self.ended.emit("stopped")
            except Exception as e:
                self.ended.emit("The download didn't finish: %s" % e)
        threading.Thread(target=run, daemon=True).start()

    def finish(self, why):
        self.busy = False
        if why and not self.stop.is_set():
            QMessageBox.warning(self, "Spooner Systems", why)
            self.get.setEnabled(True)
            self.have.setEnabled(True)
            self.bar.hide()
            self.say.clear()
            return
        if not why:
            remember(DEST)
            self.ok = True
        self.close()

    def pick(self):
        d = QFileDialog.getExistingDirectory(self, "Pick your Spooner Systems folder", os.path.expanduser("~"))
        if d and is_app(d) and os.access(d, os.W_OK):
            remember(d)
            self.ok = True
            self.close()
        elif d:
            QMessageBox.warning(self, "Spooner Systems", "That isn't a Spooner Systems folder you can write to.")

    def closeEvent(self, e):
        if self.busy:                              # let the unpacking stop and clean up after itself
            self.stop.set()
            self.say.setText("Stopping...")
            e.ignore()


def main():
    if is_app(DEST):
        remember(DEST)
        return 0
    a = QApplication(sys.argv[:1])
    a.setDesktopFileName("spooner-systems")
    w = Window()
    w.show()
    a.exec()
    return 0 if w.ok else 1


if __name__ == "__main__":
    sys.exit(main())
