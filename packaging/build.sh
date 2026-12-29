#!/usr/bin/env bash
# Builds dist/spooner-systems-linux-<version>-x86_64.{tar.gz,deb,rpm,pkg.tar.zst}: the port with its own Python and Qt.
# Holds nothing of Spooner Systems itself. Needs uv and nfpm, on an Ubuntu 22.04 or later machine.
set -euo pipefail
cd "$(dirname "$0")/.."
version="${1:?wrapper version}"; app="${2:?Spooner Systems version it is for}"; name="spooner-systems-linux-$version-x86_64"
rm -rf dist; mkdir -p "dist/$name"; out="$PWD/dist/$name"
cp -a ./*.py ./*.js spooner-systems install.sh requirements.txt README.md packaging "$out/"
echo "$version" > "$out/PORT-VERSION"; echo "$app" > "$out/APP-VERSION"      # the first start fetches exactly that one

# a relocatable Python 3.13 (the app's backend is compiled for exactly that one)
UV_PYTHON_INSTALL_DIR="$PWD/dist/py" uv python install --no-bin 3.13
cp -a "$(find dist/py -maxdepth 1 -type d -name 'cpython-3.13.*' | head -1)" "$out/runtime"
uv pip install --python "$out/runtime/bin/python3" --break-system-packages --no-compile -r requirements.txt

# trim what a dash never uses
site="$(echo "$out"/runtime/lib/python3.13/site-packages)"
rm -rf "$out"/runtime/{share,include} "$out"/runtime/lib/python3.13/{test,idlelib,tkinter,ensurepip,turtledemo} "$out"/runtime/lib/{tcl*,tk*,itcl*,thread*,libtcl*,libtk*}
rm -rf "$site"/PySide6/{*.pyi,Qt/qml,Qt/translations/*.qm,examples,glue,include,typesystems,assistant,designer,linguist,lrelease,lupdate,qmlls,qmllint,qmlformat,balsam,balsamui,svgtoqml}
rm -f "$site"/PySide6/{Qt3D*,QtCharts*,QtDataVis*,QtGraphs*,QtDesigner*,QtMultimedia*,QtSensors*,QtBluetooth*,QtNfc*,QtSql*,QtTest*,QtRemote*,QtScxml*,QtStateMachine*,QtTextToSpeech*,QtSerial*,QtLocation*,QtSpatialAudio*,QtHelp*}
( cd "$site/PySide6/Qt/lib" && rm -f libQt6{3D,Charts,DataVis,Graphs,Designer,Multimedia,Sensors,Bluetooth,Nfc,Test,Remote,Scxml,StateMachine,TextToSpeech,Serial,Location,SpatialAudio,Help,ShaderTools,Quick3D,VirtualKeyboard}* libav*.so* libsw*.so* )
find "$out" -name __pycache__ -type d -prune -exec rm -rf {} +

# small X11 libraries that RHEL doesn't ship (used only where the system lacks them)
mkdir -p "$out/runtime/xlibs"
for l in libxcb-cursor.so.0 libxcb-icccm.so.4 libxcb-image.so.0 libxcb-keysyms.so.1 libxcb-render-util.so.0 libxcb-util.so.1 libxkbcommon-x11.so.0 libxkbfile.so.1; do
  p="$(ldconfig -p | awk -v l="$l" '$1==l && /x86-64/ {print $NF; exit}')"
  [ -n "$p" ] || { echo "install $l first"; exit 1; }
  cp -L "$p" "$out/runtime/xlibs/"
done
# compiled once here: an installed copy can't save that, and would start slower every time
"$out/runtime/bin/python3" -m compileall -q -j0 --invalidation-mode unchecked-hash "$out/runtime/lib/python3.13" "$out"/*.py || true

tar -C dist -czf "dist/$name.tar.gz" "$name"
python3 packaging/packages.py "dist/$name" "$version" dist
rm -rf dist/py "dist/$name"
( cd dist && for f in "$name".*; do sha256sum "$f" > "$f.sha256"; done )
ls -lh dist
