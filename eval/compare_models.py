"""Compare models on the SAME lessons, script + fact-check stages only (no voice, no video).

    python eval/compare_models.py                       5 lessons x gemma4:12b and qwen3.5:9b
    python eval/compare_models.py --n 3                 fewer lessons
    python eval/compare_models.py --lessons what_is_a_robot,sense_plan_act
    python eval/compare_models.py --fresh               ignore earlier results and start over

Results are written after EVERY script, so it can be stopped and resumed (finished model+lesson pairs are skipped):
    eval/results/comparison.json   eval/results/comparison.csv   eval/results/summary.md
Scripts are written to eval/runs/<model>/ - your real output/ folder is not touched."""
import argparse, csv, json, os, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
import requests
from config import OLLAMA_URL, MODELS
from eval.summary import summarize, to_markdown
import app_helpers as H
from series_util import load_series

RES = ROOT / "eval" / "results"


def pick_lessons(n):
    pool = []
    sheets = H.all_sheets()
    for _, lessons in load_series():
        for l in lessons:
            s = sheets.get(l["id"])
            if s and H.kind_of(s) == "approved" and len(s.get("facts", [])) >= 3:
                pool.append(l["id"])
    if len(pool) <= n:
        return pool
    return [pool[round(i * (len(pool) - 1) / (n - 1))] for i in range(n)] if n > 1 else pool[:1]


def installed():
    try:
        return [m["name"] for m in requests.get(OLLAMA_URL + "/api/tags", timeout=3).json().get("models", [])]
    except Exception:
        return None


def unload(model):
    try:
        requests.post(OLLAMA_URL + "/api/generate", json={"model": model, "keep_alive": 0}, timeout=30)
    except Exception:
        pass


def save(rows, lessons):
    RES.mkdir(parents=True, exist_ok=True)
    (RES / "comparison.json").write_text(json.dumps({"updated": time.strftime("%Y-%m-%d %H:%M:%S"), "lessons": lessons, "rows": rows},
                                                   indent=2, ensure_ascii=False), encoding="utf-8")
    if rows:
        with open(RES / "comparison.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    (RES / "summary.md").write_text(to_markdown(summarize(rows)), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--lessons", default="")
    ap.add_argument("--models", default=",".join(MODELS))
    ap.add_argument("--fresh", action="store_true")
    a = ap.parse_args()
    models = [m.strip() for m in a.models.split(",") if m.strip()]
    lessons = [x.strip() for x in a.lessons.split(",") if x.strip()] or pick_lessons(a.n)
    if not lessons:
        sys.exit("No approved lessons with 3+ facts found in facts/. Approve some lessons first (UI page 2, or: python approve.py).")
    have = installed()
    if have is None:
        sys.exit("Ollama is not running. Start the Ollama app, then run this again.")
    for m in models:
        if m not in have:
            sys.exit(f"Model '{m}' is not installed. Run:  ollama pull {m}")
    print(f"Lessons ({len(lessons)}): {', '.join(lessons)}\nModels: {', '.join(models)}\n")

    old = {} if a.fresh else {(r["model"], r["lesson"]): r for r in json.loads((RES / "comparison.json").read_text(encoding="utf-8"))["rows"]} \
        if (RES / "comparison.json").exists() else {}
    rows = list(old.values())
    for m in models:
        tag = re.sub(r"[^A-Za-z0-9]+", "_", m)
        for i, lid in enumerate(lessons, 1):
            if (m, lid) in old:
                print(f"[{m}] {lid}: already done, skipping")
                continue
            outdir = ROOT / "eval" / "runs" / tag
            outdir.mkdir(parents=True, exist_ok=True)
            print(f"[{m}] {i}/{len(lessons)} {lid} ...", flush=True)
            t0 = time.time()
            env = dict(os.environ, SHORTS_MODEL=m, SHORTS_OUTPUT_DIR=str(outdir), PYTHONIOENCODING="utf-8")
            sf = outdir / lid / "script.json"
            sf.unlink(missing_ok=True)
            try:
                p = subprocess.run([sys.executable, "generate_script.py", lid], env=env, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", timeout=1800)
                (outdir / f"{lid}.log").write_text(p.stdout + "\n" + p.stderr, encoding="utf-8")
            except subprocess.TimeoutExpired:
                pass
            row = {"model": m, "lesson": lid, "error": "", "facts_in": 0, "attempts": 0, "first_attempt_ok": False, "passed": False,
                   "parse_failures": 0, "request_failures": 0, "llm_flags": 0, "structure_problems": 0, "final_problems": 0,
                   "words": 0, "seconds": round(time.time() - t0, 1)}
            if sf.exists():
                s = json.loads(sf.read_text(encoding="utf-8"))
                st = s.get("stats", {})
                row.update(facts_in=st.get("facts_in", 0), attempts=s.get("attempts", 0), first_attempt_ok=bool(st.get("first_attempt_ok")),
                           passed=bool(s["fact_check"].get("ok")), parse_failures=st.get("parse_failures", 0),
                           request_failures=st.get("request_failures", 0), llm_flags=st.get("llm_flags", 0),
                           structure_problems=st.get("structure_problems", 0), final_problems=len(s["fact_check"].get("problems", [])),
                           words=s.get("word_count", 0), seconds=s.get("seconds", row["seconds"]))
            else:
                row["error"] = "no script produced (see eval/runs/%s/%s.log)" % (tag, lid)
            rows.append(row)
            save(rows, lessons)
            print(f"    -> {'PASSED' if row['passed'] else 'FLAGGED' if not row['error'] else 'NO SCRIPT'}, {row['attempts']} attempt(s), {row['seconds']}s", flush=True)
        unload(m)
    save(rows, lessons)
    print("\n" + to_markdown(summarize(rows)))
    print(f"\nSaved: {RES / 'comparison.json'}  (+ .csv, summary.md)")


if __name__ == "__main__":
    main()
