"""Builds the upload text (YouTube title/description, short caption) from a script.json. Shared by export_posts.py and the web UI."""
import re


def clean_tags(tags):
    out = []
    for t in list(tags) + ["#Shorts"]:
        t = "#" + re.sub(r"[^A-Za-z0-9_]", "", str(t))
        if len(t) > 1 and t.lower() not in [x.lower() for x in out]:
            out.append(t)
    return out


def build_post(script, lesson_id=""):
    tags = clean_tags(script.get("hashtags", []))
    title = script.get("title", lesson_id)
    if len(title) > 100:
        title = title[:97].rstrip(" |") + "..."
    desc = script.get("description", "")
    ser = script.get("series")
    if ser:
        desc += f"\n\nPart {ser['part']} of {ser['total']}: {ser['name']}. Watch in order, each one builds on the last."
    desc += "\n\n" + " ".join(tags)
    caption = f"{script.get('description', '')} {' '.join(tags[:5])}".strip()
    flagged = not script.get("fact_check", {}).get("ok")
    text = (f"=== YOUTUBE ===\nTitle: {title}\n\nDescription:\n{desc}\n\n"
            f"=== INSTAGRAM / TIKTOK / FACEBOOK ===\nCaption: {caption}\n"
            + ("\n!! FLAGGED by the checker - read script.json before posting\n" if flagged else ""))
    return {"title": title, "description": desc, "caption": caption, "tags": tags, "flagged": flagged, "text": text}
