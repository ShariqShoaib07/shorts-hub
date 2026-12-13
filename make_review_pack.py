"""Build ONE zip with everything that needs a human check:   python make_review_pack.py
-> review_pack.zip  (send this file to Claude). Contains, for every DRAFT lesson: the drafted facts, the slide text, and a picture of each slide
(slides that are images/equations can't be read as text, so the picture is what matters). Claude checks it and sends back corrected fact sheets."""
import json, re, zipfile
from pathlib import Path
import pymupdf

sheets = []
for f in sorted(Path("facts").glob("*.json")):
    d = json.loads(f.read_text(encoding="utf-8"))
    if str(d.get("status", "")).upper().startswith("DRAFT"):
        sheets.append((f, d))
if not sheets:
    raise SystemExit("Nothing to review - no DRAFT fact sheets.")
md, imgs, docs = ["# Review pack\n", "For each lesson: do the drafted facts match the slide pictures? Fix, add or delete facts. Say if a lesson is too advanced for beginners.\n"], [], {}
for f, d in sheets:
    m = re.match(r"^(.*) slides ([\d, ]+)$", str(d.get("source", "")))
    prefix, pages = (m.group(1), [int(x) for x in m.group(2).split(",")]) if m else (None, [])
    md.append(f"\n## {f.stem}  - {d.get('topic')}\nsource: {d.get('source')}\n\n**Drafted facts:**\n" + "\n".join(f"- {x}" for x in d["facts"]) + "\n")
    pdf = Path(f"lectures/{prefix}/source_pdf.txt") if prefix else None
    if pdf and pdf.exists():
        pp = Path(pdf.read_text(encoding="utf-8").strip())
        if pp.exists():
            doc = docs.setdefault(pp, pymupdf.open(pp))
            texts = {x["page"]: x["text"] for x in json.loads(Path(f"lectures/{prefix}/pages.json").read_text(encoding="utf-8"))}
            for n in pages:
                if 1 <= n <= len(doc):
                    name = f"images/{f.stem}_slide{n}.jpg"
                    doc[n - 1].get_pixmap(dpi=60).save(name.replace("/", "_tmp_"), jpg_quality=60)
                    imgs.append((name.replace("/", "_tmp_"), name))
                    md.append(f"\nslide {n} text: {texts.get(n, '')[:400]}\n![slide {n}]({name})\n")
Path("review_pack.md").write_text("\n".join(md), encoding="utf-8")
with zipfile.ZipFile("review_pack.zip", "w", zipfile.ZIP_DEFLATED) as z:
    z.write("review_pack.md")
    for tmp, name in imgs:
        z.write(tmp, name); Path(tmp).unlink()
    for f, _ in sheets:
        z.write(f, f"facts/{f.name}")
Path("review_pack.md").unlink()
print(f"review_pack.zip ready: {len(sheets)} lessons, {len(imgs)} slide pictures. Send it to Claude.")
