"""The app menu entries."""
import os

START = "[Desktop Entry]\nType=Application\nName=Spooner Systems\nComment=Star Citizen dashboard (unofficial Linux wrapper)\n" \
        "Exec=%s\nIcon=input-gaming\nCategories=Game;Utility;\nStartupWMClass=spooner-systems\n"
SPEED = "[Desktop Entry]\nType=Application\nName=Spooner Systems Performance\nComment=How smooth the dash is and what it may use (unofficial Linux wrapper)\n" \
        "Exec=%s --performance\nIcon=preferences-system\nCategories=Game;Utility;\n"
FILES = {"spooner-systems.desktop": START, "spooner-systems-performance.desktop": SPEED}


def make(here):
    d = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "applications")
    q = os.path.join(here, "spooner-systems")
    for a, b in (("\\", "\\\\"), ('"', '\\"'), ("$", "\\$"), ("`", "\\`"), ("%", "%%")):
        q = q.replace(a, b)
    os.makedirs(d, exist_ok=True)
    for name, text in FILES.items():
        with open(os.path.join(d, name), "w", encoding="utf-8") as f:
            f.write(text % ('"%s"' % q))
