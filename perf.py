"""Performance settings: how smooth the MFD screens are, what draws the dash, and whether the game goes first.
Started as a program it is their window. That is a program of its own, so it works without a tray icon (GNOME has none) and
when the dash can't be seen. It writes performance.json; the dash (host.py) looks at that twice a second."""
import json
import os
import sys
import time

STATE = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "spooner-systems-linux")
FILE, RUNNING = os.path.join(STATE, "performance.json"), os.path.join(STATE, "running.json")
# every: at least this many ms between two draws; glide: bars move between values, which
# redraws the screens at the full screen rate and costs the most; ship: most pictures a second of the 3D
# ship on an MFD (0: as the app does it, 24 to 30)
LEVELS = {
    "off": {"on": False},
    "light": {"on": True, "every": 200, "glide": False, "ship": 15},
    "balanced": {"on": True, "every": 100, "glide": False, "ship": 0},
    "smooth": {"on": True, "every": 50, "glide": True, "ship": 60},
}
USUAL = {"mfd": "balanced", "draw": "gpu", "game_first": True}


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def write(path, d):
    os.makedirs(STATE, mode=0o700, exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(path + ".part", path)


def settings():
    d = dict(USUAL, **read(FILE))
    if d["mfd"] not in LEVELS:
        d["mfd"] = USUAL["mfd"]
    if d["draw"] not in ("gpu", "cpu"):
        d["draw"] = USUAL["draw"]
    d["game_first"] = d["game_first"] is not False
    return d


def alive(pid):
    try:
        with open("/proc/%d/cmdline" % pid, "rb") as f:
            return b"host.py" in f.read()
    except (OSError, TypeError):
        return False


def used(pid):
    """Processor seconds used so far by the dash and everything it started."""
    kids, spent = {}, {}
    for p in os.listdir("/proc"):
        if p.isdigit():
            try:
                with open("/proc/%s/stat" % p) as f:
                    v = f.read().rpartition(")")[2].split()
            except OSError:
                continue
            kids.setdefault(int(v[1]), []).append(int(p))
            spent[int(p)] = (int(v[11]) + int(v[12])) / os.sysconf("SC_CLK_TCK")
    out, todo = {}, [pid]
    while todo:
        p = todo.pop()
        if p in spent:
            out[p] = spent[p]
            todo += kids.get(p, [])
    return out


def main():
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QButtonGroup, QCheckBox, QGroupBox, QLabel, QPushButton, QRadioButton, QVBoxLayout, QWidget

    a = QApplication(sys.argv[:1])
    a.setApplicationName("Spooner Systems Performance")
    a.setDesktopFileName("spooner-systems-performance")
    w = QWidget()
    w.setWindowTitle("Spooner Systems - performance")
    w.setMinimumWidth(500)
    lay, now, buttons = QVBoxLayout(w), settings(), {}

    def put(**d):
        now.update(d)
        write(FILE, dict(read(FILE), **{k: now[k] for k in USUAL}, **{k: v for k, v in d.items() if k not in USUAL}))
        show()

    def group(title, key, choices, note):
        box, bg = QGroupBox(title), QButtonGroup(w)
        v = QVBoxLayout(box)
        for value, text in choices:
            b = QRadioButton(text)
            b.setObjectName(key + "-" + value)
            b.setChecked(now[key] == value)
            buttons[key, value] = b
            b.toggled.connect(lambda on, value=value: on and put(**{key: value}))
            bg.addButton(b)
            v.addWidget(b)
        n = QLabel(note)
        n.setWordWrap(True)
        v.addWidget(n)
        lay.addWidget(box)

    group("MFD smoothness", "mfd", (
        ("off", "Off - 2 updates a second, as in the original app"),
        ("light", "Light - up to 5 a second"),
        ("balanced", "Balanced - up to 10 a second"),
        ("smooth", "Smooth - up to about 15 a second, gliding bars, ship at up to 60 FPS (costs the most)")), "Changes at once. It only does work while an MFD is on show.")
    group("What draws the dash", "draw", (
        ("gpu", "Graphics card - least work for the processor"),
        ("cpu", "Processor only - leaves the graphics card to the game, no 3D ship or 3D map")),
        "If the game is held back by the graphics card, try Processor only. If it is held back by the processor, keep Graphics card.")
    first = QCheckBox("The game goes first when the processor is busy")
    first.setObjectName("game_first")
    first.setChecked(now["game_first"])
    first.toggled.connect(lambda on: put(game_first=on))
    lay.addWidget(first)
    say, again = QLabel(), QPushButton("Restart the dash to use this")
    say.setWordWrap(True)
    again.clicked.connect(lambda: put(restart=time.time()))
    lay.addWidget(say)
    lay.addWidget(again)
    about = QLabel("Unofficial Linux wrapper by CySpiegel, LGPL v3. Spooner Systems itself belongs to CitizenSpooner, who holds all rights to it. Uses Qt and PySide6 under the LGPL v3: "
                   "<a href='https://github.com/CySpiegel/spooner-linux-wrapper/blob/main/THIRD-PARTY-NOTICES.md'>licenses and source code</a>.")
    about.setWordWrap(True)
    about.setOpenExternalLinks(True)
    lay.addWidget(about)
    seen = {}

    def show():
        now.update(settings())                     # changed from the tray menu meanwhile
        for (k, v), b in buttons.items():
            if now[k] == v and not b.isChecked():
                b.blockSignals(True)
                b.setChecked(True)
                b.blockSignals(False)
        r = read(RUNNING)
        up = alive(r.get("pid"))
        retry = r.get("draw") == "safe" and now["draw"] == "gpu"
        again.setText("Restart the dash and try the graphics card again" if retry else "Restart the dash to use this")
        again.setVisible(up and (retry or r.get("asked") != now["draw"] or (now["game_first"] and not r.get("game_first"))))
        if not up:
            say.setText("The dash isn't running. This is used when you start it.")
            seen.clear()
            return
        text = "Now drawn by: " + {"gpu": "graphics card", "cpu": "processor", "safe": "processor, 3D by the graphics card (the graphics card alone gave a blank window)"}.get(r.get("draw"), "?")
        if r.get("game_first") and not now["game_first"]:
            text += "\nTo stop letting the game go first, quit the dash and start it again."
        t, u = time.time(), used(r["pid"])
        if seen.get("pid") == r["pid"] and t - seen["t"] > .5:
            spent = sum(max(0, v - seen["u"].get(p, 0)) for p, v in u.items()) / (t - seen["t"])
            seen["say"] = "\nThe dash uses %.1f%% of your processor right now." % (100 * spent / (os.cpu_count() or 1))
        if seen.get("pid") != r["pid"] or t - seen["t"] > .5:
            seen.update(pid=r["pid"], t=t, u=u)
        say.setText(text + seen.get("say", "\nMeasuring..."))
    tick = QTimer(w, interval=2000)
    tick.timeout.connect(show)
    tick.start()
    show()
    w.show()
    return a.exec()


if __name__ == "__main__":
    sys.exit(main())
