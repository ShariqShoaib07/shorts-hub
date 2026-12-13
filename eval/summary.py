"""Turns the raw comparison rows into per-model numbers. Used by compare_models.py, the dashboard and the README table."""
from statistics import mean


def summarize(rows):
    out = []
    for model in sorted({r["model"] for r in rows}):
        rs = [r for r in rows if r["model"] == model]
        done = [r for r in rs if not r.get("error")]
        n, nd = len(rs), len(done)
        calls = sum(r["attempts"] for r in done) or 1
        out.append({
            "model": model,
            "lessons": n,
            "facts_in": sum(r["facts_in"] for r in done),
            "scripts_ok": sum(1 for r in done if r["passed"]),
            "pass_rate_%": round(100 * sum(1 for r in done if r["passed"]) / nd, 1) if nd else None,
            "first_try_pass_%": round(100 * sum(1 for r in done if r["first_attempt_ok"]) / nd, 1) if nd else None,
            "flagged_final_%": round(100 * sum(1 for r in done if not r["passed"]) / nd, 1) if nd else None,
            "avg_attempts": round(mean(r["attempts"] for r in done), 2) if nd else None,
            "parse_fail_rate_%": round(100 * sum(r["parse_failures"] for r in done) / calls, 1) if nd else None,
            "factcheck_flags": sum(r["llm_flags"] for r in done),
            "avg_seconds": round(mean(r["seconds"] for r in done), 1) if nd else None,
            "no_script": n - nd,
        })
    return out


def to_markdown(summary):
    if not summary:
        return "_No comparison data yet._"
    cols = list(summary[0].keys())
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(str(r[c]) for c in cols) + " |" for r in summary]
    return "\n".join(lines)
