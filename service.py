"""Runs Spooner Systems' own backend (server/dash_server.pyc) on Linux.

The file itself is not changed. It is loaded into this process, and the few functions
that call Windows are replaced with Linux ones before it starts.
Usage: service.py <app folder>
"""
import builtins
import glob
import importlib.util
import io
import marshal
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import types

import game

ROOT = os.path.abspath(sys.argv[1])
os.umask(0o077)                                    # what the app saves (sign-in, passphrase) is for you only

roots = game.find_roots()
HOME = os.path.expanduser("~")


def appdata(kind):
    """AppData inside the Wine prefix the game is in: where the game leaves its crash files."""
    for r in roots:
        i = r.lower().find("/drive_c/")
        if i > 0:
            for d in sorted(glob.glob(r[:i] + "/drive_c/users/*/AppData/" + kind)):
                if "/Public/" not in d:
                    return d
    return os.path.join(ROOT, "data")


os.environ.setdefault("LOCALAPPDATA", appdata("Local"))
os.environ.setdefault("APPDATA", appdata("Roaming"))
os.environ.setdefault("USERPROFILE", HOME)          # SAVE CRASH REPORT puts its zip on the Desktop there
os.environ.setdefault("USERNAME", os.path.basename(HOME))
if roots and not os.environ.get("SC_GAME_ROOT"):
    os.environ["SC_GAME_ROOT"] = roots[0]


# ------------------------------------------------------------ file names: the app expects Windows, where case doesn't count
def in_game(p):
    return isinstance(p, str) and ("/drive_" in p or any(p.startswith(r + "/") for r in roots))


def fold(fn, n=1):
    def wrapped(*a, **k):
        a = tuple(game.fixcase(x) if i < n and in_game(x) else x for i, x in enumerate(a))
        return fn(*a, **k)
    return wrapped


for name, n in (("stat", 1), ("listdir", 1), ("scandir", 1), ("remove", 1), ("unlink", 1), ("mkdir", 1),
                ("replace", 2), ("rename", 2), ("utime", 1), ("access", 1)):
    setattr(os, name, fold(getattr(os, name), n))
for name in ("isfile", "isdir", "exists", "getsize", "getmtime"):
    setattr(os.path, name, fold(getattr(os.path, name)))
builtins.open = io.open = fold(io.open)


# ------------------------------------------------------------ "show it in Explorer" -> your file manager
class Popen(subprocess.Popen):
    def __init__(self, args, *a, **k):
        if isinstance(args, (list, tuple)) and args and args[0] == "explorer":
            p = args[-1]
            args = ["xdg-open", os.path.dirname(p) if len(args) > 2 else p]
            env = {n: x for n, x in os.environ.items() if n not in ("LD_LIBRARY_PATH", "SSL_CERT_FILE", "QT_QPA_PLATFORM")}
            env.update({n[12:]: x for n, x in os.environ.items() if n.startswith("SPOONER_WAS_")})
            k.update(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
        k.pop("creationflags", None)
        super().__init__(args, *a, **k)


subprocess.Popen = Popen


# ------------------------------------------------------------ load the backend
def load():
    path = os.path.join(ROOT, "server", "dash_server.py")
    m = types.ModuleType("dash_server")
    if os.path.isfile(path):
        with open(path, "rb") as f:
            code = compile(f.read(), path, "exec")
    else:
        path += "c"
        with open(path, "rb") as f:
            raw = f.read()
        if raw[:4] != importlib.util.MAGIC_NUMBER:
            sys.exit("This version of Spooner Systems was built for another Python than %d.%d: run install.sh again"
                     % sys.version_info[:2])
        code = marshal.loads(raw[16:])
    m.__file__ = path
    sys.modules["dash_server"] = m
    sys.argv = [path]
    exec(code, m.__dict__)
    return m


S = load()
missing = []


def swap(fn):
    """Put a Linux version in place of the function with the same name."""
    if hasattr(S, fn.__name__):
        setattr(S, fn.__name__, fn)
    else:
        missing.append(fn.__name__)
    return fn


@swap
def game_running():
    if os.environ.get("SC_ASSUME_GAME") == "1":
        return True
    now = time.time()
    if now - S._game["t"] >= 1.0:
        S._game["t"] = now
        r = game.running()
        S._game["up"] = bool(r)
        if r:
            S._game["pid"], S._game["exe"] = r
    return S._game["up"]


@swap
def running_game_exe():
    return S._game.get("exe") if game_running() else None


@swap
def find_roots():
    found = game.find_roots()
    roots.extend(r for r in found if r not in roots)
    return [c for c in map(S.check_root, found) if c["ok"] or c["builds"]]


@swap
def on_network_drive(p):
    return False


@swap
def _dpapi(data, protect):
    return data      # Windows locks this to your login; here the file is readable by you only (umask above)


# ------------------------------------------------------------ memory, CPU and GPU
def meminfo():
    out = {}
    with open("/proc/meminfo") as f:
        for ln in f:
            k, v = ln.split(":")
            out[k] = int(v.split()[0]) // 1024
    return out


@swap
def mem_counts():
    m = meminfo()
    free = m.get("MemAvailable", m["MemFree"])
    return {"physMb": m["MemTotal"], "physFreeMb": free,
            "limitMb": m["MemTotal"] + m.get("SwapTotal", 0), "freeMb": free + m.get("SwapFree", 0)}


@swap
def page_file():
    return ("auto", 0)


@swap
def process_memory():
    out, page = [], os.sysconf("SC_PAGE_SIZE")
    for d in glob.glob("/proc/[0-9]*"):
        try:
            with open(d + "/stat") as f:
                head, tail = f.read().rsplit(")", 1)
            with open(d + "/statm") as f:
                rss = int(f.read().split()[1]) * page >> 20
            try:
                exe = os.readlink(d + "/exe")
            except OSError:
                exe = ""
            out.append((int(d[6:]), int(tail.split()[1]), head.split("(", 1)[1], rss, exe))
        except (OSError, ValueError, IndexError):
            pass
    return out


@swap
def our_processes(procs):
    mine = {os.getpid(), os.getppid()}
    grew = True
    while grew:
        new = {p[0] for p in procs if p[1] in mine} - mine
        grew = bool(new)
        mine |= new
    return [p for p in procs if p[0] in mine]


@swap
def _pc_cpu():
    with open("/proc/stat") as f:
        v = [int(x) for x in f.readline().split()[1:9]]
    t = (v[3] + v[4], sum(v))
    was, S._pc["cpu"] = S._pc["cpu"], t
    if not was or t[1] <= was[1]:
        return None
    return max(0.0, min(100.0, 100.0 * (1 - (t[0] - was[0]) / (t[1] - was[1]))))


gpu = {"t": 0, "v": None}


@swap
def _pc_gpu():
    busy = []
    for p in glob.glob("/sys/class/drm/card*/device/gpu_busy_percent"):      # AMD
        try:
            with open(p) as f:
                busy.append(float(f.read()))
        except (OSError, ValueError):
            pass
    if busy:
        return max(busy)
    if not shutil.which("nvidia-smi"):
        return None
    if time.time() - gpu["t"] > 5:                                           # NVIDIA: asking takes a moment, so not often
        gpu["t"] = time.time()
        try:
            r = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                               capture_output=True, text=True, timeout=3)
            gpu["v"] = max(float(x) for x in r.stdout.split())
        except (OSError, ValueError, subprocess.SubprocessError):
            gpu["v"] = None
    return gpu["v"]


# ------------------------------------------------------------ /showlocation: the window sees the clipboard and passes it on
@swap
def clip_loop():
    if os.environ.get("SPOONER_LINUX_HOST") != "1":
        return
    for ln in sys.stdin:
        c = S.coords_in(ln.strip())
        if c and game_running():
            S.fix["last"] = {"x": c[0], "y": c[1], "z": c[2], "t": time.time()}
    os._exit(0)                                                              # the window has gone: so do we


# ------------------------------------------------------------ reports and updates
scrub0 = S.scrub


@swap
def scrub(text):
    text = re.sub(r"/home/[^/\s\"']+", "/home/(you)", text)
    text = re.sub(r"(?i)(users[\\/]+)(?!public\b)[^\\/\"'\s]+", r"\1(you)", text)
    return scrub0(text)


report0 = S.send_report


@swap
def send_report(kind, note, *a, **k):
    # say plainly it isn't the Windows app, so nobody hunts for this port's bugs in it
    return report0(kind, "[UNOFFICIAL LINUX PORT] " + (note or ""), *a, **k)


install0 = S.update_install


@swap
def update_install(auto=False):
    # never by itself: a new version may need this port changed first
    return S.update_info() if auto else install0(auto)


for name in ("DashServer", "RemoteServer"):
    if hasattr(S, name):                           # Linux holds a closed port for a minute otherwise: no restarting
        getattr(S, name).allow_reuse_address = True

if missing:
    S.log("linux port: this version has no " + ", ".join(missing) + " - some things may not work")
S.log("linux port: game folders found: " + (", ".join(roots) or "none yet"))
if __name__ == "__main__":
    S.main()
