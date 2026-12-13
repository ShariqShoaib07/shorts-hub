"""Tiny append-only event log used for the evaluation. One JSON object per line in logs/metrics.jsonl.
Logging must never break the pipeline, so every function swallows its own errors."""
import json, os, time
from pathlib import Path

LOG = Path(os.environ.get("SHORTS_LOG_DIR", "logs")) / "metrics.jsonl"


def log_event(kind, **fields):
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "kind": kind, **fields}
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def read_events(kind=None):
    out = []
    try:
        for line in LOG.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except Exception:
                continue
            if kind is None or r.get("kind") == kind:
                out.append(r)
    except Exception:
        pass
    return out
