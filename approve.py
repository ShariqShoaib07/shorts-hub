"""Mark fact sheets as reviewed so make_all.py will build them.
   python approve.py              approve every DRAFT sheet
   python approve.py ctrl1 ...    only lessons whose id or source contains one of the words"""
import json, sys
from pathlib import Path
words = [w.lower() for w in sys.argv[1:]]
n = 0
for f in Path("facts").glob("*.json"):
    d = json.loads(f.read_text(encoding="utf-8"))
    if not str(d.get("status", "")).upper().startswith("DRAFT"):
        continue
    if words and not any(w in f.stem.lower() or w in str(d.get("source", "")).lower() for w in words):
        continue
    d["status"] = "reviewed"
    f.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8"); n += 1
print(f"{n} fact sheets approved")
