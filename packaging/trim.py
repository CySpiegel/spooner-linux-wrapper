"""Keeps only the parts of Qt the wrapper uses. That is smaller, and it leaves out the Qt add-ons that are GPL-only
(HTTP Server, Network Authorization, Lottie, Quick Timeline, Canvas Painter, ...): what stays is LGPL. Usage: trim.py <runtime folder>"""
import glob
import os
import shutil
import subprocess
import sys

site = glob.glob(sys.argv[1] + "/lib/python3.*/site-packages")[0]
py, qt = site + "/PySide6", site + "/PySide6/Qt"
MODULES = {"QtCore", "QtGui", "QtWidgets", "QtNetwork", "QtDBus", "QtPrintSupport", "QtWebChannel", "QtWebEngineCore", "QtWebEngineWidgets"}
PLUGINS = {"platforms": ("libqxcb", "libqoffscreen", "libqminimal"), "xcbglintegrations": None, "platforminputcontexts": ("libcompose", "libibus"),
           "platformthemes": None, "imageformats": ("libqsvg", "libqico", "libqjpeg", "libqgif", "libqwebp"), "iconengines": None, "tls": None,
           "networkinformation": None}
GPL_ONLY = ("HttpServer", "NetworkAuth", "Lottie", "QuickTimeline", "Quick3D", "CanvasPainter", "Charts", "DataVis", "Graphs", "VirtualKeyboard",
            "WaylandCompositor", "Grpc", "Protobuf", "Mqtt", "Coap")


def drop(p):
    shutil.rmtree(p) if os.path.isdir(p) and not os.path.islink(p) else os.remove(p)


def needs(f):
    out = subprocess.run(["readelf", "-d", f], capture_output=True, text=True, check=True).stdout
    return [ln.split("[")[1].rstrip("]") for ln in out.splitlines() if "(NEEDED)" in ln]


for p in glob.glob(py + "/*"):
    n = os.path.basename(p)
    if (n.endswith(".abi3.so") and n.split(".")[0] not in MODULES) or n in ("QtAsyncio", "scripts", "doc", "qsb", "lib") or n.startswith("libpyside6qml"):
        drop(p)
for p in glob.glob(qt + "/plugins/*"):
    keep = PLUGINS.get(os.path.basename(p), ())
    if keep == ():
        drop(p)
        continue
    for f in glob.glob(p + "/*"):
        if keep is not None and not os.path.basename(f).startswith(keep):
            drop(f)
for p in glob.glob(qt + "/libexec/*"):
    if os.path.basename(p) != "QtWebEngineProcess":
        drop(p)
for p in (qt + "/metatypes", *glob.glob(site + "/pip"), *glob.glob(site + "/pip-*"), *glob.glob(sys.argv[1] + "/bin/pip*")):
    if os.path.exists(p):
        drop(p)

have = {os.path.basename(p): p for p in glob.glob(qt + "/lib/*.so*")}
todo = glob.glob(py + "/*.so*") + glob.glob(qt + "/plugins/*/*.so") + [qt + "/libexec/QtWebEngineProcess"] + [p for n, p in have.items() if n.startswith("libQt6FFmpegStub")]
used = set()
while todo:
    f = todo.pop()
    if f not in used:
        used.add(f)
        todo += [have[n] for n in needs(f) if n in have]
gone = [n for n, p in have.items() if p not in used]
for n in gone:
    drop(have[n])
left = [n for n in os.listdir(qt + "/lib") + os.listdir(py) if any(g in n for g in GPL_ONLY)]
if left:
    sys.exit("GPL-only parts of Qt are still needed: " + ", ".join(left))
print("Qt libraries kept: %d, left out: %d" % (len(have) - len(gone), len(gone)))
