#!/usr/bin/env bash
# Sets up the Spooner Systems Linux port for this user.
#   ./install.sh                      install and add a menu entry (the first start downloads the official app)
#   ./install.sh --app /path/to/app   use a Spooner Systems folder you already have
#   ./install.sh --keys               only: let the dash press keys (asks for sudo)
#   ./install.sh --uninstall          remove the port (the app folder and your settings stay)
set -euo pipefail
here="$(dirname "$(readlink -f "$0")")"
data="${XDG_DATA_HOME:-$HOME/.local/share}"; conf="${XDG_CONFIG_HOME:-$HOME/.config}/spooner-systems-linux"
dest="$data/spooner-systems-linux/port"; app=""; keys=ask
rule=/etc/udev/rules.d/70-spooner-systems.rules

# Double-clicked in a file manager there is no terminal: messages go to a window and a log instead
tty=yes; note="${XDG_CACHE_HOME:-$HOME/.cache}/spooner-systems-install.log"
if [ ! -t 1 ] && [ ! -t 2 ] && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
  tty=no; keys=no; mkdir -p "$(dirname "$note")"; exec >"$note" 2>&1
fi
window() {
  if command -v kdialog >/dev/null; then kdialog --title "Spooner Systems" --msgbox "$1"
  elif command -v zenity >/dev/null; then zenity --info --no-markup --title "Spooner Systems" --text "$1"
  elif command -v notify-send >/dev/null; then notify-send "Spooner Systems" "$1"; fi
}
stopped() {
  echo; echo "The install stopped at line $1. Send that line and the text above it to get help."
  if [ $tty = no ]; then window "The install stopped. Please send this file to get help: $note" || true; fi
}
trap 'stopped $LINENO' ERR

say() { printf '\n\033[36m%s\033[0m\n' "$*"; }

setup_keys() {
  say "Letting the dash press keys (needs sudo)"
  echo "This gives whoever is logged in at this PC access to /dev/uinput, a virtual keyboard."
  echo "Any program you run could then type as you. Remove $rule to undo it."
  sudo install -m 644 "$here/packaging/70-spooner-systems.rules" "$rule"
  echo uinput | sudo tee /etc/modules-load.d/spooner-systems.conf >/dev/null
  sudo modprobe uinput
  sudo udevadm control --reload
  sudo udevadm trigger --subsystem-match=misc --sysname-match=uinput
  sleep 1
  if [ -w /dev/uinput ]; then echo "Ready."; else echo "Log out and in again to finish."; fi
}

while [ $# -gt 0 ]; do case "$1" in
  --app) app="$(readlink -f "${2:?--app needs a folder}")"; shift 2 ;;
  --keys) setup_keys; exit ;;
  --no-keys) keys=no; shift ;;
  --uninstall)
    rm -rf "$dest" "$data/applications/spooner-systems.desktop" "$data/applications/spooner-systems-performance.desktop" "$HOME/.local/bin/spooner-systems"
    echo "Removed. Your app folder is still at: $(cat "$conf/app-folder" 2>/dev/null || echo '(none)')"
    if [ -e "$rule" ]; then echo "To undo key presses too: sudo rm $rule /etc/modules-load.d/spooner-systems.conf"; fi
    exit ;;
  *) sed -n '2,7p' "$0"; exit 1 ;;
esac; done
if [ "$(id -u)" = 0 ]; then
  echo "Don't use sudo: run it as yourself, like this:  ./install.sh"
  echo "It asks for your password itself where that is needed. Nothing has been changed."
  if [ $tty = no ]; then window "Please run the installer as yourself, not as administrator." || true; fi
  exit 1
fi

# ---- the port
# (compared as real folders: on Bazzite /home is a link to /var/home)
if [ "$here" != "$(readlink -m "$dest")" ]; then
  say "Installing the port to $dest"
  rm -rf "$dest.new"; mkdir -p "$dest.new"
  cp -a "$here/." "$dest.new/"
  rm -rf "$dest"; mv "$dest.new" "$dest"
fi
if [ ! -x "$dest/runtime/bin/python3" ]; then
  command -v uv >/dev/null || { echo "This is the source, not a release. Install uv (https://docs.astral.sh/uv/) or download a release."; exit 1; }
  uv venv --python 3.13 "$dest/.venv"
  uv pip install --python "$dest/.venv/bin/python" -r "$dest/requirements.txt"
fi

# ---- system libraries
py="$dest/runtime/bin/python3"; [ -x "$py" ] || py="$dest/.venv/bin/python"
export SPOONER_LIBS="$dest/runtime/xlibs"
lack="$("$py" "$dest/selftest.py" --missing)"
if [ -n "$lack" ]; then
  say "Your system is missing: $(echo $lack)"
  . /etc/os-release
  case "$([ -e /run/ostree-booted ] && echo " ostree " || echo " $ID ${ID_LIKE:-} ")" in
    *" ostree "*) cmd="sudo rpm-ostree install --idempotent --allow-inactive --apply-live $(tr '\n' ' ' < "$dest/packaging/deps-rhel.txt")" ;;   # Bazzite and the like
    *" arch "*|*" cachyos "*) cmd="sudo pacman -S --needed $(tr '\n' ' ' < "$dest/packaging/deps-arch.txt")" ;;
    *" rhel "*|*" fedora "*|*" centos "*) cmd="sudo dnf install -y --setopt=strict=0 $(tr '\n' ' ' < "$dest/packaging/deps-rhel.txt")" ;;
    *" debian "*|*" ubuntu "*) # (names changed between Ubuntu versions: only the ones this one has)
      cmd="sudo apt-get install -y $(while read -r p; do for n in "$p" "${p%t64}"; do if apt-cache show "$n" >/dev/null 2>&1; then echo "$n"; break; fi; done; done < "$dest/packaging/deps-ubuntu.txt" | tr '\n' ' ')" ;;
    *) echo "Install those with your package manager, then run this again."; exit 1 ;;
  esac
  echo "This would install them: $cmd"
  if [ $tty = no ]; then window "Some system libraries are missing. Please open a terminal in this folder and run: ./install.sh" || true; exit 1; fi
  [ -n "${SPOONER_YES:-}" ] && a=y || read -rp "Run it now? [Y/n] " a </dev/tty
  case "$a" in [nN]*) exit 1 ;; *) $cmd ;; esac
  lack="$("$py" "$dest/selftest.py" --missing)"
  [ -z "$lack" ] || { echo "Still missing: $(echo $lack)"; exit 1; }
fi

# ---- menu entry and command
mkdir -p "$HOME/.local/bin" "$data/applications"
ln -sfn "$dest/spooner-systems" "$HOME/.local/bin/spooner-systems"
"$py" - "$dest" <<'P'
import sys
sys.path.insert(0, sys.argv[1])
sys.dont_write_bytecode = True
import shortcut
shortcut.make(sys.argv[1])
P

# ---- Spooner Systems itself: a folder you name here, else the first start fetches it (setup_app.py)
mkdir -p "$conf"
if [ -n "$app" ]; then
  [ -f "$app/app/index.html" ] || { echo "$app isn't a Spooner Systems folder."; exit 1; }
  echo "$app" > "$conf/app-folder"
fi

if [ "$keys" = ask ] && [ ! -w /dev/uinput ]; then
  say "Can the dash press your keybinds in the game?"
  echo "On Wayland this needs one setup step with sudo. Skip it and everything else still works."
  read -rp "Set it up now? [y/N] " a </dev/tty || a=n
  case "$a" in [yY]*) setup_keys ;; *) echo "Later: $dest/install.sh --keys" ;; esac
fi
say "Done. Start Spooner Systems from your app menu, or run: $dest/spooner-systems"
[ -f "$(cat "$conf/app-folder" 2>/dev/null)/app/index.html" ] || echo "The first start downloads the app itself (about 940 MB), or takes a folder you already have."
if [ $tty = no ]; then                          # show them something: the app, or its first-start window
  setsid "$dest/spooner-systems" >/dev/null 2>&1 < /dev/null &
fi
