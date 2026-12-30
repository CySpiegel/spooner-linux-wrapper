**Unofficial** Linux wrapper for [Spooner Systems](https://github.com/citizenspooner/SpoonerSystems-Beta). Not made, checked or supported by CitizenSpooner.

@FIXED@
### Install

| Your system | Install |
|---|---|
| Ubuntu 24.04+, Debian 13 | `sudo apt install ./spooner-systems-linux-@VERSION@-x86_64.deb` |
| RHEL 10, Alma, Rocky, Fedora | `sudo dnf install ./spooner-systems-linux-@VERSION@-x86_64.rpm` |
| CachyOS, Arch | `sudo pacman -U spooner-systems-linux-@VERSION@-x86_64.pkg.tar.zst` |
| Bazzite, anything else | unpack the `.tar.gz`, then `./install.sh` (without sudo) |

### What it does

- Runs Spooner Systems on Linux with its own window, tray icon, pop-out panels, on-screen notifications and browser sign-in.
- Finds Star Citizen installed with LUG Helper, Lutris, Heroic, Bottles or Steam.
- Presses your keybinds only in Star Citizen, never in another window.
- Switch to it with Alt-Tab and the game lets go of the mouse, so you can click everything. Buttons still reach the game.
- Moves the MFD screens more smoothly than the original, without changing the app's files.
- Is built and tested for each new Spooner Systems version, and carries the same version number.

### Performance settings

Open **Spooner Systems Performance** from your app menu, or run `spooner-systems --performance`.

| MFD smoothness | Updates a second |
|---|---|
| Off | 2, as in the original app |
| Light | up to 5 |
| **Balanced** (default) | up to 10 |
| Smooth | up to about 15, with gliding bars and the ship at up to 60 FPS. Costs the most |

- **What draws the dash:** the graphics card, or the processor only. The second leaves the graphics card to the game, but has no 3D ship or 3D map.
- **The game goes first** when the processor is busy (on by default).
- The window shows how much of your processor the dash is using.

### Good to know

- **Upgrading:** install this over any earlier version. The app and your settings stay.
- **Not in this version:** MINING > AUTO-READ, MAP > EXACT SPOT, stick inputs over the game, and several panels in one pop-out window. The [README](https://github.com/CySpiegel/spooner-linux-wrapper#not-in-this-version) has the full list.
- **Nothing seems to open on GNOME?** Look behind your other windows.

### License and disclaimer

Spooner Systems itself isn't included. The first start downloads it from its official page (about 940 MB) and sets it up.

**Spooner Systems belongs to CitizenSpooner, who holds all rights to it.** Only the Linux wrapper is mine, under the LGPL v3.

Includes Qt and PySide6 under the LGPL v3. [Licenses and where to get the source code](https://github.com/CySpiegel/spooner-linux-wrapper/blob/v@VERSION@/THIRD-PARTY-NOTICES.md)

