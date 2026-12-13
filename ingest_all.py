"""Ingest every new lecture PDF automatically.   python ingest_all.py
Just drop PDFs anywhere inside  lectures\\  (no renaming, no folders needed). The local model reads each new PDF's first slides and decides:
   - which series it belongs to (joins an existing series or starts a new one)
   - its place in the teaching order
Decisions are saved in lectures\\_plan.json - edit that file if you disagree, it is never overwritten.
A folder name, if you use one, is taken as the series name. New fact sheets stay DRAFT until approved."""
import json, re, subprocess, sys
from pathlib import Path
import pymupdf

root = Path("lectures")
plan_file, done_file = root / "_plan.json", root / "_done.txt"
slug = lambda s: re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")
plan = json.loads(plan_file.read_text(encoding="utf-8")) if plan_file.exists() else {}
done = set(done_file.read_text(encoding="utf-8-sig").lower().split("\n")) if done_file.exists() else set()

PROMPT = """You organise lecture slide decks into beginner YouTube Shorts series.
ALREADY PLANNED decks (series | order | file):
__EXISTING__

NEW decks (file | folder hint | slide count | first slides text):
__NEW__

For every NEW deck decide:
- "series": reuse an existing series name if the deck belongs to it; otherwise a short new name like "Linear Algebra from Zero". If a folder hint is given, use it as the series.
- "order": a number giving its position in a sensible beginner teaching order inside its series (foundations first). Use existing orders as anchors; decimals allowed to insert between them. A number in the file name (Lecture 3) is a strong hint.
Return ONLY JSON: {"files": [{"file": "...", "series": "...", "order": 1}]}"""

def first_text(p):
    d = pymupdf.open(p)
    t = " ".join(" ".join(d[i].get_text().split()) for i in range(min(3, len(d))))
    return t[:260], len(d)

def guess_order(name):
    m = re.search(r"\d+", name)
    return float(m.group()) if m else 50.0

pdfs = sorted(root.rglob("*.pdf"), key=lambda p: p.name.lower())
new = [p for p in pdfs if p.name not in plan and p.name.lower() not in done]
if new:
    existing = "\n".join(f"{v['series']} | {v['order']} | {k}" for k, v in plan.items()) or "(none)"
    lines = []
    for p in new:
        txt, n = first_text(p)
        hint = p.parent.name if p.parent != root else "-"
        lines.append(f"{p.name} | {hint} | {n} slides | {txt}")
    got = {}
    try:
        from generate_script import ask, parse_json
        for _ in range(3):
            try:
                res = parse_json(ask(PROMPT.replace("__EXISTING__", existing).replace("__NEW__", "\n".join(lines)), temp=0.2))
                got = {x["file"]: x for x in res["files"]}
                break
            except Exception as e:
                print("Planning attempt failed, retrying:", e)
    except SystemExit:
        raise
    for p in new:
        g = got.get(p.name, {})
        series = (p.parent.name if p.parent != root else None) or str(g.get("series") or "Lessons").strip()
        try:
            order = float(g.get("order"))
        except Exception:
            order = guess_order(p.name)
        plan[p.name] = {"series": series, "order": order}
    plan_file.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    for k in [p.name for p in new]:
        print(f"  {k}  ->  {plan[k]['series']}  (position {plan[k]['order']})")

todo = [p for p in pdfs if p.name.lower() not in done]
print(f"{len(todo)} lecture(s) to ingest: {', '.join(p.name for p in todo) or '-'}")
for p in todo:
    series, order = plan[p.name]["series"], plan[p.name]["order"]
    prefix = f"{slug(series)}_{int(order * 10):04d}_{slug(p.stem)}"      # the number keeps decks in teaching order
    pages = len(pymupdf.open(p))
    mx = max(3, min(8, pages // 6))
    print(f"\n######## {p.name} -> {series} #{order} ({pages} slides, up to {mx} lessons) ########", flush=True)
    r = subprocess.run([sys.executable, "ingest_lecture.py", str(p), prefix, "--series", series, "--max-lessons", str(mx)])
    if r.returncode == 0:
        with open(done_file, "a", encoding="utf-8") as f:
            f.write(p.name.lower() + "\n")
    else:
        print(f"FAILED: {p.name} (will retry next time)")
print("\nDone. Next: python make_review_pack.py")
