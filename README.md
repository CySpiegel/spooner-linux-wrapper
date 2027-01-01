# Linux wrapper for Spooner Systems (unofficial)

Runs [Spooner Systems](https://github.com/citizenspooner/SpoonerSystems-Beta), the Star Citizen dashboard, on Linux.
It is not made, checked or supported by CitizenSpooner or Cloud Imperium. Please don't report its problems to them.

> **Disclaimer.** Spooner Systems is not mine. It belongs to CitizenSpooner, who holds all rights to it, and it stays under
> [his own license](https://github.com/citizenspooner/SpoonerSystems-Beta/blob/main/LICENSE). I own only this Linux wrapper.
> Star Citizen, its ships and names belong to Cloud Imperium.

**This repository and its downloads contain none of Spooner Systems.** You install the wrapper and open it. It then
downloads the app to your PC from the official page, sets it up and starts it. The app's files are not changed, and it
stays under its own LICENSE.

The wrapper adds a Linux window, tray icon, key presses and notifications, and makes the MFD screens move smoothly.

## Install

For 64-bit Intel/AMD. Python and Qt are included. Download one file from this repository's **Releases**:

| Your system | Install |
|---|---|
| Ubuntu 24.04+, Debian 13 | `sudo apt install ./spooner-systems-linux-*.deb` |
| RHEL 10, Alma, Rocky, Fedora | `sudo dnf install ./spooner-systems-linux-*.rpm` |
| openSUSE Tumbleweed | `sudo zypper install --allow-unsigned-rpm ./spooner-systems-linux-*.rpm` |
| CachyOS, Arch | `sudo pacman -U spooner-systems-linux-*.pkg.tar.zst` |
| Bazzite, anything else | unpack the `.tar.gz`, then `./install.sh` (without `sudo`) |

The installer in the `.tar.gz` is meant for a terminal. Double-clicked, it shows nothing while it works, then opens the app.

1. Open **Spooner Systems** from your app menu. The first start downloads the app itself, or takes a folder you have.
2. In the dash: **Settings > GAME**, press **SWITCH ON TELEMETRY**, then restart Star Citizen.

The game is found by itself when it was installed with LUG Helper, Lutris, Heroic, Bottles or Steam, or while it is running.

### Key presses

The dash presses a key only while Star Citizen is the window in front. On Wayland this needs `/dev/uinput`, a virtual
keyboard. The packages set that up. With the `.tar.gz`, run `./install.sh --keys`. It lets any program you run type as you.

To tell which window is in front, the wrapper uses X11 or XWayland. If Wine runs in its native Wayland mode, it asks
Hyprland, Sway, Niri, or KDE (install `kdotool`). GNOME can't be asked, so there the buttons press nothing.

## Performance: how smooth, and what it may use

Open **Spooner Systems Performance** from your app menu, choose **Performance...** in the tray menu, or run
`spooner-systems --performance`. It also shows how much of your processor the dash is using.

| MFD smoothness | Updates a second | Bars glide | 3D ship |
|---|---|---|---|
| Off | 2, as in the original app | no | as in the original |
| Light | up to 5 | no | up to 15 FPS |
| **Balanced** (default) | up to 10 | no | as in the original |
| Smooth | up to about 15 | yes | up to 60 FPS |

This changes at once, and only does work while an MFD is on show. Gliding bars cost the most, so only Smooth has them.

- **What draws the dash:** the graphics card (default), or the processor only. The second leaves the graphics card to the game,
  but there is no 3D ship or 3D map. If the graphics card gives a blank window, the wrapper switches to safer drawing by
  itself. Press *Restart the dash* in that window, or delete `~/.local/share/spooner-systems-linux/safe-drawing`, to retry.
- **The game goes first** (on by default): when the processor is busy, Linux serves the game before the dash.

## Not in this version

- MINING > AUTO-READ and MAP > EXACT SPOT (they use Windows' text reader), and the scanner picture in reports
- Stick inputs over the game
- Several panels combined in one pop-out window
- Keeping the mouse off the dash while the cockpit lock is on
- The FPS counter from PresentMon (the game's own FPS still shows)

## Good to know

- App updates install only when you press INSTALL. A new version can need a new version of this wrapper.
- A blank window: the wrapper notices after 9 seconds and starts again with safer drawing.
- A telemetry passphrase you type in is kept in the app's `data` folder, readable by you only but not encrypted.
- Reports you send from the app are marked "UNOFFICIAL LINUX PORT".
- Remove it with your package manager, or `./install.sh --uninstall` for the `.tar.gz`. The app and your settings stay in
  `~/.local/share/spooner-systems-linux`.

## License

- **Spooner Systems:** © CitizenSpooner, all rights his. It is not in this repository or its downloads, and nothing here gives you
  any rights to it.
- **This wrapper:** © 2026 CySpiegel, under the [GNU LGPL v3](LICENSE), the license Qt itself is used under here.
- **Qt, PySide6 and the other parts in the packages:** their own licenses, see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

## How releases are made

Once a day GitHub looks for a new Spooner Systems version. If there is one, it builds the wrapper for it, installs it on
Ubuntu, Debian, AlmaLinux 10 (built to match RHEL 10), Fedora, openSUSE, CachyOS and Bazzite, and runs it with the real
app and a stand-in for the game (`tests/compat.py`). If all of that passes, the wrapper is published under the app's
version number. If not, nothing is published and an issue is opened here, with the end of the failed log in it.

The app is downloaded for the test only, then thrown away with the test machine. It is never stored or published here.

A commit whose first line starts with `Fix: ` is listed under "Bugs fixed" on the next release page and every one after it.

`packaging/build.sh 0.2.11 0.2.11` builds the packages by hand. For a wrapper-only fix, see `packaging/version.sh`.
