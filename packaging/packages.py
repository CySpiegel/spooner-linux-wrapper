"""Makes the .deb, .rpm and pacman packages from an unpacked build. Usage: packages.py <folder> <version> <out>  (nfpm on PATH)"""
import json
import os
import subprocess
import sys

top, version, out = os.path.abspath(sys.argv[1]), sys.argv[2], os.path.abspath(sys.argv[3])
here = os.path.dirname(os.path.abspath(__file__))
LIB = "/usr/lib/spooner-systems-linux"             # not /opt: Bazzite and other image-based systems can't take packages there


def names(f):
    with open(os.path.join(here, f), encoding="utf-8") as fh:
        return fh.read().split()


sonames = subprocess.run([sys.executable, here + "/needs.py", top], capture_output=True, text=True, check=True).stdout.split()
# rpm: by library, not by package name, so one package fits RHEL, Fedora and openSUSE alike
rpm = ["%s()(64bit)" % s for s in sonames] + ["xdg-utils", "ca-certificates", "glibc >= 2.34"]
deb = ["%s | %s" % (n, n[:-3]) if n.endswith("t64") else n for n in names("deps-ubuntu.txt") if n != "curl"] + ["libc6 (>= 2.34)"]
arch = [n for n in names("deps-arch.txt") if n != "curl"]

sys.path.insert(0, os.path.dirname(here))
import shortcut  # noqa: E402

desktops = [os.path.join(out, n) for n in shortcut.FILES]
for p, text in zip(desktops, shortcut.FILES.values()):
    with open(p, "w", encoding="utf-8") as f:
        f.write(text % "spooner-systems")
modules = os.path.join(out, "spooner-systems.conf")
with open(modules, "w", encoding="utf-8") as f:
    f.write("uinput\n")

cfg = {
    "name": "spooner-systems-linux", "arch": "amd64", "platform": "linux", "version": version, "version_schema": "none", "release": "1",
    "section": "games", "priority": "optional", "maintainer": "CySpiegel <CySpiegel@users.noreply.github.com>",
    "homepage": "https://github.com/CySpiegel/spooner-linux-wrapper", "license": "LGPL-3.0-only AND LGPL-2.1-or-later AND MIT AND BSD-3-Clause AND Apache-2.0 AND PSF-2.0",
    "description": "Unofficial Linux wrapper for Spooner Systems, a Star Citizen dashboard.\n"
                   "Spooner Systems belongs to CitizenSpooner, who holds all rights to it.\n"
                   "It does not contain Spooner Systems: the first start downloads that from its official page.\n"
                   "Lets the person logged in at this PC use /dev/uinput, so the dash can press keybinds.",
    "contents": [
        {"src": top, "dst": LIB, "type": "tree"},
        {"src": LIB + "/spooner-systems", "dst": "/usr/bin/spooner-systems", "type": "symlink"},
        *({"src": p, "dst": "/usr/share/applications/" + os.path.basename(p)} for p in desktops),
        {"src": here + "/70-spooner-systems.rules", "dst": "/usr/lib/udev/rules.d/70-spooner-systems.rules"},
        {"src": LIB + "/THIRD-PARTY-NOTICES.md", "dst": "/usr/share/doc/spooner-systems-linux/THIRD-PARTY-NOTICES.md", "type": "symlink"},
        {"src": LIB + "/LICENSE", "dst": "/usr/share/doc/spooner-systems-linux/copyright", "type": "symlink"},
        {"src": modules, "dst": "/usr/lib/modules-load.d/spooner-systems.conf"},
    ],
    "scripts": {"postinstall": here + "/after-install.sh", "postremove": here + "/after-remove.sh"},
    "overrides": {
        "deb": {"depends": deb, "recommends": ["xwayland"]},
        "rpm": {"depends": rpm, "recommends": ["xorg-x11-server-Xwayland"]},
        "archlinux": {"depends": arch},
    },
    "rpm": {"group": "Amusements/Games", "compression": "zstd"},
    "deb": {"compression": "zstd"},
    "archlinux": {"packager": "CySpiegel <CySpiegel@users.noreply.github.com>"},
}
path = os.path.join(out, "nfpm.json")
with open(path, "w", encoding="utf-8") as f:
    json.dump(cfg, f, indent=1)                    # JSON is YAML too
base = os.path.join(out, "spooner-systems-linux-%s-x86_64" % version)
for kind, ext in (("deb", ".deb"), ("rpm", ".rpm"), ("archlinux", ".pkg.tar.zst")):
    subprocess.run(["nfpm", "package", "-f", path, "-p", kind, "-t", base + ext], check=True)
for p in (path, modules, *desktops):
    os.remove(p)
