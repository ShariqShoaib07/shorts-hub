"""Collect finished videos into posts\\ : one folder per series, numbered in upload order.
   python export_posts.py
posts\\
   Series 1 - Robotics from Zero\\01_what_is_a_robot.mp4 + .txt (title, description, captions)
   Series 2 - Control from Zero\\...
   POSTING_PLAN.md   <- day-by-day order across all series
Series order: edit SERIES_ORDER in series_util.py."""
import json, re, shutil
from pathlib import Path


from series_util import load_series
from postinfo import build_post
series = [(n, [l['id'] for l in ls]) for n, ls in load_series()]

posts = Path("posts")
if posts.exists():
    shutil.rmtree(posts)                      # rebuilt fresh every time
posts.mkdir()
plan, day, snum = ["# Posting plan - one per day, top to bottom\n"], 0, 0

for name, ids in series:
    ready = [i for i in ids if Path(f"output/{i}/script.json").exists() and Path(f"output/{i}/video.mp4").exists()]
    if not ready:
        continue
    snum += 1
    folder = posts / f"Series {snum} - {re.sub(r'[^A-Za-z0-9 &_-]', '', name)}"
    folder.mkdir()
    plan.append(f"\n## Series {snum}: {name}\n")
    for n, lid in enumerate(ready, 1):
        day += 1
        s = json.loads(Path(f"output/{lid}/script.json").read_text(encoding="utf-8"))
        post = build_post(s, lid)
        txt, title = post["text"], post["title"]
        flag = "x" if post["flagged"] else ""
        base = f"{n:02d}_{lid}"
        shutil.copy2(f"output/{lid}/video.mp4", folder / f"{base}.mp4")
        (folder / f"{base}.txt").write_text(txt, encoding="utf-8")
        plan.append(f"- Day {day}: {folder.name}\\{base}.mp4  -  {title}" + ("  (FLAGGED)" if flag else ""))
(posts / "POSTING_PLAN.md").write_text("\n".join(plan) + "\n", encoding="utf-8")
print(f"{day} videos exported in {snum} series. Open posts\\POSTING_PLAN.md for the day-by-day order.")
