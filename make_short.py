"""One command for the whole pipeline:   python make_short.py sense_plan_act
Starts Ollama if needed, then script -> voice -> video. Stops at the first failure and never reuses old files."""
import argparse, subprocess, sys, time, json
import metrics
from pathlib import Path
import requests

from config import OLLAMA_URL as OLLAMA
OLD_FILES = ["script.json", "timing.json", "words.json", "narration.wav", "video.mp4"]


def ollama_up():
    try:
        return requests.get(OLLAMA, timeout=2).status_code == 200
    except Exception:
        return False


def ensure_ollama():
    if ollama_up():
        return True
    print("Ollama is not running - trying to start it...", flush=True)
    try:
        subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except FileNotFoundError:
        return False
    for _ in range(30):
        time.sleep(2)
        if ollama_up():
            print("Ollama started.")
            return True
    return False


def step(name, cmd):
    print(f"\n=== {name} ===", flush=True)
    t = time.time()
    rc = subprocess.run(cmd).returncode
    metrics.log_event("stage", lesson=cmd[2] if len(cmd) > 2 else "", stage=name, seconds=round(time.time() - t, 1), ok=rc == 0)
    if rc != 0:
        sys.exit(f"\nSTOPPED: the '{name}' step failed. Nothing after it was run.")
    print(f"--- {name} finished in {time.time() - t:.0f}s")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("topic")
    ap.add_argument("--format", default="quick_explainer")
    args = ap.parse_args()

    sheet_file = Path("facts") / f"{args.topic}.json"
    if sheet_file.exists() and str(json.loads(sheet_file.read_text(encoding="utf-8")).get("status", "")).lower().startswith("rejected"):
        sys.exit(f"'{args.topic}' was rejected in the fact review - not building it.")
    folder = Path("output") / args.topic
    folder.mkdir(parents=True, exist_ok=True)
    for f in OLD_FILES:                      # never build on leftovers from an earlier run
        (folder / f).unlink(missing_ok=True)

    if not ensure_ollama():
        sys.exit("Ollama is not running and could not be started. Open the Ollama app from the Start menu, then run this again.")

    py = sys.executable
    step("script", [py, "generate_script.py", args.topic, "--format", args.format])
    try:
        ok = json.loads((folder / "script.json").read_text(encoding="utf-8"))["fact_check"]["ok"]
    except Exception:
        ok = False
    if not ok:
        print("\nWARNING: the script was FLAGGED. Read it carefully before you upload.")
    step("voice", [py, "make_voice.py", args.topic])
    step("video", [py, "render_video.py", args.topic])
    print(f"\nDONE: {folder / 'video.mp4'}")


if __name__ == "__main__":
    main()
