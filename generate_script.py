import json, re, sys, argparse, requests
from pathlib import Path
import time
from config import MODEL, OLLAMA_URL, MAX_ATTEMPTS, OUTPUT_DIR
import metrics   # set in .env or the UI; default gemma4:12b

URL = OLLAMA_URL + "/api/chat"
FORMATS = ["analogy", "myth_vs_reality", "beginner_mistake", "quick_explainer"]


def ask(prompt, temp=0.7):
    body = {"model": MODEL, "messages": [{"role": "user", "content": prompt}],
            "stream": False, "think": False, "options": {"temperature": temp}}
    r = requests.post(URL, json=body, timeout=1800)
    if r.status_code == 400 and "think" in r.text.lower():
        body.pop("think")
        r = requests.post(URL, json=body, timeout=1800)
    r.raise_for_status()
    text = r.json()["message"]["content"]
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()


def parse_json(text):
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start:end + 1])


def normalize(script):
    for s in script["scenes"]:
        s["narration"] = str(s.get("narration") or "").strip()
    # drop filler scenes (diagram/text) that came back with no narration; hook/viz/takeaway are kept so the checker reports them
    script["scenes"] = [s for s in script["scenes"]
                        if s["narration"] or s.get("type") not in ("diagram", "text")]
    for s in script["scenes"]:
        if "nodes" in s:
            s["nodes"] = [n["label"] if isinstance(n, dict) else str(n) for n in s["nodes"]]
            if len(s["nodes"]) < 2:
                s["text"] = s["nodes"][0] if s["nodes"] else s.get("text", "")
                s["type"] = "text"
                s.pop("nodes")
    return script


# ---------------- series / curriculum ----------------
def series_context(topic):
    """Finds the topic in its series (all decks of one series are joined in order)."""
    from series_util import load_series
    for name, lessons in load_series():
        ids = [l["id"] for l in lessons]
        if topic not in ids:
            continue
        i = ids.index(topic)
        me, byid = lessons[i], {l["id"]: l for l in lessons}
        if me.get("needs"):
            prereq = byid.get(me["needs"][-1])
        else:
            prereq = lessons[i - 1] if i > 0 else None
        nxt = lessons[i + 1] if i + 1 < len(lessons) else None
        return {"series": name, "part": i + 1, "total": len(lessons), "prereq": prereq, "next": nxt}
    return None


def add_series_scenes(script, ctx):
    """Recap + 'next lesson' scenes are written by code from the curriculum, not by the LLM."""
    if not ctx:
        return script
    scenes = script["scenes"]
    if ctx["prereq"]:
        scenes.insert(1, {"type": "recap", "text": ctx["prereq"]["title"],
                          "narration": "Quick refresher. " + ctx["prereq"]["recap"]})
    if ctx["next"]:
        scenes.append({"type": "next", "text": ctx["next"]["title"],
                       "narration": "Next up: " + ctx["next"]["title"].rstrip(" .!?") + ". Follow, so you don't miss it!"})
    script["series"] = {"name": ctx["series"], "part": ctx["part"], "total": ctx["total"]}
    script["title"] = f"{script.get('title', '')} | {ctx['series']} #{ctx['part']}".strip(" |")
    return script


# ---------------- visuals ----------------
def apply_visuals(script, visuals):
    """Attach the real visuals (from the fact sheet) to the model's 'viz' scenes. Extra viz scenes are dropped."""
    scenes = script["scenes"]
    idxs = [i for i, s in enumerate(scenes) if s.get("type") == "viz"]
    if len(idxs) > len(visuals):
        drop = set(idxs[len(visuals):])
        script["scenes"] = scenes = [s for i, s in enumerate(scenes) if i not in drop]
        idxs = [i for i, s in enumerate(scenes) if s.get("type") == "viz"]
    if len(idxs) < len(visuals):
        return [f"There must be exactly {len(visuals)} scene(s) of type 'viz'; there are {len(idxs)}."]
    for i, v in zip(idxs, visuals):
        s = scenes[i]
        s["template"], s["params"], s["text"] = v["template"], v.get("params", {}), v.get("title", "")
    return []


def structure_problems(script):
    p = []
    scenes = script.get("scenes", [])
    if not 4 <= len(scenes) <= 7:
        p.append(f"There are {len(scenes)} scenes; there must be 4 to 7.")
    if scenes and scenes[0].get("type") != "hook":
        p.append("The first scene must be type 'hook'.")
    if scenes and scenes[-1].get("type") != "takeaway":
        p.append("The last scene must be type 'takeaway'.")
    for i, s in enumerate(scenes, 1):
        t = s.get("type")
        if t not in ("hook", "text", "diagram", "viz", "takeaway"):
            p.append(f"Scene {i} has an invalid type '{t}'.")
        if not str(s.get("narration", "")).strip():
            p.append(f"Scene {i} has empty narration; every scene needs narration.")
        if t in ("hook", "text", "takeaway") and not str(s.get("text", "")).strip():
            p.append(f"Scene {i} ({t}) has empty text; it needs short on-screen text (max 6 words).")
        if t == "diagram" and not 2 <= len(s.get("nodes", [])) <= 4:
            p.append(f"Scene {i} (diagram) needs 2 to 4 nodes.")
    return p


SCRIPT_PROMPT = """You write scripts for 30-40 second YouTube Shorts that explain AI/ML/robotics concepts to complete beginners. The tone is a fun, curious friend talking, NOT a textbook.

TOPIC: __TOPIC__
AUDIENCE: __AUDIENCE__
FORMAT: __FORMAT__
FACTS (use ONLY these facts, do not add new technical claims, numbers or names):
__FACTS__
__SERIES__
__VISUALS__
Style rules:
- The first scene is a hook: a surprising, specific claim or question about the TOPIC itself. Its narration and its on-screen text must be about the same thing and name the topic's real subject. Never start with "Ever wonder", "Imagine" or "Did you know".
- Each video must make sense on its own: never refer to other videos or to what the viewer "just saw".
- Talk directly to the viewer ("you"). Use contractions ("it's", "don't").
- Very short sentences. Use "?", "!" and "..." for rhythm. Add a small joke or surprise somewhere.
- Say "Here's the weird part..." or similar once to create a turn.
- The last scene is a takeaway that ends with a short line that loops back to the hook or leaves a curiosity gap.
- If FORMAT is analogy: every part of the analogy must map onto the facts, and the analogy must stay logically consistent.
- No vague filler such as "perfect steps". Say exactly what the facts say.

Structure rules:
- 4 to 6 scenes in total (viz scenes included). Each scene's narration is 1 or 2 short sentences, 10 to 20 words, never empty.
- EVERY scene MUST have non-empty narration. Hook, text and takeaway scenes MUST also have non-empty "text" (max 6 words, shown big on screen).
- Scene types: "hook", "text", "diagram" (field "nodes": a list of 2-4 plain strings), "viz" (only if VISUAL SCENES are listed above), "takeaway".
- First scene must be "hook", last scene must be "takeaway".
- The description must accurately say what the video explains.

Return ONLY valid JSON in this shape:
{"title": "...", "description": "...", "hashtags": ["#..."], "scenes": [{"type": "hook", "text": "...", "narration": "..."}]}"""

CHECK_PROMPT = """You are a fact checker. Compare the SCRIPT with the FACTS.
Flag ONLY things that contradict the facts, are logically wrong, or add new technical claims not in the facts.
Do NOT flag simple wording, humor or a reasonable analogy that stays consistent with the facts.

FACTS:
__FACTS__

SCRIPT NARRATION:
__NARRATION__

Return ONLY JSON: {"ok": true or false, "problems": ["..."]}"""


def build_prompt(sheet, facts, fmt, ctx, visuals):
    series = ""
    if ctx:
        series = (f"\nSERIES: this is part {ctx['part']} of the beginner series '{ctx['series']}'."
                  + (f" A short recap of the previous lesson ('{ctx['prereq']['title']}') is added automatically "
                     "after the hook, so do NOT recap it yourself." if ctx["prereq"] else "") + "\n")
    vis = ""
    if visuals:
        vis = ("\nVISUAL SCENES: include exactly %d scene(s) of type \"viz\", in this order, each placed right after "
               "the scene that introduces it. A viz scene needs ONLY \"type\" and \"narration\" (the on-screen title, "
               "template and params are added automatically). Write its narration as fun spoken words about what the viewer sees (do NOT copy the description below word for word). Describe ONLY what is listed as seen; do not invent any other motion, objects or events. Do not add extra diagram scenes.\n"
               % len(visuals))
        vis += "\n".join(f"- viz {i}: the viewer sees {v.get('shows', v.get('title', ''))}" for i, v in enumerate(visuals, 1)) + "\n"
    return (SCRIPT_PROMPT.replace("__TOPIC__", sheet["topic"])
            .replace("__AUDIENCE__", sheet.get("audience", "beginners"))
            .replace("__FORMAT__", fmt)
            .replace("__FACTS__", facts)
            .replace("__SERIES__", series)
            .replace("__VISUALS__", vis))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("topic", help="name of file in facts/ without .json")
    ap.add_argument("--format", default="quick_explainer", choices=FORMATS)
    args = ap.parse_args()

    sheet = json.loads(Path(f"facts/{args.topic}.json").read_text(encoding="utf-8"))
    facts = "\n".join(f"- {f}" for f in sheet["facts"])
    visuals = sheet.get("visuals", [])
    ctx = series_context(args.topic)
    base_prompt = build_prompt(sheet, facts, args.format, ctx, visuals)

    feedback, best = "", None
    t0, used = time.time(), 0
    stats = {"parse_failures": 0, "request_failures": 0, "llm_flags": 0, "structure_problems": 0, "first_attempt_ok": False}
    for attempt in range(1, MAX_ATTEMPTS + 1):
        used = attempt
        print(f"--- Attempt {attempt}/{MAX_ATTEMPTS} ---")
        try:
            script = normalize(parse_json(ask(base_prompt + feedback)))
            vis_problems = apply_visuals(script, visuals)
            narration = " ".join(s["narration"] for s in script["scenes"])
            words = len(narration.split())
            check = parse_json(ask(CHECK_PROMPT.replace("__FACTS__", facts)
                                   .replace("__NARRATION__", narration), temp=0.1))
        except requests.exceptions.ConnectionError:
            sys.exit("Ollama is not running. Open the Ollama app from the Start menu, then run this again.")
        except requests.exceptions.HTTPError as e:
            if e.response is not None and e.response.status_code == 404:
                sys.exit(f"Model '{MODEL}' was not found. Run:  ollama pull {MODEL}   (or pick another model in the UI or .env)")
            stats["request_failures"] += 1
            print("Request to Ollama failed, retrying:", e)
            continue
        except Exception as e:
            stats["parse_failures"] += 1
            print("Failed to parse, retrying:", e)
            continue

        problems = list(check.get("problems", []))
        stats["llm_flags"] += len(problems)                       # claims the fact-checker flagged
        n_llm = len(problems)
        problems += structure_problems(script)
        problems += vis_problems
        if not (50 <= words <= 125):
            problems.append(f"Narration is {words} words; each scene should be 1-2 short spoken sentences (target 60-100 words in total).")
        stats["structure_problems"] += len(problems) - n_llm
        check["ok"] = bool(check.get("ok")) and not problems
        check["problems"] = problems
        script["fact_check"], script["word_count"] = check, words
        if best is None or len(problems) <= len(best["fact_check"]["problems"]):
            best = script

        if check.get("ok"):
            stats["first_attempt_ok"] = attempt == 1
            print("Fact check passed.")
            break
        print("Problems:", problems)
        feedback = ("\n\nYour previous attempt had these problems. Fix all of them:\n- "
                    + "\n- ".join(problems))

    secs = round(time.time() - t0, 1)
    if not best:
        metrics.log_event("script", lesson=args.topic, model=MODEL, ok=False, attempts=used, seconds=secs, **stats)
        sys.exit("Could not generate a valid script.")
    best["model"], best["attempts"], best["seconds"] = MODEL, used, secs
    best["stats"] = dict(stats, facts_in=len(sheet["facts"]))
    metrics.log_event("script", lesson=args.topic, model=MODEL, ok=bool(best["fact_check"].get("ok")), attempts=used,
                      seconds=secs, facts_in=len(sheet["facts"]), problems_final=len(best["fact_check"].get("problems", [])), **stats)

    best = add_series_scenes(best, ctx)
    out = Path(OUTPUT_DIR) / args.topic
    out.mkdir(parents=True, exist_ok=True)
    (out / "script.json").write_text(json.dumps(best, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps(best, indent=2, ensure_ascii=False))
    print("\nFINAL STATUS:", "PASSED" if best["fact_check"].get("ok") else "FLAGGED - review manually")


if __name__ == "__main__":
    main()
