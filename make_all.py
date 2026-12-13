"""Make every lesson that has no video yet.   python make_all.py            (all series)
                                              python make_all.py control   (only series whose name contains 'control')
                                              python make_all.py --drafts  (also build unreviewed DRAFT lessons)
Skips lessons that already have output\\<id>\\video.mp4. A failed lesson is logged and skipped, the rest continue.
Summary + failures: output\\batch_report.txt"""
import json, subprocess, sys, time
from pathlib import Path

args = [a for a in sys.argv[1:] if not a.startswith("--")]
only = args[0] if args else None
allow_drafts = "--drafts" in sys.argv
from series_util import load_series
todo, drafts = [], []
for name, lessons in load_series():
    if only and only.lower() not in name.lower():
        continue
    for l in lessons:
        if not Path(f"facts/{l['id']}.json").exists():
            continue
        st = json.loads(Path(f"facts/{l['id']}.json").read_text(encoding="utf-8")).get("status", "")
        if st.lower().startswith("rejected") or (st.upper().startswith("DRAFT") and not allow_drafts):
            drafts.append(l["id"]); continue
        if not Path(f"output/{l['id']}/video.mp4").exists() and l["id"] not in todo:
            todo.append(l["id"])
print(f"{len(drafts)} lessons waiting for review (status DRAFT): run approve.py after checking them, or use --drafts")
print(f"{len(todo)} lessons to make: {', '.join(todo) or '-'}")
done, failed = [], []
t0 = time.time()
for i, lid in enumerate(todo, 1):
    print(f"\n######## [{i}/{len(todo)}] {lid} ########", flush=True)
    r = subprocess.run([sys.executable, "make_short.py", lid])
    (done if r.returncode == 0 and Path(f"output/{lid}/video.mp4").exists() else failed).append(lid)
Path("output").mkdir(exist_ok=True)
rep = (f"Finished in {(time.time()-t0)/60:.0f} min.\nMade ({len(done)}): {', '.join(done)}\n"
       f"FAILED ({len(failed)}): {', '.join(failed) or 'none'}\n"
       "Check the 'FLAGGED' ones by reading output\\<id>\\script.json before posting.\n")
Path("output/batch_report.txt").write_text(rep, encoding="utf-8")
print("\n" + rep)
