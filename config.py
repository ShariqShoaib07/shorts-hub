"""Central settings. Values come from environment variables or a .env file (see .env.example). No secrets live in the code."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _load_env():
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env()

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
MODEL = os.environ.get("SHORTS_MODEL", "gemma4:12b")          # the UI / compare tool override this per run
MODELS = ["gemma4:12b", "qwen3.5:9b"]                          # shown in the UI drop-down
MAX_ATTEMPTS = int(os.environ.get("SHORTS_MAX_ATTEMPTS", "4"))
HF_TOKEN = os.environ.get("HF_TOKEN", "")                      # optional, only for the hosted-model option
OUTPUT_DIR = os.environ.get("SHORTS_OUTPUT_DIR", "output")             # the model comparison writes elsewhere so real outputs are untouched
