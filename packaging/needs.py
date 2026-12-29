"""Lists the system libraries (sonames) the packaged Qt needs and doesn't carry. Usage: needs.py <package folder>"""
import glob
import os
import subprocess
import sys

top = sys.argv[1]
have = {}
for p in glob.glob(top + "/runtime/lib/python3.13/site-packages/**/*.so*", recursive=True) + glob.glob(top + "/runtime/xlibs/*"):
    have.setdefault(os.path.basename(p), p)
qt = top + "/runtime/lib/python3.13/site-packages/PySide6/Qt"
todo = [qt + "/plugins/platforms/libqxcb.so", qt + "/libexec/QtWebEngineProcess", have["QtWebEngineWidgets.abi3.so"],
        *glob.glob(qt + "/plugins/xcbglintegrations/*.so")]
done, out = set(), set()
while todo:
    f = todo.pop()
    if f in done:
        continue
    done.add(f)
    for ln in subprocess.run(["readelf", "-d", f], capture_output=True, text=True, check=True).stdout.splitlines():
        if "(NEEDED)" in ln:
            so = ln.split("[")[1].rstrip("]")
            if so in have:
                todo.append(have[so])
            else:
                out.add(so)
print("\n".join(sorted(s for s in out if not s.startswith(("libc.so", "ld-linux", "libm.so", "libpthread", "libdl", "librt", "libresolv")))))
