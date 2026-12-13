"""Helpers for the Streamlit UI: read/write fact sheets, curricula, slide images, status."""
import json, re
from pathlib import Path

import pymupdf
import requests

from config import ROOT, OLLAMA_URL
import metrics
from series_util import load_series


def kind_of(sheet):
    s = str(sheet.get("status", "")).lower()
    if s.startswith("draft"):
        return "draft"
    if s.startswith("rejected"):
        return "rejected"
    return "approved"


def all_sheets():
    out = {}
    for f in sorted((ROOT / "facts").glob("*.json")):
        try:
            out[f.stem] = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
    return out


def save_sheet(lid, data):
    (ROOT / "facts" / f"{lid}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def series_of(lid):
    for name, lessons in load_series():
        if lid in [l["id"] for l in lessons]:
            return name
    return "-"


def ollama_models():
    try:
        r = requests.get(OLLAMA_URL + "/api/tags", timeout=2)
        return [m["name"] for m in r.json().get("models", [])]
    except Exception:
        return None            # None = Ollama not reachable


def source_pages(sheet):
    """-> (pdf path or None, [page numbers]) for the slides a fact sheet was drafted from."""
    m = re.match(r"^(.*?) slides ([\d, ]+)", str(sheet.get("source", "")))
    if not m:
        return None, []
    pages = [int(x) for x in re.findall(r"\d+", m.group(2))]
    sp = ROOT / "lectures" / m.group(1).strip() / "source_pdf.txt"
    if sp.exists():
        pdf = Path(sp.read_text(encoding="utf-8").strip())
        if pdf.exists():
            return pdf, pages
    return None, pages


def slide_png(pdf, page, dpi=80):
    doc = pymupdf.open(pdf)
    if 1 <= page <= len(doc):
        return doc[page - 1].get_pixmap(dpi=dpi).tobytes("png")
    return None


def review(lid, new_facts, decision):
    """decision: 'approved' | 'rejected'. Saves the sheet and logs what the human changed (used by the evaluation)."""
    sheet = json.loads((ROOT / "facts" / f"{lid}.json").read_text(encoding="utf-8"))
    draft = sheet.get("draft_facts") or list(sheet.get("facts", []))
    sheet["draft_facts"] = draft
    new_facts = [f.strip() for f in new_facts if f.strip()]
    kept, added, removed = set(new_facts) & set(draft), set(new_facts) - set(draft), set(draft) - set(new_facts)
    metrics.log_event("review", lesson=lid, decision=decision, drafted=len(draft), final=len(new_facts),
                      kept=len(kept), edited_or_added=len(added), removed=len(removed),
                      model=sheet.get("model", "unknown"))
    if decision == "approved":
        sheet["facts"], sheet["status"] = new_facts, "reviewed (human, via UI)"
        save_sheet(lid, sheet)
    else:
        sheet["status"] = "rejected (human, via UI)"
        save_sheet(lid, sheet)
        for cf in ROOT.glob("curriculum*.json"):          # so 'Next up' never points at a rejected lesson
            d = json.loads(cf.read_text(encoding="utf-8"))
            n = len(d["lessons"])
            d["lessons"] = [l for l in d["lessons"] if l["id"] != lid]
            for l in d["lessons"]:
                l["needs"] = [x for x in l.get("needs", []) if x != lid]
            if len(d["lessons"]) != n:
                cf.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")


def lesson_files(lid):
    o = ROOT / "output" / lid
    return {"script": o / "script.json", "video": o / "video.mp4"}
