"""Finding Star Citizen on Linux: Wine prefixes, the running game, and path translation."""
import glob
import json
import os
import re

HOME = os.path.expanduser("~")
RSI = "Roberts Space Industries/StarCitizen"
EXE = "starcitizen.exe"


def _read(path, mode="r"):
    try:
        with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8", "errors": "replace"})) as f:
            return f.read()
    except OSError:
        return b"" if "b" in mode else ""


def fixcase(path):
    """The same path as it is really spelled on disk. Wine ignores case; Linux does not."""
    if not path or os.path.lexists(path):
        return path
    absolute = os.path.isabs(path)
    here = "/" if absolute else "."
    parts = [p for p in path.split("/") if p and p != "."]
    for i, part in enumerate(parts):
        nxt = os.path.join(here, part)
        if not os.path.lexists(nxt):
            try:
                same = sorted(n for n in os.listdir(here) if n.lower() == part.lower())
            except OSError:
                same = []
            if not same:
                return os.path.join(here, *parts[i:])      # not there under any spelling: keep what was asked
            nxt = os.path.join(here, same[0])
        here = nxt
    return here


def running():
    """(pid, Linux path of StarCitizen.exe or None), or None when the game isn't running."""
    for d in glob.glob("/proc/[0-9]*"):
        raw = _read(d + "/cmdline", "rb")
        first = raw.split(b"\0", 1)[0].decode("utf-8", "replace")
        if first.replace("\\", "/").rsplit("/", 1)[-1].lower() != EXE:
            continue
        return int(d[6:]), exe_path(d, first)
    return None


def exe_path(proc, first):
    if first.startswith("/"):
        return fixcase(first) if os.path.isfile(fixcase(first)) else None
    m = re.match(r"^([A-Za-z]):[\\/](.*)$", first)
    if not m:
        return None
    env = dict(p.split("=", 1) for p in _read(proc + "/environ", "rb").decode("utf-8", "replace").split("\0") if "=" in p)
    prefixes = [env.get("WINEPREFIX")]
    if env.get("STEAM_COMPAT_DATA_PATH"):
        prefixes.append(env["STEAM_COMPAT_DATA_PATH"] + "/pfx")
    prefixes.append(HOME + "/.wine")
    rel = m.group(2).replace("\\", "/")
    for p in filter(None, prefixes):
        base = os.path.join(p, "dosdevices", m.group(1).lower() + ":")
        if not os.path.exists(base):
            base = os.path.join(p, "drive_" + m.group(1).lower())
        got = fixcase(os.path.join(os.path.realpath(base), rel))
        if os.path.isfile(got):
            return got
    return None


def _prefixes():
    """Wine prefixes in the places Linux launchers put them."""
    if os.environ.get("WINEPREFIX"):
        yield os.environ["WINEPREFIX"]
    # LUG Helper writes down where it installed the game
    yield _read(HOME + "/.config/starcitizen-lug/winedir.conf").strip()
    pats = ["Games/*", "Games/*/*", ".wine", ".local/share/wineprefixes/*",
            ".local/share/lutris/runners/wine/prefix*", "Games/Heroic/Prefixes/*", "Games/Heroic/Prefixes/*/*",
            "Games/umu/*", ".local/share/bottles/bottles/*",
            ".var/app/com.usebottles.bottles/data/bottles/bottles/*",
            ".local/share/Steam/steamapps/compatdata/*/pfx", ".steam/steam/steamapps/compatdata/*/pfx",
            ".steam/root/steamapps/compatdata/*/pfx", ".var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/compatdata/*/pfx",
            ".var/app/net.lutris.Lutris/data/lutris/prefixes/*"]
    for p in pats:
        yield from sorted(glob.glob(os.path.join(HOME, p)))


def find_roots():
    """Every StarCitizen folder (the one holding LIVE / PTU) that can be found."""
    out, seen = [], set()

    def add(p):
        p = fixcase(p)
        real = os.path.realpath(p)
        if real in seen or not os.path.isdir(p):
            return
        seen.add(real)
        try:
            subs = os.listdir(p)
        except OSError:
            return
        if any(os.path.isfile(fixcase(os.path.join(p, s, "Bin64/StarCitizen.exe")))
               or os.path.isfile(fixcase(os.path.join(p, s, "Game.log"))) for s in subs):
            out.append(p)

    r = running()
    if r and r[1]:
        add(os.path.dirname(os.path.dirname(os.path.dirname(r[1]))))
    lug = _read(HOME + "/.config/starcitizen-lug/gamedir.conf").strip()
    if lug:
        add(lug)
    for p in _prefixes():
        if not p:
            continue
        for sub in ("Program Files/", "", "Games/"):
            add(os.path.join(p, "drive_c", sub + RSI))
        add(os.path.join(p, "drive_c", "Games/StarCitizen"))
    return out


if __name__ == "__main__":
    print(json.dumps({"running": running(), "found": find_roots()}, indent=1))
