# Licenses of what the packages include

The wrapper's own code is © 2026 CySpiegel, under the GNU LGPL version 3 (`LICENSE`, with the GPL it builds on in
`licenses/GPL-3.0.txt`). That covers this repository's code only.

**Spooner Systems is not included** and not covered by it. It belongs to CitizenSpooner, who holds all rights to it. The first
start downloads it from its official page, under its own license. The ship models in it belong to Cloud Imperium.

The packages also carry these, unchanged, as separate files under `runtime/`:

| Part | License | Source code |
|---|---|---|
| Qt 6.12.1 (© The Qt Company Ltd. and contributors) | LGPL-3.0 | https://download.qt.io/official_releases/qt/6.12/6.12.1/ and https://code.qt.io |
| Qt WebEngine, which contains Chromium (© The Chromium Authors) | LGPL-3.0; Chromium: BSD-3-Clause, LGPL-2.1 and others, [listed by Qt](https://doc.qt.io/qt-6/qtwebengine-licensing.html) | same as Qt (module `qtwebengine`) |
| PySide6 and Shiboken6 6.12.1 (© The Qt Company Ltd.) | LGPL-3.0 | https://code.qt.io/cgit/pyside/pyside-setup.git (tag `v6.12.1`) |
| python-xlib 0.33 | LGPL-2.1 or later | https://github.com/python-xlib/python-xlib |
| Python 3.13 (python-build-standalone) | PSF-2.0, and others for its libraries | https://github.com/astral-sh/python-build-standalone |
| gRPC 1.86.1 | Apache-2.0 | https://github.com/grpc/grpc |
| Protocol Buffers 6.31.1 | BSD-3-Clause | https://github.com/protocolbuffers/protobuf |
| six, typing_extensions | MIT, PSF-2.0 | https://pypi.org |
| Small X11 libraries (`runtime/xlibs`) | MIT/X11 style | https://packages.ubuntu.com/source/noble/ |

The license texts are in `licenses/`, in `runtime/lib/python3.13/LICENSE.txt`, and beside each Python package.

## Using your own Qt

The LGPL gives you the right to change the Qt, PySide6 and python-xlib in here and run the wrapper with your version. They
are ordinary shared libraries and Python files, loaded at run time. Replace them in
`runtime/lib/python3.13/site-packages/PySide6` (Qt's own are in `Qt/lib`) with a compatible build and start the wrapper as
usual. You may also reverse engineer the wrapper to debug such changes. Nothing checks or blocks a replaced file.

Qt is a trademark of The Qt Company Ltd. This project is not connected with The Qt Company.
