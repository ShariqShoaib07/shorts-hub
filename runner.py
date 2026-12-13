"""Runs a pipeline script as a subprocess and yields its output line by line (used by the web UI)."""
import os, subprocess, sys
from config import ROOT


def run_stream(args, model=None, extra_env=None):
    """args: e.g. ['make_short.py', 'sense_plan_act']. Yields output lines; the last item is ('EXIT', returncode)."""
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    if model:
        env["SHORTS_MODEL"] = model
    env.update(extra_env or {})
    p = subprocess.Popen([sys.executable, *args], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace", bufsize=1,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for line in p.stdout:
        yield line.rstrip("\n")
    p.wait()
    yield ("EXIT", p.returncode)
