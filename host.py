"""Spooner Systems on Linux: the window, tray icon, on-screen notifications and key presses.
Takes the place of bin/SpoonerSystems.exe; the page and backend are the app's own.
Usage: host.py <app folder>"""
import ctypes
import glob
import json
import os
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request

OURS = ("LD_LIBRARY_PATH", "SSL_CERT_FILE", "QT_QPA_PLATFORM", "QTWEBENGINE_CHROMIUM_FLAGS", "PYTHONDONTWRITEBYTECODE",
        "PYTHONNOUSERSITE", "SPOONER_LIBS")
STARTED_WITH = {k[len("SPOONER_WAS_"):]: v for k, v in os.environ.items() if k.startswith("SPOONER_WAS_")}

# As an X11 program (through XWayland on Wayland): only there can a window refuse the keyboard,
# stay on top and choose its place, which a dash beside a game needs.
os.environ.setdefault("QT_QPA_PLATFORM", os.environ.get("SPOONER_QT_PLATFORM", "xcb"))
STATE = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "spooner-systems-linux")
SOFT_FILE = os.path.join(STATE, "safe-drawing")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import perf  # noqa: E402

SPEED = perf.settings()
# gpu, cpu (the graphics card isn't used at all) or safe (see App.check_picture)
DRAW = "cpu" if SPEED["draw"] == "cpu" else "safe" if os.environ.get("SPOONER_SOFTWARE") == "1" or os.path.exists(SOFT_FILE) else "gpu"
SOFT = DRAW != "gpu"
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--autoplay-policy=no-user-gesture-required " + {
    "gpu": "--ignore-gpu-blocklist", "safe": "--ignore-gpu-blocklist --disable-gpu-compositing", "cpu": "--disable-gpu --disable-gpu-compositing --disable-3d-apis"}[DRAW])

from PySide6.QtCore import QEvent, QFile, QIODevice, QObject, QPoint, QRect, QStandardPaths, Qt, QTimer, QUrl, Signal, Slot  # noqa: E402
from PySide6.QtGui import QAction, QColor, QCursor, QFont, QIcon, QPainter, QPixmap  # noqa: E402
from PySide6.QtWebChannel import QWebChannel  # noqa: E402
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEnginePermission, QWebEngineProfile, QWebEngineScript, QWebEngineSettings  # noqa: E402
from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QMessageBox, QSystemTrayIcon, QVBoxLayout, QWidget  # noqa: E402

import keys  # noqa: E402
import shortcut  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(HERE))
DATA = os.path.join(ROOT, "data")
TABS = {"suit": "On Foot", "flight": "Flight", "ground": "Ground", "mfd": "MFD", "fleet": "Social", "map": "Map", "org": "Org",
        "keys": "Keybinds", "mining": "Mining", "bp": "Blueprints", "custom": "Custom", "server": "Server"}
PANEL = re.compile(r"^(panel|mfd):[a-z0-9_]{1,20}$")
ORG = re.compile(r"^org:[A-Za-z0-9_-]{1,40}$")
WEB = Qt.WindowType
# what the page may ask for that this version hasn't got: the text reader, stick inputs and combined windows (see README)
NOT_HERE = {"scan-set", "scan-want", "scan-lesson", "scan-label", "scan-ov", "scan-ov-test", "shot", "spot-set", "spot-want", "guide",
            "inputs-set", "inputs-seat", "inputs-live", "inputs-test", "inputs-cal", "group", "group-ready", "glass", "corner"}
log_lock = threading.Lock()


def log(msg):
    line = time.strftime("%Y-%m-%d %H:%M:%S  ") + msg
    print(line, flush=True)
    try:
        with log_lock, open(os.path.join(DATA, "app.log"), "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def load(name):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8-sig") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save(name, d):
    try:
        tmp = os.path.join(DATA, name + ".part")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
        os.replace(tmp, os.path.join(DATA, name))
    except OSError as e:
        log("could not save %s: %s" % (name, e))


NOPROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def ask(port, path, body=None, timeout=2):
    rq = urllib.request.Request("http://127.0.0.1:%d/%s" % (port, path), data=body, method="PUT" if body is not None else "GET",
                                headers={"Content-Type": "application/json"} if body is not None else {})
    with NOPROXY.open(rq, timeout=timeout) as r:
        return r.read()


# What the page expects of its Windows host (chrome.webview), on top of Qt's own channel
SHIM = """(function(){
 const ls=new Set(), q=[], last={}; let b=null;
 const give=(f,m)=>{try{f({data:m,source:wv})}catch(e){console.error(e)}};
 const wv={postMessage(m){m=typeof m==='string'?m:JSON.stringify(m); b?b.fromPage(m):q.push(m)},
  // what the app said before the page was listening (what it can do, which windows are out) is said again
  addEventListener(t,f){if(t!=='message'||ls.has(f))return; ls.add(f);
   setTimeout(()=>{for(const k in last) ls.has(f)&&give(f,last[k])})}, removeEventListener(t,f){ls.delete(f)}};
 window.chrome=window.chrome||{}; Object.defineProperty(window.chrome,'webview',{value:wv});
 new QWebChannel(qt.webChannelTransport,c=>{b=c.objects.host;
  b.toPage.connect(m=>{const t=JSON.parse(m).type; if(t==='host'||t==='see'||t==='popped') last[t]=m; for(const f of [...ls]) give(f,m)});
  q.splice(0).forEach(m=>b.fromPage(m)); b.fromPage('{"type":"linux-ready"}')});
})();"""


class Page(QWebEnginePage):
    def acceptNavigationRequest(self, url, kind, main):
        return not main or (url.host() == "127.0.0.1" and url.port() == app.port)     # never anywhere but the dash

    def createWindow(self, kind):
        return None

    def javaScriptConsoleMessage(self, level, msg, line, src):
        if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
            log("page error: %s (%s:%s)" % (msg[:300], src.rsplit("/", 1)[-1], line))


class Bridge(QObject):
    toPage = Signal(str)
    got = Signal(str)

    @Slot(str)
    def fromPage(self, m):
        self.got.emit(m)


class Dash(QWidget):
    """The main window, or (solo) one tab, panel or org in a window of its own."""
    EDGE = 5

    def __init__(self, solo=""):
        super().__init__(None, WEB.Window | WEB.FramelessWindowHint | WEB.WindowDoesNotAcceptFocus)
        self.solo, self.locked, self.name = solo, False, TABS.get(solo, "Org" if solo.startswith("org:") else "Panel" if solo else "")
        self.see, self.hover, self.ghost, self.by_hand, self.away, self.ready = 100, True, False, False, False, False
        self.typing_from, self.typing, self.shown_at = None, False, 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle(app.cfg.get("name", "Spooner Systems") + (" - " + self.name if solo else ""))
        self.setStyleSheet("background:#04080d")
        self.setMouseTracking(True)
        self.setMinimumSize(*((120, 60) if solo else (640, 270)))
        self.view = QWebEngineView(self)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        page = Page(app.profile, self.view)
        page.setBackgroundColor(QColor("#04080d"))
        self.bridge = Bridge()
        self.bridge.got.connect(self.on_message)
        ch = QWebChannel(page)
        ch.registerObject("host", self.bridge)
        page.setWebChannel(ch)
        self.view.setPage(page)
        page.renderProcessTerminated.connect(lambda *a: (log("web engine stopped: reloading"), QTimer.singleShot(2000, self.go)))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(*[self.EDGE] * 4)
        lay.addWidget(self.view)
        self.later = QTimer(self, singleShot=True, interval=600)
        self.later.timeout.connect(self.remember)
        self.watch = QTimer(self, interval=150)
        self.watch.timeout.connect(self.fade)

    # ---- where it is
    @property
    def floating(self):
        return bool(self.solo) or app.cfg.get("mode") != "edge"

    def place(self):
        self.layout().setContentsMargins(*[self.EDGE if self.floating else 0] * 4)
        if not self.floating:
            self.setGeometry(app.target().geometry())
            return
        c = app.pops.get(self.solo, {}) if self.solo else {k[3:].lower(): app.cfg.get(k, 0) for k in ("winX", "winY", "winW", "winH")}
        r = QRect(int(c.get("x", 0)), int(c.get("y", 0)), int(c.get("w", 0)), int(c.get("h", 0)))
        if r.width() < 60 or r.height() < 40 or not any(s.geometry().intersects(r) for s in app.qt.screens()):
            g = app.target().availableGeometry()
            w = min(420 if PANEL.match(self.solo) else 1000 if self.solo else 1600, g.width() * 9 // 10)
            r = QRect(0, 0, w, w * 9 // (16 if self.solo else 24))
            r.moveCenter(g.center())
        self.setGeometry(r)

    def remember(self):
        if not self.floating or self.isMaximized() or not self.isVisible():
            return
        g = self.geometry()
        if self.solo:
            app.pops.setdefault(self.solo, {}).update(x=g.x(), y=g.y(), w=g.width(), h=g.height())
            save("popouts.json", app.pops)
        else:
            app.cfg.update(winX=g.x(), winY=g.y(), winW=g.width(), winH=g.height())
            app.save_cfg()

    def moveEvent(self, e):
        self.later.start()

    def resizeEvent(self, e):
        self.later.start()

    def changeEvent(self, e):
        if e.type() == QEvent.Type.WindowStateChange:
            self.tell_host()

    def pinned(self):
        return app.pops.get(self.solo, {}).get("pinned", True) if self.solo else bool(app.cfg.get("pinned"))

    def pin(self, on):
        if self.solo:
            app.pops.setdefault(self.solo, {})["pinned"] = on
            save("popouts.json", app.pops)
        else:
            app.cfg["pinned"] = on
            app.save_cfg()
        shown = self.isVisible()
        self.setWindowFlag(WEB.WindowStaysOnTopHint, on)
        if shown:
            self.show()
        self.tell_host()

    def edge_at(self, p):
        e, m = Qt.Edge(0), self.EDGE + 3
        if p.x() < m:
            e |= Qt.Edge.LeftEdge
        if p.x() >= self.width() - m:
            e |= Qt.Edge.RightEdge
        if p.y() < m:
            e |= Qt.Edge.TopEdge
        if p.y() >= self.height() - m:
            e |= Qt.Edge.BottomEdge
        return e

    def mouseMoveEvent(self, e):
        on, E, C = self.edge_at(e.position().toPoint()), Qt.Edge, Qt.CursorShape
        lr, tb = on & (E.LeftEdge | E.RightEdge), on & (E.TopEdge | E.BottomEdge)
        if not self.floating or self.locked:
            shape = C.ArrowCursor
        elif lr and tb:
            shape = C.SizeFDiagCursor if bool(on & E.LeftEdge) == bool(on & E.TopEdge) else C.SizeBDiagCursor
        else:
            shape = C.SizeHorCursor if lr else C.SizeVerCursor
        self.setCursor(shape)

    def mousePressEvent(self, e):
        on = self.edge_at(e.position().toPoint())
        if self.floating and not self.locked and on:
            self.windowHandle().startSystemResize(on)

    # ---- see-through
    def fade(self):
        solid = self.hover and self.frameGeometry().contains(QCursor.pos()) and not self.ghost
        want = 1.0 if solid else self.see / 100
        if abs(self.windowOpacity() - want) > 0.01:
            self.setWindowOpacity(want)

    def set_see(self, d):
        if isinstance(d.get("a"), (int, float)):
            self.see = max(20, min(100, int(d["a"])))
        if isinstance(d.get("hover"), bool):
            self.hover = d["hover"]
        if isinstance(d.get("ghost"), bool) and self.windowHandle():
            self.ghost = d["ghost"]
            self.windowHandle().setFlag(WEB.WindowTransparentForInput, self.ghost)
        if self.solo:
            app.pops.setdefault(self.solo, {}).update(see=self.see, hover=self.hover)
            save("popouts.json", app.pops)
        self.fade()
        self.watch.start() if self.see < 100 else self.watch.stop()
        self.send(type="see", a=self.see, hover=self.hover, ghost=self.ghost)

    # ---- the page
    def go(self):
        q = ""
        if self.solo:
            s = self.solo
            if s.startswith("org:"):
                s = "org&org=" + urllib.parse.quote(s[4:])
            elif s.startswith("mfd:"):
                s = "panel&mfd=" + s[4:]
            elif s.startswith("panel:"):
                s = "panel&panel=" + s[6:]
            q = "?solo=" + s + "&host=window"
        elif self.floating:
            q = "?host=window"
        self.view.load(QUrl("http://127.0.0.1:%d/%s" % (app.port, q)))

    def send(self, **d):
        self.bridge.toPage.emit(json.dumps(d))

    def tell_host(self):
        d = {"type": "host", "mode": "window" if self.floating else "edge", "pinned": self.pinned(), "filled": self.floating and self.isMaximized(),
             "mirror": True, "browser": True, "copy": True, "overlay": bool(app.cfg.get("overlay", True)), "ovsize": app.cfg.get("overlaySize", "m"),
             "inputs": False, "scanner": False, "rocks": False, "scanov": False, "shot": False, "spotter": False, "spot": False, "scan": False}
        if not self.solo:
            d.update(app.screens(), monitor=app.cfg.get("monitor", ""), cfgmode=app.cfg.get("mode", "window"),
                     auto=app.auto_screen().name(), on=(self.screen() or app.target()).name())
        self.send(**d)

    # The window tells the desktop that it doesn't want the keyboard, so tapping it never takes you out of the game. But then
    # the game also kept the mouse when you switched to the dash on purpose (Alt-Tab, the dock), and every click went to the
    # game. The desktop says "take the focus if you want it" (WM_TAKE_FOCUS) for both: take it, unless it came with a click.
    def nativeEvent(self, kind, message):
        try:
            if bytes(kind) == b"xcb_generic_event_t":
                e = ctypes.string_at(int(message), 32)
                k = e[0] & 127
                if k == 4 or k == 35 and struct.unpack_from("=H", e, 8)[0] in (4, 18):      # a click or a touch
                    app.pressed_at = time.monotonic()
                elif k == 33:                                            # a client message
                    what, proto, when = struct.unpack_from("=III", e, 8)
                    if what == app.win.atom("WM_PROTOCOLS") and proto == app.win.atom("WM_TAKE_FOCUS"):
                        QTimer.singleShot(120, lambda: self.switched_to(when))
        except Exception as x:
            log("focus: %r" % x)
        return False, 0

    def switched_to(self, when):
        now = time.monotonic()
        if now - app.pressed_at > 0.4 and now - self.shown_at > 1 and self.isVisible() and not self.typing and not app.quitting:
            app.win.game_in_front()                                      # remembers the game, for the buttons
            app.win.take_focus(int(self.winId()), when)

    def showEvent(self, e):
        self.shown_at = time.monotonic()                                 # a new window doesn't take it either

    def take_keys(self, on):
        """A text box on the page has the focus: take the keyboard, and give it back to the game after."""
        h, self.typing = self.windowHandle(), on
        if on:
            if self.typing_from is None:
                a = app.win.active()
                self.typing_from = a if a != int(self.winId()) else None
            h.setFlag(WEB.WindowDoesNotAcceptFocus, False)
            h.requestActivate()
            self.activateWindow()
            self.view.setFocus()
        else:
            h.setFlag(WEB.WindowDoesNotAcceptFocus, True)
            if self.typing_from and app.win.active() == int(self.winId()):
                app.win.activate(self.typing_from)
            self.typing_from = None

    def on_message(self, m):
        if m.startswith("mirror:"):                # page data, never an order
            if not self.solo:
                app.mirror(m[7:])
            return
        try:
            d = json.loads(m)
            t = d.get("type")
        except (ValueError, AttributeError):
            return
        f = getattr(self, "do_" + str(t).replace("-", "_"), None)
        if not f and t not in app.unknown and t not in NOT_HERE:
            app.unknown.add(t)
            log("message not known here: " + str(t)[:40])
        if f:
            try:
                f(d)
            except Exception as e:
                log("message %s: %r" % (t, e))

    def do_linux_ready(self, d):
        self.ready = True
        self.tell_host()
        self.set_see({})
        if not self.solo:
            app.tell_popped()

    def do_lock(self, d): self.locked = d.get("on") is True
    def do_debug(self, d): log("page: " + json.dumps(d)[:400])
    def do_see(self, d): self.set_see(d)
    def do_opacity(self, d): self.set_see({"a": float(d.get("v") or 100)})
    def do_pin(self, d): self.pin(d.get("on") is True)
    def do_keys(self, d): self.take_keys(d.get("on") is True)
    def do_press(self, d): app.press(self, d)
    def do_locate(self, d): app.locate(self)
    def do_overlay(self, d): app.banner.note(d)
    def do_overlay_done(self, d): app.banner.done(d.get("id"))
    def do_overlay_test(self, d): app.banner.test()
    def do_identify(self, d): app.identify()
    def do_popout(self, d): app.pop_out(app.key_from(d), d.get("on"))
    def do_byedone(self, d): app.bye()
    def do_update_apply(self, d): app.apply_update()

    def do_drag(self, d):
        if self.floating and not self.locked:
            self.windowHandle().startSystemMove()

    def do_fill(self, d):
        if self.floating and not self.locked:
            self.showNormal() if self.isMaximized() else self.showMaximized()

    def do_quit(self, d):
        self.close() if self.solo else app.quit()

    def do_popsee(self, d):
        w = app.wins.get(d.get("id"))
        if w:
            w.set_see(d)
            app.tell_popped()

    def do_overlay_set(self, d):
        if isinstance(d.get("on"), bool):
            app.cfg["overlay"] = d["on"]
        if d.get("size") in ("s", "m", "l"):
            app.cfg["overlaySize"] = d["size"]
        app.save_cfg()
        self.tell_host()

    def do_screen_set(self, d):
        if not self.solo:
            app.set_screen(d.get("monitor"), d.get("mode"))

    def do_shape(self, d):
        if self.solo or not self.floating:
            return
        g, s = self.geometry(), self.screen().availableGeometry()
        if (d.get("v") == "v") != (g.height() > g.width()):
            k = min(1, s.height() * 0.95 / g.width(), s.width() / g.height())
            self.resize(int(g.height() * k), int(g.width() * k))

    def do_panelsize(self, d):
        if not PANEL.match(self.solo):
            return
        w, h = float(d["w"]), float(d["h"])
        if not (20 <= w <= 4000 and 20 <= h <= 3000):
            return
        if d.get("name"):
            self.name = str(d["name"])[:40].title()
            self.setWindowTitle(app.cfg.get("name", "Spooner Systems") + " - " + self.name)
            app.tell_popped()
        p, m = app.pops.setdefault(self.solo, {}), 2 * self.EDGE
        old = p.get("natw")
        if d.get("free") and p.get("w"):
            return
        k = max(0.5, min(2.0, (self.width() - m) / old if old else 1))
        p["natw"] = w
        self.resize(int(w * k) + m, int(h * k) + m)

    def do_openurl(self, d):
        u = urllib.parse.urlsplit(str(d.get("url")))
        full = u.geturl()
        ok = (u.scheme == "https" and u.hostname in ("id.twitch.tv", "discord.com", "party.citizenspooner.com", "uexcorp.space")) or full in (
            "https://discord.gg/SpoonerCrew", "https://www.twitch.tv/citizenspooner", "https://streamelements.com/citizenspooner/tip")
        if ok:                                     # the same few places the Windows app allows
            open_browser(full)

    def do_copy(self, d):
        t = str(d.get("text") or "")
        if 0 < len(t) <= 64 and t.isprintable():
            # only after a real click: asked in a script world of our own, where the page can't answer for you
            self.view.page().runJavaScript("navigator.userActivation.isActive", QWebEngineScript.ScriptWorldId.ApplicationWorld,
                                           lambda ok: app.qt.clipboard().setText(t) if ok else None)

    def do_browse(self, d):
        start = str(d.get("start") or "")
        p = QFileDialog.getExistingDirectory(None, "Pick your Star Citizen folder - the one that holds LIVE and PTU",
                                             start if os.path.isdir(start) else os.path.expanduser("~"))
        if p:
            self.send(type="browsed", path=p)

    def do_shortcut(self, d):
        self.send(type="shortcut", ok=make_shortcut(), name="Spooner Systems")

    def do_hideall(self, d): app.hide_all(d.get("on") is True)
    def do_away(self, d): app.away(d)
    def do_pops_get(self, d): self.send(type="pops-all", ask=d.get("ask", ""), wins={k: v for k, v in app.pops.items() if not k.startswith("org:")}, screens=app.screens()["screens"])
    def do_pops_open(self, d): [app.pop_out(k) for k in d.get("keys", []) if app.good_key(k)]

    def do_pops_set(self, d):
        for w in list(app.wins.values()):
            w.close()
        for k, v in list(d.get("wins", {}).items())[:200]:
            if app.good_key(k) and isinstance(v, dict):
                app.pops[k] = {n: v[n] for n in ("x", "y", "w", "h", "see", "pinned", "hover") if isinstance(v.get(n), (int, bool))}
        for k in d.get("open", []):
            app.pop_out(k if app.good_key(k) else None)
        save("popouts.json", app.pops)
        self.send(type="pops-done", ask=d.get("ask", ""))

    def do_pop_shut(self, d):
        for k, w in list(app.wins.items()):
            if d.get("key") in ("*", k):
                w.close()

    def do_pop_here(self, d):
        w = app.wins.get(d.get("key"))
        if w:
            g = w.frameGeometry()
            g.moveCenter(app.main.screen().availableGeometry().center())
            w.move(g.topLeft())
            app.pop_out(w.solo)

    def do_save_file(self, d):
        text, ok = d.get("text"), False
        if isinstance(text, str) and len(text) < 1000000 and text.startswith('{"app":"spooner-dash"'):
            nm = re.sub(r"[^\w -]", "", str(d.get("name") or "")).strip()[:24].strip() or "layout"
            base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
            base = base if os.path.isdir(base) else os.path.expanduser("~")
            n, p = 2, os.path.join(base, nm + ".spooner-layout.json")
            while os.path.exists(p):
                p, n = os.path.join(base, "%s %d.spooner-layout.json" % (nm, n)), n + 1
            try:
                with open(p, "w", encoding="utf-8") as f:
                    f.write(text)
                ok = True
            except OSError as e:
                log("saving a layout: %s" % e)
        self.send(type="saved-file", ask=d.get("ask", ""), ok=ok)

    def closeEvent(self, e):
        if app.quitting:
            return
        if not self.solo:
            e.ignore()
            app.quit()
            return
        self.remember()
        app.wins.pop(self.solo, None)
        app.pops.setdefault(self.solo, {})["open"] = False
        save("popouts.json", app.pops)
        app.tell_popped()
        self.deleteLater()


class Banner(QWidget):
    """Invites and beacons over the game, only while the game is in front. Clicks go through it."""

    def __init__(self):
        super().__init__(None, WEB.ToolTip | WEB.FramelessWindowHint | WEB.WindowStaysOnTopHint | WEB.WindowTransparentForInput
                         | WEB.WindowDoesNotAcceptFocus | WEB.X11BypassWindowManagerHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.d, self.until, self.testing = {}, 0, False
        self.tick = QTimer(self, interval=500)
        self.tick.timeout.connect(self.step)

    def note(self, d):
        self.d, self.testing = {k: str(v)[:120] for k, v in d.items()}, False
        self.until = time.time() + max(3, min(60, float(d.get("secs") or 20)))
        self.tick.start()
        self.step()

    def test(self):
        self.note({"id": "test", "title": "MEDICAL BEACON", "name": "Test pilot", "what": "needs medical assistance", "place": "Stanton - this is only a test", "secs": 8})
        self.testing = True
        self.step()

    def done(self, i):
        if i == self.d.get("id"):
            self.until = 0
            self.step()

    def step(self):
        if time.time() > self.until:
            self.tick.stop()
            self.hide()
            return
        if not app.cfg.get("overlay", True) or not (self.testing or app.win.game_in_front()):
            self.hide()
            return
        g = app.win.last_game and not self.testing and app.win.geometry(app.win.last_game)
        s = (app.qt.screenAt(QPoint(g[0] + g[2] // 2, g[1] + g[3] // 2)) if g else None) or app.qt.primaryScreen()
        k = {"s": 0.8, "m": 1.0, "l": 1.3}.get(app.cfg.get("overlaySize"), 1.0) * max(0.7, s.geometry().height() / 1080)
        r = QRect(0, 0, int(560 * k), int(92 * k))
        r.moveCenter(s.geometry().center())
        r.moveTop(s.geometry().top() + int(28 * k))
        self.k = k
        self.setGeometry(r)
        self.show()
        self.update()

    def paintEvent(self, e):
        p, k = QPainter(self), self.k
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QColor("#5fd8f5"))
        p.setBrush(QColor(4, 8, 13, 225))
        p.drawRoundedRect(self.rect().adjusted(1, 1, -2, -2), 8 * k, 8 * k)
        y = 8 * k
        what = " ".join(x for x in (self.d.get("name"), self.d.get("what")) if x) or self.d.get("text", "")
        for text, size, colour in ((self.d.get("title", ""), 14, "#5fd8f5"), (what, 18, "#ffffff"), (self.d.get("place", ""), 13, "#9fb8c6")):
            f = QFont("Sans Serif")
            f.setPixelSize(int(size * k))
            f.setBold(size != 13)
            p.setFont(f)
            p.setPen(QColor(colour))
            w = int(self.width() - 32 * k)
            p.drawText(QRect(int(16 * k), int(y), w, int(size * 1.5 * k)), Qt.AlignmentFlag.AlignVCenter, p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, w))
            y += size * 1.55 * k


class App(QObject):
    later = Signal(object)                         # run something on the window's own thread

    def __init__(self):
        super().__init__()
        self.qt = QApplication(sys.argv[:1])
        self.qt.setApplicationName("Spooner Systems")
        self.qt.setDesktopFileName("spooner-systems")
        self.qt.setQuitOnLastWindowClosed(False)
        self.later.connect(lambda f: f())
        os.makedirs(DATA, exist_ok=True)
        os.makedirs(STATE, mode=0o700, exist_ok=True)
        self.cfg, self.pops = load("window.json"), load("popouts.json")
        self.cfg.setdefault("mode", "window")
        self.wins, self.away_keys, self.game_wait, self.peek, self.hidden = {}, [], True, False, False
        self.unknown = set()
        self.quitting, self.svc, self.fails = False, None, 0
        self.port = 0
        self.mirror_next, self.mirror_wake = None, threading.Event()

    def save_cfg(self):
        save("window.json", self.cfg)

    # ---- the backend
    def pick_port(self):
        first = int(self.cfg.get("port") or 7820)
        for port in (first, 7850, 7860, 7870, 7880, 17820):
            with socket.socket() as s:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    s.bind(("127.0.0.1", port))
                    if port != first:
                        log("port %d is taken: using %d" % (first, port))
                    return port
                except OSError:
                    pass
            try:
                who = json.loads(ask(port, "api/who"))
                if who.get("app") == "spooner" and os.path.realpath(who.get("root", "")) == os.path.realpath(ROOT):
                    QMessageBox.information(None, "Spooner Systems", "Spooner Systems is already running.")
                    sys.exit(0)
            except (OSError, ValueError):
                pass
        sys.exit("no free port for the dashboard")

    def start_service(self):
        if self.quitting:
            return
        env = dict(os.environ, SPOONER_PORT=str(self.port), SPOONER_PAGE_PORT=str(self.port), SPOONER_BIND="127.0.0.1",
                   SPOONER_LINUX_HOST="1", PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        self.svc = subprocess.Popen([sys.executable, os.path.join(HERE, "service.py"), ROOT], cwd=ROOT, env=env, stdin=subprocess.PIPE,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        threading.Thread(target=self.mind_service, args=(self.svc,), daemon=True).start()

    def mind_service(self, p):
        began, last = time.time(), ""
        for ln in p.stderr:
            last = ln.strip() or last
        code = p.wait()
        if self.quitting or p is not self.svc:
            return
        log("the service ended (code %s): %s" % (code, last))
        self.fails = 0 if time.time() - began > 60 else self.fails + 1
        if self.fails >= 4:
            self.later.emit(lambda: (QMessageBox.critical(None, "Spooner Systems", "The app's service keeps stopping:\n\n" + last), self.gone()))
            return
        time.sleep(2 if self.fails < 3 else 6)
        self.later.emit(self.start_service)

    def wait_service(self):
        try:
            ask(self.port, "api/config", timeout=1)
            self.main.go()
            for k in [k for k, v in self.pops.items() if v.get("open") and self.good_key(k)]:
                self.pop_out(k, hand=False)
            if not SOFT:
                QTimer.singleShot(9000, self.check_picture)
        except OSError:
            QTimer.singleShot(250, self.wait_service)

    def check_picture(self):
        """Some graphics drivers can't hand Chromium's picture to Qt, and the window stays blank: draw in software then."""
        if not self.main.ready or not self.main.isVisible() or self.quitting:
            return
        im = self.main.view.grab().toImage().scaled(64, 36)
        if len({im.pixel(x, y) for x in range(im.width()) for y in range(im.height())}) > 2:
            return
        log("the window stayed blank: starting again with the safer way of drawing (delete %s to try the GPU again)" % SOFT_FILE)
        with open(SOFT_FILE, "w") as f:
            f.write("The GPU picture was blank. Delete this file to try again.\n")
        self.restart()

    def restart(self):
        self.quitting = True
        os.environ.pop("QTWEBENGINE_CHROMIUM_FLAGS", None)          # worked out again for the settings as they are now
        self.svc.terminate()
        self.svc.wait(10)
        os.closerange(3, 4096)                     # or the new copy would hold on to the old one's sockets
        os.execv(sys.executable, [sys.executable, os.path.join(HERE, "host.py"), ROOT])

    def mirror(self, body):
        self.mirror_next = body
        self.mirror_wake.set()

    def mirror_loop(self):
        while True:
            self.mirror_wake.wait()
            self.mirror_wake.clear()
            body, self.mirror_next = self.mirror_next, None
            if body:
                try:
                    ask(self.port, "api/mirror", body.encode())
                except OSError:
                    pass

    # ---- screens
    def auto_screen(self):
        ss = self.qt.screens()
        for s in ss:
            g = s.geometry()
            if (g.width(), g.height()) == (2560, 720):
                return s
        wide = [s for s in ss if s is not self.qt.primaryScreen() and abs(s.geometry().width() / s.geometry().height() - 32 / 9) < 0.1]
        return wide[0] if wide else self.qt.primaryScreen()

    def target(self):
        return next((s for s in self.qt.screens() if s.name() == self.cfg.get("monitor")), None) or self.auto_screen()

    def screens(self):
        return {"screens": [{"id": s.name(), "n": i + 1, "x": s.geometry().x(), "y": s.geometry().y(), "w": s.geometry().width(),
                             "h": s.geometry().height(), "main": s is self.qt.primaryScreen()} for i, s in enumerate(self.qt.screens())]}

    def set_screen(self, monitor, mode):
        if monitor == "" or any(s.name() == monitor for s in self.qt.screens()):
            self.cfg["monitor"] = monitor
        was = self.cfg.get("mode")
        if mode in ("edge", "window"):
            self.cfg["mode"] = mode
        if self.cfg["mode"] == "window":
            g = self.main.geometry() if was == "window" else QRect(0, 0, 1600, 600)
            g.moveCenter(self.target().availableGeometry().center())
            self.cfg.update(winX=g.x(), winY=g.y(), winW=g.width(), winH=g.height())
        self.save_cfg()
        self.main.showNormal()
        self.main.place()
        self.main.go() if was != self.cfg["mode"] else self.main.tell_host()

    def identify(self):
        for i, s in enumerate(self.qt.screens()):
            w = QWidget(None, WEB.ToolTip | WEB.FramelessWindowHint | WEB.WindowDoesNotAcceptFocus | WEB.WindowTransparentForInput)
            w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

            def paint(e, w=w, n=str(i + 1)):
                p = QPainter(w)
                p.fillRect(w.rect(), QColor("#04080d"))
                p.setPen(QColor("#5fd8f5"))
                f = QFont("Sans Serif")
                f.setPixelSize(150)
                p.setFont(f)
                p.drawText(w.rect(), Qt.AlignmentFlag.AlignCenter, n)
            w.paintEvent = paint
            r = QRect(0, 0, 240, 240)
            r.moveCenter(s.geometry().center())
            w.setGeometry(r)
            w.show()
            QTimer.singleShot(3000, w.deleteLater)

    # ---- windows of their own
    def good_key(self, k):
        return isinstance(k, str) and (k in TABS or bool(PANEL.match(k)) or bool(ORG.match(k)))

    def key_from(self, d):
        t = d.get("tab")
        if t == "panel":
            k = "mfd:%s" % d["mfd"] if d.get("mfd") else "panel:%s" % d.get("panel")
            if d.get("group"):
                log("combined pop-out windows aren't in the Linux port")
        else:
            k = "org:%s" % d["org"] if t == "org" and d.get("org") else t
        return k if self.good_key(k) else None

    def pop_out(self, k, on=None, hand=True):
        if not k:
            return
        w = self.wins.get(k)
        if not w:
            w = self.wins[k] = Dash(k)
            w.setWindowFlag(WEB.WindowStaysOnTopHint, w.pinned())
            w.place()
            w.see, w.hover = self.pops.get(k, {}).get("see", 100), self.pops.get(k, {}).get("hover", True)
            self.pops.setdefault(k, {})["open"] = True
            save("popouts.json", self.pops)
            w.go()
        s = next((s for s in self.qt.screens() if s.name() == on), None)
        if s:
            g = w.frameGeometry()
            g.moveCenter(s.availableGeometry().center())
            w.move(g.topLeft())
        w.by_hand = hand
        w.show()
        if hand:
            w.raise_()
        self.apply_away()
        self.tell_popped()

    def tell_popped(self):
        if not self.main.ready:
            return
        self.main.send(type="popped", tabs=list(self.wins), groups=[], lost=[], hidden=self.hidden or (self.game_wait and not self.peek),
                       at={}, wins=[{"id": k, "name": w.name, "a": w.see, "hover": w.hover, "ghost": w.ghost, "scr": w.screen().name(),
                                     "vis": w.isVisible(), "keys": None} for k, w in self.wins.items()])

    def hide_all(self, on):
        if self.game_wait:
            self.hidden, self.peek = False, not on
            for w in self.wins.values():
                w.by_hand = w.by_hand and not on
        else:
            self.hidden = on
        self.apply_away()
        self.tell_popped()

    def away(self, d):
        self.away_keys = [k for k in d.get("keys", []) if isinstance(k, str)]
        if isinstance(d.get("wait"), bool) and d["wait"] != self.game_wait:
            self.game_wait, self.peek = d["wait"], False
            for w in self.wins.values():
                w.by_hand = False
        self.apply_away()
        self.tell_popped()

    def apply_away(self):
        for k, w in self.wins.items():
            panel = bool(PANEL.match(k))
            hide = self.hidden or (panel and ((self.game_wait and not self.peek and not w.by_hand) or (not self.game_wait and k in self.away_keys)))
            if hide and w.isVisible():
                w.away = True
                w.hide()
            elif not hide and w.away:
                w.away = False
                w.show()

    # ---- the game
    def front_or_give_back(self):
        """The build in front; hands the keyboard back first when it's one of our own windows that has it."""
        g, self.back_to = self.win.game_in_front(), None
        a = self.win.active()
        if not g and a in self.ours:
            for _ in range(25):                    # let the click end first: the game takes the mouse as soon as it can
                if not self.win.button_down():
                    break
                time.sleep(0.02)
            self.back_to = a
            g = self.win.game_in_front() if self.win.give_back() else None
        return g

    def return_to_dash(self):
        """You had switched to the dash: come back to it after the key, so you can go on clicking."""
        if self.back_to:
            time.sleep(0.05)
            self.win.activate(self.back_to)
            time.sleep(0.05)
            self.win.take_focus(self.back_to)
            self.back_to = None

    def press(self, w, d):
        action, hold = str(d.get("action") or ""), d.get("hold") or 60
        self.ours = {int(x.winId()) for x in [self.main, *self.wins.values()]}

        def run():
            keys_said, build, why = None, None, None
            try:
                with open(os.path.join(ROOT, "server", "pressable.json"), encoding="utf-8") as f:
                    if action not in json.load(f)["actions"]:
                        why = "not an action the dash may press"
                build = None if why else self.front_or_give_back()
                if not why and not build:
                    why = "Star Citizen is not the window in front (" + self.win.why + ")"
                if not why:                        # the keys come from your keybinds, never from the page
                    b = (json.loads(ask(self.port, "api/binds")).get(build) or {}).get(action) or {}
                    keys_said = None if b.get("clash") else b.get("keys")
                    codes = keys.parse(keys_said) if keys_said else None
                    why = None if codes else "no keyboard key for it in " + build
                if not why:
                    why = self.kb.press(codes, hold, self.win.game_in_front)
            except Exception as e:
                why = "couldn't: %s" % e
            self.return_to_dash()
            log(("did not press " if why else "pressed ") + action[:60] + (" (%s)" % keys_said if keys_said else "") + (" - " + why if why else " in " + build))
            self.later.emit(lambda: w.send(type="pressed", action=action, ok=not why, why=why or ""))
        threading.Thread(target=run, daemon=True).start()

    def locate(self, w):
        self.ours = {int(x.winId()) for x in [self.main, *self.wins.values()]}

        def run():
            why = None if self.front_or_give_back() else "Star Citizen is not the window in front - click into the game once"
            if not why:
                done = threading.Event()
                self.later.emit(lambda: (self.qt.clipboard().setText("/showlocation"), done.set()))
                done.wait(2)
                why = self.kb.locate(self.win.game_in_front)
            self.return_to_dash()
            log("send location: " + ("not sent - " + why if why else "sent /showlocation"))
            self.later.emit(lambda: w.send(type="pressed", action="locate", ok=not why, why=why or ""))
        threading.Thread(target=run, daemon=True).start()

    def clip(self):
        """/showlocation puts your position on the clipboard: only that exact wording is passed on."""
        md = self.qt.clipboard().mimeData()
        t = md.text() if md and md.hasText() else ""
        if t.startswith("Coordinates:") and len(t) <= 200 and self.svc and self.svc.poll() is None:
            try:
                self.svc.stdin.write(" ".join(t.split()) + "\n")
                self.svc.stdin.flush()
            except OSError:
                pass

    def save_download(self, d):
        """A file the page made itself (a theme, a layout): into Downloads. Nothing is ever fetched from elsewhere."""
        if d.url().scheme() not in ("blob", "data"):
            d.cancel()
            return
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation) or os.path.expanduser("~")
        os.makedirs(folder, exist_ok=True)
        stem, dot, ext = os.path.basename(d.downloadFileName() or "file.json").partition(".")
        name, n = stem + dot + ext, 2
        while os.path.exists(os.path.join(folder, name)):
            name, n = "%s %d%s%s" % (stem, n, dot, ext), n + 1
        d.setDownloadDirectory(folder)
        d.setDownloadFileName(name)
        d.accept()
        log("saved in Downloads: " + name)

    def no_browser(self, url):
        """Last resort: the address itself, to paste into a browser."""
        self.qt.clipboard().setText(url)
        QMessageBox.information(None, "Spooner Systems", "Your browser couldn't be opened.\n\nThe address has been copied: paste it into your browser.")

    # ---- tray
    def make_tray(self):
        px = QPixmap(64, 64)
        px.fill(QColor("#04080d"))
        p = QPainter(px)
        p.setPen(QColor("#5fd8f5"))
        f = QFont("Sans Serif")
        f.setPixelSize(44)
        f.setBold(True)
        p.setFont(f)
        p.drawText(px.rect(), Qt.AlignmentFlag.AlignCenter, "S")
        p.end()
        self.qt.setWindowIcon(QIcon(px))
        self.tray, self.menu = QSystemTrayIcon(QIcon(px)), QMenu()
        self.tray.setToolTip("Spooner Systems")
        self.menu.aboutToShow.connect(self.fill_menu)
        self.fill_menu()
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(lambda r: self.main.raise_() if r != QSystemTrayIcon.ActivationReason.Context else None)
        self.tray.show()

    def fill_menu(self):
        m = self.menu
        m.clear()

        def add(text, f, on=None, to=m):
            a = QAction(text, to)
            if on is not None:
                a.setCheckable(True)
                a.setChecked(on)
            a.triggered.connect(lambda *_: f())
            to.addAction(a)
        add("Keep on top", lambda: self.main.pin(not self.main.pinned()), self.main.pinned())
        scr = m.addMenu("Screen")
        add("Automatic", lambda: self.set_screen("", None), not self.cfg.get("monitor"), scr)
        for s in self.qt.screens():
            add(s.name(), lambda s=s: self.set_screen(s.name(), None), self.cfg.get("monitor") == s.name(), scr)
        add("Fill the screen", lambda: self.set_screen(None, "edge" if self.main.floating else "window"), not self.main.floating)
        add("Game overlay", lambda: self.main.do_overlay_set({"on": not self.cfg.get("overlay", True)}), bool(self.cfg.get("overlay", True)))
        if any(w.ghost for w in [self.main, *self.wins.values()]):
            add("Turn click-through off", lambda: [w.set_see({"ghost": False}) for w in [self.main, *self.wins.values()]])
        mfd = m.addMenu("MFD smoothness")
        for k in perf.LEVELS:
            add(k.capitalize(), lambda k=k: self.set_speed(mfd=k), self.speed["mfd"] == k, mfd)
        add("Performance...", lambda: subprocess.Popen([sys.executable, os.path.join(HERE, "perf.py")], start_new_session=True))
        add("Reload", self.main.go)
        m.addSeparator()
        add("Quit", self.quit)

    # ---- performance settings (perf.py)
    def smooth(self):
        """Give the page smooth.js with the chosen level: now where it is open, and to every page opened later."""
        lv = json.dumps(perf.LEVELS[self.speed["mfd"]])
        try:
            with open(os.path.join(HERE, "smooth.js"), encoding="utf-8") as fh:
                code = fh.read().replace("%LEVEL%", lv)
        except OSError as e:
            return log("smoother MFD screens: %s" % e)
        for s in self.profile.scripts().find("smooth"):
            self.profile.scripts().remove(s)
        m = QWebEngineScript()
        m.setName("smooth")
        m.setSourceCode(code)
        m.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        m.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        self.profile.scripts().insert(m)
        for w in [self.main, *self.wins.values()] if self.main else []:
            w.view.page().runJavaScript("window.__spoonerSmooth && window.__spoonerSmooth.set(%s)" % lv)

    def set_speed(self, **d):
        perf.write(perf.FILE, dict(perf.read(perf.FILE), **d))
        self.mind_speed()

    def mind_speed(self):
        try:
            at = os.stat(perf.FILE).st_mtime_ns
        except OSError:
            return
        if at == self.speed_at or self.quitting:
            return
        self.speed_at, was, self.speed = at, self.speed, perf.settings()
        if self.speed["mfd"] != was["mfd"]:
            self.smooth()
            log("MFD smoothness: " + self.speed["mfd"])
        if self.speed.get("restart") != was.get("restart"):
            if self.speed["draw"] == "gpu" and os.path.exists(SOFT_FILE):       # asked for: give the graphics card another try
                os.remove(SOFT_FILE)
            log("starting again for the new performance settings")
            self.restart()

    # ---- the end
    def quit(self):
        if self.quitting:
            return
        self.quitting = True
        ws = [w for w in [self.main, *self.wins.values()] if w.ready]
        self.byes = len(ws)
        for w in ws:                               # it leaves its party first
            w.view.page().runJavaScript("window.spoonerBye ? window.spoonerBye() : chrome.webview.postMessage('{\"type\":\"byedone\"}')")
        QTimer.singleShot(1500 if ws else 0, self.gone)

    def bye(self):
        self.byes -= 1
        if self.byes <= 0:
            self.gone()

    def gone(self):
        self.quitting = True
        if self.svc and self.svc.poll() is None:
            self.svc.terminate()
        log("quit")
        self.qt.quit()

    def apply_update(self):
        """The backend has downloaded the new version and checked its signature: copy it in, keep data, start again."""
        new = os.path.join(DATA, "update", "new")
        tops = [os.path.join(new, n) for n in os.listdir(new)] if os.path.isdir(new) else []
        src = tops[0] if len(tops) == 1 and os.path.isdir(tops[0]) else new
        if not os.path.isfile(os.path.join(src, "VERSION")):
            log("update: nothing to install")
            return
        self.quitting = True
        self.svc.terminate()
        self.svc.wait(10)
        for n in os.listdir(src):
            if n not in ("data", ".git"):
                a, b = os.path.join(src, n), os.path.join(ROOT, n)
                shutil.copytree(a, b, dirs_exist_ok=True) if os.path.isdir(a) else shutil.copy2(a, b)
        shutil.rmtree(os.path.dirname(new), ignore_errors=True)
        log("update installed: starting again")
        self.restart()

    def run(self):
        if not os.path.isfile(os.path.join(ROOT, "app", "index.html")) or not glob.glob(os.path.join(ROOT, "server", "dash_server.py*")):
            QMessageBox.critical(None, "Spooner Systems", "This isn't the Spooner Systems folder:\n" + ROOT)
            return 1
        self.port, self.pressed_at, self.back_to = self.pick_port(), 0.0, None
        if self.cfg.get("smooth", True) is False and not os.path.exists(perf.FILE):       # how 0.2.11.4 and before did it
            perf.write(perf.FILE, {"mfd": "off"})
        self.speed, self.main = perf.settings(), None
        try:
            self.speed_at = os.stat(perf.FILE).st_mtime_ns
        except OSError:
            self.speed_at = 0
        if self.speed["game_first"] and os.nice(0) < 10:            # everything started from here gets this too
            os.nice(10 - os.nice(0))
        perf.write(perf.RUNNING, {"pid": os.getpid(), "draw": DRAW, "asked": self.speed["draw"], "game_first": os.nice(0) >= 10})
        self.win, self.kb, self.ours = keys.Windows(), keys.Keyboard(log), set()
        self.profile = QWebEngineProfile("spooner", self)
        self.profile.setPersistentStoragePath(os.path.join(STATE, "web"))
        self.profile.setCachePath(os.path.join(STATE, "cache"))
        st, A = self.profile.settings(), QWebEngineSettings.WebAttribute
        st.setAttribute(A.PlaybackRequiresUserGesture, False)
        st.setAttribute(A.PluginsEnabled, False)
        st.setAttribute(A.JavascriptCanAccessClipboard, True)       # COPY CODE for a theme; Chromium still wants a real click
        self.profile.downloadRequested.connect(self.save_download)
        # SOUND OUTPUT lists your sound devices by name. Chromium has one switch for that and the microphone, as in the Windows
        # app; nothing in the page opens a microphone.
        try:
            self.profile.queryPermission(QUrl("http://127.0.0.1:%d/" % self.port), QWebEnginePermission.PermissionType.MediaAudioCapture).grant()
        except Exception as e:
            log("sound device names: %s" % e)
        f = QFile(":/qtwebchannel/qwebchannel.js")
        f.open(QIODevice.OpenModeFlag.ReadOnly)
        s = QWebEngineScript()
        s.setName("host")
        s.setSourceCode(bytes(f.readAll()).decode() + "\n" + SHIM)
        s.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        s.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        self.profile.scripts().insert(s)
        self.smooth()
        self.banner, self.main = Banner(), Dash()
        self.main.setWindowFlag(WEB.WindowStaysOnTopHint, self.main.pinned())
        self.make_tray()
        self.main.place()
        self.main.show()
        self.qt.clipboard().dataChanged.connect(self.clip)
        threading.Thread(target=self.mirror_loop, daemon=True).start()
        self.start_service()
        self.wait_service()
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: self.quit())
        beat = QTimer(self, interval=500)           # lets Python see the signals above
        beat.timeout.connect(self.mind_speed)
        beat.start()
        log("linux port started: %s (drawn by: %s, MFD smoothness: %s)" % (ROOT, DRAW, self.speed["mfd"]))
        return self.qt.exec()


def clean_env():
    """The environment this was started from: a browser must not get our libraries, certificates or X11 setting."""
    env = {k: v for k, v in os.environ.items() if k not in OURS}
    env.update({k: v for k, v in STARTED_WITH.items() if k in OURS})
    return env


def open_browser(url):
    host = urllib.parse.urlsplit(url).hostname     # only the site in the log: a sign-in address is private

    def run():
        why = "no xdg-open or gio"
        for cmd in (["xdg-open"], ["gio", "open"]):
            if not shutil.which(cmd[0]):
                continue
            try:
                p = subprocess.Popen(cmd + [url], env=clean_env(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, start_new_session=True)
                try:
                    code = p.wait(8)
                except subprocess.TimeoutExpired:
                    code = 0                       # still open: some browsers stay in front of the command
                if code == 0:
                    log("page opened in the browser: " + host)
                    return
                why = "%s gave code %d" % (cmd[0], code)
            except OSError as e:
                why = str(e)
        log("could not open the browser for %s: %s" % (host, why))
        app.later.emit(lambda: app.no_browser(url))
    threading.Thread(target=run, daemon=True).start()


def make_shortcut():
    try:
        shortcut.make(HERE)
        return True
    except OSError as e:
        log("shortcut: %s" % e)
        return False


if __name__ == "__main__":
    app = App()
    sys.exit(app.run())
