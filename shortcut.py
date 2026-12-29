"""The app menu entry."""
import os


def make(here):
    d = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "applications")
    q = os.path.join(here, "spooner-systems")
    for a, b in (("\\", "\\\\"), ('"', '\\"'), ("$", "\\$"), ("`", "\\`"), ("%", "%%")):
        q = q.replace(a, b)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "spooner-systems.desktop"), "w", encoding="utf-8") as f:
        f.write('[Desktop Entry]\nType=Application\nName=Spooner Systems\nComment=Star Citizen dashboard (unofficial Linux port)\n'
                'Exec="%s"\nIcon=input-gaming\nCategories=Game;Utility;\nStartupWMClass=spooner-systems\n' % q)
