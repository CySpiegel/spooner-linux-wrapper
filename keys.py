"""Pressing your keybinds in the game, with the Windows app's own safety rules:
only while Star Citizen is the window in front, one press per tap, at most one every 120 ms."""
import fcntl
import json
import os
import shutil
import struct
import subprocess
import threading
import time

import game

# Star Citizen's key names -> Linux key codes (the physical key, whatever your layout)
CODE = {}
for row, first in (("qwertyuiop", 16), ("asdfghjkl", 30), ("zxcvbnm", 44), ("1234567890", 2)):
    CODE.update({c: first + i for i, c in enumerate(row)})
CODE.update({"f%d" % i: 58 + i for i in range(1, 11)})
CODE.update(f11=87, f12=88, escape=1, minus=12, equals=13, backspace=14, tab=15, lbracket=26, rbracket=27, enter=28,
            semicolon=39, apostrophe=40, grave=41, backslash=43, comma=51, period=52, slash=53, space=57, capslock=58,
            lctrl=29, lshift=42, rshift=54, lalt=56, rctrl=97, ralt=100,
            np_0=82, np_1=79, np_2=80, np_3=81, np_4=75, np_5=76, np_6=77, np_7=71, np_8=72, np_9=73, np_period=83,
            np_add=78, np_subtract=74, np_multiply=55, np_divide=98, np_enter=96,
            home=102, up=103, pgup=104, left=105, right=106, end=107, down=108, pgdn=109, insert=110, delete=111)


def parse(keys):
    """'lalt+f5' -> key codes, or None if any is unknown."""
    try:
        out = [CODE[p.strip()] for p in keys.lower().split("+")]
    except (KeyError, AttributeError):
        return None
    return out if 1 <= len(out) <= 3 else None


# ------------------------------------------------------------ which window is in front
class Windows:
    """The window in front, through X11 (XWayland too), or by asking a few Wayland desktops."""

    def __init__(self):
        self.lock = threading.RLock()
        self.d = None
        self.last_game = None
        self.why = ""
        try:
            from Xlib import display
            self.d = display.Display()
            self.root = self.d.screen().root
            self.d.set_error_handler(lambda *a: None)
        except Exception as e:
            self.why = "no X display (%s)" % e

    def _prop(self, w, name):
        from Xlib import X
        r = w.get_full_property(self.d.get_atom(name), X.AnyPropertyType)
        return r.value if r else None

    def active(self):
        with self.lock:
            try:
                v = self._prop(self.root, "_NET_ACTIVE_WINDOW")
                return int(v[0]) if v is not None and len(v) and v[0] else None
            except Exception:
                return None

    def describe(self, wid):
        with self.lock:
            try:
                w = self.d.create_resource_object("window", wid)
                cls = " ".join(w.get_wm_class() or ())
                t = self._prop(w, "_NET_WM_NAME") or w.get_wm_name() or ""
                return cls, (t.decode("utf-8", "replace") if isinstance(t, bytes) else str(t)).strip()
            except Exception:
                return "", ""

    def geometry(self, wid):
        with self.lock:
            try:
                w = self.d.create_resource_object("window", wid)
                g, p = w.get_geometry(), w.translate_coords(self.root, 0, 0)
                return -p.x, -p.y, g.width, g.height
            except Exception:
                return None

    def take_focus(self, wid, when=0):
        """Give one of our own windows the keyboard. The game then lets go of the mouse."""
        from Xlib import X
        with self.lock:
            try:
                self.d.create_resource_object("window", wid).set_input_focus(X.RevertToParent, when)
                self.d.flush()
            except Exception:
                pass

    def button_down(self):
        with self.lock:
            try:
                return bool(self.root.query_pointer().mask & 0x700)
            except Exception:
                return False

    def atom(self, name):
        with self.lock:
            return self.d.get_atom(name) if self.d else 0

    def activate(self, wid):
        from Xlib import X
        from Xlib.protocol import event
        with self.lock:
            try:
                w = self.d.create_resource_object("window", wid)
                e = event.ClientMessage(window=w, client_type=self.d.get_atom("_NET_ACTIVE_WINDOW"),
                                        data=(32, [2, X.CurrentTime, 0, 0, 0]))
                self.root.send_event(e, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
                self.d.flush()
            except Exception:
                pass

    def wayland(self):
        """(class, title) of the window in front where the desktop will say, else None."""
        def ask(*cmd):
            if not shutil.which(cmd[0]):
                return None
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=1)
                return r.stdout if r.returncode == 0 else None
            except (OSError, subprocess.SubprocessError):
                return None
        try:
            if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
                j = json.loads(ask("hyprctl", "activewindow", "-j") or "{}")
                return j.get("class", ""), j.get("title", "")
            if os.environ.get("NIRI_SOCKET"):
                j = json.loads(ask("niri", "msg", "-j", "focused-window") or "null") or {}
                return j.get("app_id") or "", j.get("title") or ""
            if os.environ.get("SWAYSOCK"):
                todo = [json.loads(ask("swaymsg", "-t", "get_tree") or "{}")]
                while todo:
                    n = todo.pop()
                    if n.get("focused"):
                        return (n.get("app_id") or n.get("window_properties", {}).get("class") or ""), n.get("name") or ""
                    todo += n.get("nodes", []) + n.get("floating_nodes", [])
            if "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", ""):
                wid = (ask("kdotool", "getactivewindow") or "").strip()
                if wid:
                    return (ask("kdotool", "getwindowclassname", wid) or "").strip(), (ask("kdotool", "getwindowname", wid) or "").strip()
        except (ValueError, AttributeError):
            pass
        return None

    def game_in_front(self):
        """The build in front ('LIVE', 'PTU'), or None; then self.why says why not."""
        wid = self.active()
        said = self.describe(wid) if wid else self.wayland()
        if not said:
            self.why = "can't tell which window is in front"
            return None
        cls, title = said
        if game.EXE not in cls.lower() and title.strip() != "Star Citizen":
            self.why = "the window in front is '%s'" % (title or cls)[:60]
            return None
        r = game.running()                      # a title alone could be anything: the game must be running too
        if not r:
            self.why = "Star Citizen isn't running"
            return None
        if wid:
            self.last_game = wid
        return os.path.basename(os.path.dirname(os.path.dirname(r[1]))).upper() if r[1] else "LIVE"

    def give_back(self):
        """Put the game back in front (from the dash's own window)."""
        if self.last_game:
            self.activate(self.last_game)
            for _ in range(10):
                time.sleep(0.04)
                if self.active() == self.last_game:
                    return True
        return False


# ------------------------------------------------------------ the keyboard
class Uinput:
    """A small virtual keyboard (/dev/uinput). Works on X11 and every Wayland desktop."""
    name = "uinput"

    def __init__(self):
        self.fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        fcntl.ioctl(self.fd, 0x40045564, 1)                                       # UI_SET_EVBIT, EV_KEY
        for c in set(CODE.values()):
            fcntl.ioctl(self.fd, 0x40045565, c)                                   # UI_SET_KEYBIT
        fcntl.ioctl(self.fd, 0x405C5503, struct.pack("HHHH80sI", 3, 0x1209, 0x5C5C, 1, b"Spooner Systems keys", 0))
        fcntl.ioctl(self.fd, 0x5501)                                              # UI_DEV_CREATE

    def key(self, code, down):
        for t, c, v in ((1, code, int(down)), (0, 0, 0)):
            os.write(self.fd, struct.pack("llHHi", 0, 0, t, c, v))


class XTest:
    name = "XTEST"

    def __init__(self):
        from Xlib import display
        self.d = display.Display()
        if not self.d.has_extension("XTEST"):
            raise OSError("no XTEST")

    def key(self, code, down):
        from Xlib import X
        from Xlib.ext import xtest
        xtest.fake_input(self.d, X.KeyPress if down else X.KeyRelease, code + 8)
        self.d.sync()


class Keyboard:
    def __init__(self, log):
        self.gate, self.last, self.last_locate, self.dev = threading.Lock(), -10.0, -10.0, None
        for kind in (Uinput, XTest):
            try:
                self.dev = kind()
                break
            except Exception as e:
                log("keys: no %s (%s)" % (kind.name, e))
        log("keys: pressed through " + self.dev.name if self.dev else "keys: nothing to press them with")

    def press(self, codes, hold=60, check=lambda: True):
        """None when pressed, else why not."""
        with self.gate:
            if not self.dev:
                return "no way to press keys: run install.sh with --keys"
            now = time.monotonic()
            if now - self.last < 0.12:
                return "too quick - one press at a time"
            if not check():                       # right before the key goes in
                return "Star Citizen is no longer the window in front"
            self.last, down = now, []
            try:
                for i, c in enumerate(codes):
                    self.dev.key(c, True)
                    down.append(c)
                    if i < len(codes) - 1:
                        time.sleep(0.025)
                time.sleep(max(30, min(int(hold), 600)) / 1000)
            except OSError as e:
                return "the key didn't go in (%s)" % e
            finally:
                for c in reversed(down):          # whatever went down always comes up
                    try:
                        self.dev.key(c, False)
                    except OSError:
                        pass
                    time.sleep(0.015)
        return None

    def locate(self, in_front):
        """ENTER, paste /showlocation (already on the clipboard), ENTER."""
        now = time.monotonic()
        if now - self.last_locate < 3:
            return "too quick - once every 3 seconds"
        self.last_locate = now
        for keys, wait in (("enter", 0.6), ("lctrl+v", 0.3), ("enter", 0)):
            why = self.press(parse(keys), 60, in_front)
            if why:
                return why
            time.sleep(max(wait, 0.13) if wait else 0)
        return None
