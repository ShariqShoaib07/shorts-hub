"""Turn a lecture PDF into draft lessons + fact sheets.

  python ingest_lecture.py lectures\\lec2.pdf lec2 --series "Robotics from Zero"
  python ingest_lecture.py lectures\\lec2.pdf lec2 --dry      (only extract text, no LLM - works without Ollama)

Output:
  lectures/<prefix>/pages.json     text of every slide
  lectures/<prefix>/review.md      lessons + drafted facts NEXT TO the slide text -> read this and fix the facts
  facts/<id>.json                  one fact sheet per lesson (status DRAFT; existing files are never overwritten)
  curriculum_<prefix>.json         lesson order, prerequisites, recaps
"""
import json, re, sys, argparse, time
from pathlib import Path

import pymupdf

PLAN_PROMPT = """You turn lecture slides into a plan of beginner YouTube Shorts lessons.
Below are the slides as 'PAGE n: text'. Create __N__ lessons at most (fewer is fine, 0 if nothing is suitable). Each lesson covers ONE small idea that can be explained in 35 seconds, using 1 to 4 related pages.

Rules:
- Use only pages with real explanatory content. SKIP title pages, resources/references, image-only or nearly empty pages, and pages that only ask questions.
- SKIP pages that are mostly dated statistics, market-size numbers, forecasts or predictions with years, company or vendor claims, or political, religious, military or casualty content.
- Put lessons in a sensible teaching order, simple ideas first. Do not repeat these already planned lessons: __DONE__.
- id: short lowercase_with_underscores. title: plain-English phrase, max 6 words.
- recap: ONE plain sentence (max 22 words) that summarizes the lesson using only facts from its pages.

Return ONLY JSON: {"lessons": [{"id": "...", "title": "...", "pages": [4, 6], "recap": "..."}]}

SLIDES:
__SLIDES__"""

FACTS_PROMPT = """From the slide text below, write 3 to 5 short factual statements for complete beginners.
Rules:
- Every statement must be directly stated in the slides. You may simplify the wording, but NEVER add information, numbers, names or examples that are not there.
- Each statement is under 25 words and stands on its own.
- If the slides contain fewer than 3 clear facts, return fewer.

TOPIC: __TOPIC__
SLIDES:
__SLIDES__

Return ONLY JSON: {"facts": ["..."]}"""


def clean(text):
    text = re.sub(r"[•●▪–—]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def extract(pdf_path):
    doc = pymupdf.open(pdf_path)
    return [{"page": i + 1, "text": clean(p.get_text())} for i, p in enumerate(doc)]


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_") or "lesson"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("prefix", help="short name for this lecture, e.g. lec2")
    ap.add_argument("--series", default="Robotics from Zero")
    ap.add_argument("--dry", action="store_true", help="only extract the slide text")
    ap.add_argument("--pages", default="", help="only use these slides, e.g. 5-40")
    ap.add_argument("--max-lessons", type=int, default=12, help="stop after this many lessons")
    ap.add_argument("--window", type=int, default=12, help="slides sent to the model at once")
    ap.add_argument("--force", action="store_true", help="overwrite curriculum file if it exists")
    args = ap.parse_args()

    t_start = time.time()
    pages = extract(args.pdf)
    out = Path("lectures") / args.prefix
    out.mkdir(parents=True, exist_ok=True)
    (out / "pages.json").write_text(json.dumps(pages, indent=2, ensure_ascii=False), encoding="utf-8")
    (out / "source_pdf.txt").write_text(str(Path(args.pdf).resolve()), encoding="utf-8")
    thin = [p["page"] for p in pages if len(p["text"]) < 30]
    print(f"Extracted {len(pages)} slides. Slides with almost no text (images only): {thin}")
    if args.dry:
        for p in pages:
            print(f"  {p['page']:>2}: {p['text'][:90]}")
        return

    from generate_script import ask, parse_json          # needs Ollama running
    from config import MODEL

    sel = pages
    if args.pages:
        a, _, b = args.pages.partition("-")
        lo, hi = int(a), int(b or a)
        sel = [p for p in pages if lo <= p["page"] <= hi]
    good = [p for p in sel if len(p["text"]) >= 30]
    plan = []
    for i in range(0, len(good), args.window):
        if len(plan) >= args.max_lessons:
            break
        chunk = good[i:i + args.window]
        slides = "\n".join(f"PAGE {p['page']}: {p['text'][:350]}" for p in chunk)
        done = ", ".join(l.get("title", "") for l in plan) or "none"
        got = None
        for attempt in range(3):
            try:
                got = parse_json(ask(PLAN_PROMPT.replace("__SLIDES__", slides).replace("__N__", "3")
                                     .replace("__DONE__", done), temp=0.3))["lessons"]
                break
            except Exception as e:
                print("Plan attempt failed, retrying:", e)
        plan += got or []
        print(f"  slides {chunk[0]['page']}-{chunk[-1]['page']}: {len(got or [])} lessons")
    plan = plan[:args.max_lessons]
    if not plan:
        sys.exit("Could not get a lesson plan from the model.")

    by_page = {p["page"]: p["text"] for p in pages}
    ids, lessons, review = set(), [], [f"# Review: {args.prefix}\n",
        "Check every fact against the slide text under it. Edit the fact sheet in `facts/` if anything is wrong.\n"]
    Path("facts").mkdir(exist_ok=True)
    prev_id = None
    for L in plan:
        lid = slugify(L.get("id") or L.get("title", ""))
        if lid in ids:
            continue
        pgs = [int(x) for x in L.get("pages", []) if int(x) in by_page]
        if not pgs:
            continue
        text = "\n".join(f"[slide {n}] {by_page[n]}" for n in pgs)
        facts = None
        for attempt in range(3):
            try:
                facts = parse_json(ask(FACTS_PROMPT.replace("__TOPIC__", L.get("title", lid))
                                       .replace("__SLIDES__", text), temp=0.2))["facts"]
                facts = [str(f).strip() for f in facts if str(f).strip()]
                break
            except Exception as e:
                print(f"  facts attempt failed for {lid}:", e)
        if not facts:
            print(f"  skipped {lid}: no facts")
            continue
        need = [prev_id] if prev_id else []
        sheet = {"topic": L.get("title", lid), "audience": "complete beginners", "facts": facts, "draft_facts": list(facts),
                 "model": MODEL, "visuals": [],
                 "status": "DRAFT - review against the slides",
                 "source": f"{args.prefix} slides {', '.join(map(str, pgs))}"}
        fp = Path("facts") / f"{lid}.json"
        if fp.exists():
            print(f"  facts/{lid}.json already exists - not overwritten")
        else:
            fp.write_text(json.dumps(sheet, indent=2, ensure_ascii=False), encoding="utf-8")
        lessons.append({"id": lid, "title": sheet["topic"], "needs": need, "recap": str(L.get("recap", "")).strip()})
        ids.add(lid)
        prev_id = lid
        review.append(f"\n## {sheet['topic']}  (`{lid}`, slides {pgs})\n\n**Drafted facts:**\n"
                      + "\n".join(f"- {f}" for f in facts) + "\n\n**Slide text:**\n```\n" + text + "\n```\n"
                      + f"**Recap line:** {L.get('recap', '')}\n")

    cp = Path(f"curriculum_{args.prefix}.json")
    if cp.exists() and not args.force:
        print(f"{cp} already exists - not overwritten (use --force)")
    else:
        cp.write_text(json.dumps({"series": args.series, "lessons": lessons}, indent=2, ensure_ascii=False), encoding="utf-8")
    (out / "review.md").write_text("\n".join(review), encoding="utf-8")
    try:
        import metrics
        metrics.log_event("ingest", pdf=Path(args.pdf).name, prefix=args.prefix, model=MODEL, slides=len(pages), lessons=len(lessons),
                          facts=sum(len(json.loads((Path("facts") / f"{l['id']}.json").read_text(encoding="utf-8"))["facts"]) for l in lessons
                                    if (Path("facts") / f"{l['id']}.json").exists()),
                          seconds=round(time.time() - t_start, 1))
    except Exception:
        pass
    print(f"\n{len(lessons)} lessons drafted. NEXT: open {out / 'review.md'} and check the facts against the slides.")
    for l in lessons:
        print(f"  - {l['id']}: {l['title']}")


if __name__ == "__main__":
    main()
