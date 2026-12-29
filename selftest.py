"""--libs: print the bundled X11 library folder if this system lacks any of them.
--missing: list system libraries that are missing. Otherwise: check that everything the port needs starts."""
import os
import subprocess
import sys
import tempfile

BUNDLED = os.environ.get("SPOONER_LIBS", "")


def missing(extra=""):
    import PySide6
    top = os.path.dirname(PySide6.__file__)
    env = dict(os.environ)
    if extra:
        env["LD_LIBRARY_PATH"] = extra + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    out = set()
    for f in ("Qt/plugins/platforms/libqxcb.so", "Qt/libexec/QtWebEngineProcess", "Qt/lib/libQt6WebEngineCore.so.6", "QtWidgets.abi3.so"):
        r = subprocess.run(["ldd", os.path.join(top, f)], capture_output=True, text=True, env=env)
        out |= {ln.split()[0] for ln in r.stdout.splitlines() if "not found" in ln}
    return sorted(out)


def main():
    if "--libs" in sys.argv:
        if BUNDLED and missing():
            print(BUNDLED)
        return 0
    lack = missing(BUNDLED)
    if "--missing" in sys.argv:
        print("\n".join(lack))
        return 0
    if lack:
        print("MISSING LIBRARIES: " + ", ".join(lack))
        return 1
    import ssl
    if not ssl.create_default_context().get_ca_certs():
        print("FAILED: no web certificates found")
        return 1
    import google.protobuf  # noqa: F401
    import grpc  # noqa: F401
    import Xlib  # noqa: F401
    if BUNDLED and missing() and BUNDLED not in os.environ.get("LD_LIBRARY_PATH", ""):
        os.environ["LD_LIBRARY_PATH"] = BUNDLED
        os.execv(sys.executable, [sys.executable] + sys.argv)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--disable-gpu"
    if os.geteuid() == 0:
        os.environ["QTWEBENGINE_DISABLE_SANDBOX"] = "1"         # containers only; the app itself never does this
    from PySide6.QtCore import QTimer
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
    from PySide6.QtWidgets import QApplication
    a = QApplication(sys.argv[:1])
    with tempfile.TemporaryDirectory():
        prof = QWebEngineProfile()
        page, got = QWebEnginePage(prof), []

        def result(v):
            got.append(v)
            a.quit()
        page.loadFinished.connect(lambda ok: page.runJavaScript("6*7", result))
        page.setHtml("<p>hello</p>")
        QTimer.singleShot(40000, a.quit)
        a.exec()
        del page
    ok = got and int(got[0]) == 42
    print("OK: Python %s, Qt web engine works" % sys.version.split()[0] if ok else "FAILED: the web engine didn't answer")
    sys.stdout.flush()
    os._exit(0 if ok else 1)


if __name__ == "__main__":
    sys.exit(main())
