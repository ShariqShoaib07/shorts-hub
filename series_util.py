"""Shared helper: loads every curriculum*.json, groups them by series name, keeps natural file order (lecture 2 before lecture 10)."""
import json, re
from pathlib import Path

SERIES_ORDER = ["Robotics from Zero", "Linear Algebra from Zero", "Control and Dynamics", "Robot Kinematics"]   # series listed here are posted first; the rest follow A-Z

def natural(s):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", str(s).lower())]

def load_series():
    """-> [(series name, [lesson dicts in order])]"""
    out = {}
    for f in sorted(Path(".").glob("curriculum*.json"), key=lambda p: natural(p.stem)):
        d = json.loads(f.read_text(encoding="utf-8"))
        lessons = out.setdefault(d.get("series", f.stem), [])
        for l in d.get("lessons", []):
            if l["id"] not in [x["id"] for x in lessons]:
                lessons.append(l)
    names = sorted(out, key=lambda n: (SERIES_ORDER.index(n) if n in SERIES_ORDER else 99, n.lower()))
    return [(n, out[n]) for n in names]
