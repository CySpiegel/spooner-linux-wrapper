"""Does this wrapper work with this version of Spooner Systems? Runs the real app through the wrapper, with a stand-in game.
Usage: compat.py <wrapper folder> <app folder>   (needs Xvfb, openbox, and tests/requirements.txt)"""
import json
import os
import signal
import site
import subprocess
import sys
import tempfile
import time
import urllib.request

import websocket

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import perf  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
wrapper, app = map(os.path.abspath, sys.argv[1:3])
home = tempfile.mkdtemp()
game_dir = home + "/Games/star-citizen/drive_c/Program Files/Roberts Space Industries/StarCitizen/LIVE"
KEYS, DISPLAY, PORT = home + "/keys.txt", ":78", 9334
bad, running = [], []
direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def check(name, ok, more=""):
    print(("ok    " if ok else "FAIL  ") + name + ("   " + str(more)[:300] if more != "" else ""), flush=True)
    if not ok:
        bad.append(name)


def start(cmd, log, **env):
    p = subprocess.Popen(cmd, stdout=open(home + "/" + log, "w"), stderr=subprocess.STDOUT, start_new_session=True,
                         env=dict(os.environ, HOME=home, DISPLAY=DISPLAY, **env), **({"executable": sys.executable} if log == "game.log" else {}))
    running.append(p)
    return p


def js(code):
    pages = [p for p in json.load(direct.open("http://127.0.0.1:%d/json" % PORT, timeout=10)) if p["type"] == "page" and "solo=" not in p["url"]]
    w = websocket.create_connection(pages[0]["webSocketDebuggerUrl"], suppress_origin=True, timeout=60, http_no_proxy=["*"])
    w.send(json.dumps({"id": 1, "method": "Runtime.evaluate", "params": {"expression": code, "awaitPromise": True, "returnByValue": True}}))
    while True:
        r = json.loads(w.recv())
        if r.get("id") == 1:
            w.close()
            return r["result"]["result"].get("value")


def until(code, secs=60):
    end = time.time() + secs
    while time.time() < end:
        try:
            v = js(code)
            if v:
                return v
        except Exception:
            pass
        time.sleep(1)
    return None


def main():
    os.makedirs(game_dir + "/Bin64")
    open(game_dir + "/Bin64/StarCitizen.exe", "w").close()
    with open(game_dir + "/Game.log", "w") as f:
        f.write("<2026-01-01T00:00:00.000Z> Log started\n")
    with open(game_dir + "/user.cfg", "w") as f:         # lower case on purpose: Linux cares, the app doesn't
        f.write("r_displayinfo = 1\n")
    os.makedirs(home + "/Games/star-citizen/dosdevices")
    os.symlink("../drive_c", home + "/Games/star-citizen/dosdevices/c:")

    start(["Xvfb", DISPLAY, "-screen", "0", "1920x1080x24"], "x.log")
    time.sleep(2)
    if os.environ.get("WM") == "mutter":                 # GNOME's
        start(["dbus-run-session", "--", "mutter", "--x11"], "wm.log")
        time.sleep(4)
    else:
        start(["openbox"], "wm.log")
    time.sleep(1)
    exe = "C:\\Program Files\\Roberts Space Industries\\StarCitizen\\LIVE\\Bin64\\StarCitizen.exe"
    start([exe, HERE + "/fakegame.py", app, KEYS], "game.log", WINEPREFIX=home + "/Games/star-citizen",
          PYTHONPATH=":".join(site.getsitepackages()))
    time.sleep(3)
    flags = "--autoplay-policy=no-user-gesture-required --disable-gpu-compositing --disable-3d-apis"
    env = {"QTWEBENGINE_REMOTE_DEBUGGING": str(PORT), "QTWEBENGINE_CHROMIUM_FLAGS": flags}
    if os.geteuid() == 0:
        env["QTWEBENGINE_DISABLE_SANDBOX"] = "1"
    start([wrapper + "/spooner-systems", app], "host.log", **env)

    check("the page opens", until("document.querySelectorAll('#tabs [data-page]').length > 5", 90))
    check("the page knows it can use the browser (sign-in)", until("window.__hostBrowser === true", 30))
    check("live data from the game", until("/LIVE/.test((document.querySelector('#src')||{}).innerText||'')", 60))
    js("(document.querySelector('#tabs [data-page=mfd]').click(),1)")
    n = until("[...document.querySelectorAll('.mf')].filter(e=>e.offsetParent).length", 20)
    check("MFD screens show", n and n >= 1, n)
    time.sleep(3)
    r = js("""new Promise(done=>{let rebuilt=0;const mo=new MutationObserver(l=>{for(const m of l)for(const n of m.addedNodes)if(n.classList&&n.classList.contains('mfd-screen'))rebuilt++});
      document.querySelectorAll('.mf').forEach(e=>mo.observe(e,{subtree:true,childList:true}));const d=(window.__spoonerSmooth||{}).draws;
      setTimeout(()=>done({draws:((window.__spoonerSmooth||{}).draws-d)/5,rebuilt}),5000)})""") or {}
    check("smooth MFDs: drawn as data comes", (r.get("draws") or 0) >= 4, "%s a second" % r.get("draws"))
    check("smooth MFDs: changed in place", r.get("rebuilt") == 0, r)
    # the performance settings, changed while it runs
    for name, lo, hi in (("off", 0, 0), ("light", 2, 5.5), ("balanced", 4, 10.5), ("smooth", 6, 25)):
        with open(home + "/.local/share/spooner-systems-linux/performance.json", "w") as f:
            json.dump({"mfd": name}, f)
        time.sleep(2)
        n = js("new Promise(done=>{const s=window.__spoonerSmooth,d=s.draws;setTimeout(()=>done((s.draws-d)/4),4000)})")
        a, t = perf.used(running[-1].pid), time.time()
        time.sleep(5)
        cost = sum(v - a.get(p, 0) for p, v in perf.used(running[-1].pid).items()) / (time.time() - t)
        check("MFD smoothness %s" % name, n is not None and lo <= n <= hi, "%s a second, %d%% of one processor core" % (n, cost * 100))
    subprocess.run("xdotool search --name '^Star Citizen' windowactivate --sync", shell=True, env=dict(os.environ, DISPLAY=DISPLAY))
    time.sleep(1)
    said = js("""new Promise(r=>{chrome.webview.addEventListener('message',e=>{const d=JSON.parse(e.data);if(d.type==='pressed'&&d.action==='v_lights')r(d)});
      chrome.webview.postMessage(JSON.stringify({type:'press',action:'v_lights',hold:60}));setTimeout(()=>r(null),8000)})""")
    time.sleep(1)
    with open(KEYS) as f:
        pressed = [ln for ln in f if ln.startswith("down")]
    check("a button presses its key in the game", said and said.get("ok") and pressed, said)

    # switching to the dash: the game must let go of the mouse
    def x(cmd):
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, env=dict(os.environ, DISPLAY=DISPLAY)).stdout.split()

    def front():
        return " ".join(x("xdotool getactivewindow getwindowname")).strip()

    def said_by_game(word):
        with open(KEYS) as f:
            return sum(ln.startswith(word) for ln in f)
    dash = x("xdotool search --name '^Spooner Systems$'")[-1]
    js("(window.taps=0,addEventListener('pointerdown',()=>taps++,true),1)")
    check("the game is in front first", front() == "Star Citizen", front())
    x("xdotool windowactivate " + dash)
    time.sleep(1.5)
    check("switching to the dash gives it the focus", front() == "Spooner Systems", front())
    at = dict(v.split("=") for v in x("xdotool getwindowgeometry --shell " + dash))
    clicks = said_by_game("click")
    x("xdotool mousemove %d %d click 1" % (int(at["X"]) + int(at["WIDTH"]) // 2, int(at["Y"]) + int(at["HEIGHT"]) - 30))
    time.sleep(1)
    check("clicks then reach the dash, not the game", js("taps") == 1 and said_by_game("click") == clicks, js("taps"))
    downs = said_by_game("down")
    said = js("""new Promise(r=>{chrome.webview.addEventListener('message',e=>{const d=JSON.parse(e.data);if(d.type==='pressed'&&d.action==='v_lights')r(d)});
      chrome.webview.postMessage(JSON.stringify({type:'press',action:'v_lights',hold:60}));setTimeout(()=>r(null),8000)})""")
    time.sleep(1)
    check("a button still presses its key in the game", said and said.get("ok") and said_by_game("down") > downs, said)
    check("and the dash has the focus again after", front() == "Spooner Systems", front())

    with open(app + "/data/server.log", encoding="utf-8", errors="replace") as f:
        log = f.read()
    gone = [ln for ln in log.splitlines() if "linux port: this version has no" in ln]
    check("every Windows part the wrapper replaces is still there", not gone, gone[-1] if gone else "")
    with open(home + "/host.log", encoding="utf-8", errors="replace") as f:
        errs = [ln.strip() for ln in f if "Traceback" in ln or "service ended" in ln or "not known here" in ln]
    check("no errors in the wrapper", not errs, errs[:3] if errs else "")


try:
    main()
except Exception as e:
    check("the test itself ran", False, repr(e))
finally:
    if bad:
        for n in ("host.log", "game.log"):
            try:
                with open(home + "/" + n, errors="replace") as f:
                    print("---- " + n + "\n" + "".join(f.readlines()[-25:]))
            except OSError:
                pass
    for p in reversed(running):
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except OSError:
            pass
print("PASSED" if not bad else "FAILED: " + "; ".join(bad))
sys.exit(1 if bad else 0)
