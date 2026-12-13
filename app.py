"""Shorts Factory - local web UI.   streamlit run app.py
Upload a lecture PDF -> review the extracted facts next to the slides -> build the video -> export in upload order.
All heavy work is done by the existing command-line scripts; this UI only calls them and shows their progress."""
import json, re, shutil, time
from pathlib import Path

import pandas as pd
import streamlit as st

import app_helpers as H
import metrics
from config import ROOT, MODELS
from postinfo import build_post
from runner import run_stream
from series_util import load_series

st.set_page_config(page_title="Shorts Factory", page_icon="🎬", layout="wide")

# ------------------------------------------------------------------ sidebar
st.sidebar.title("🎬 Shorts Factory")
installed = H.ollama_models()
if installed is None:
    st.sidebar.error("Ollama is not running. Start the Ollama app.")
else:
    st.sidebar.success(f"Ollama running · {len(installed)} models")
model = st.sidebar.selectbox("Model", MODELS, help="Used for lesson planning, fact drafting and scripts")
if installed is not None and model not in installed:
    st.sidebar.warning(f"`{model}` is not installed. Run: ollama pull {model}")
PAGES = ["1 · Run pipeline", "2 · Fact review", "3 · Scripts & checks", "4 · Video preview", "5 · Evaluation", "6 · Export list"]
page = st.sidebar.radio("Page", PAGES)
sheets = H.all_sheets()
n_draft = sum(H.kind_of(s) == "draft" for s in sheets.values())
st.sidebar.caption(f"{len(sheets)} lessons · {n_draft} waiting for review")


def stream_panel(title, args, stages, extra_env=None):
    """Run a script and show live progress. stages: list of (marker text, label)."""
    ok = False
    with st.status(title, expanded=True) as status:
        bar, log_box = st.progress(0.0), st.empty()
        lines, done = [], 0
        for item in run_stream(args, model=model, extra_env=extra_env):
            if isinstance(item, tuple):
                ok = item[1] == 0
                break
            lines.append(item)
            for i, (marker, label) in enumerate(stages):
                if marker in item and i + 1 > done:
                    done = i + 1
                    status.update(label=f"{title} - {label}")
            m = re.search(r"frame (\d+)/(\d+)", item)
            frac = done / (len(stages) + 1)
            if m:
                frac = (done - 1 + int(m.group(1)) / int(m.group(2))) / (len(stages) + 1)
            bar.progress(min(frac, 0.99))
            log_box.code("\n".join(lines[-14:]), language="text")
        bar.progress(1.0 if ok else 0.0)
        status.update(label=f"{title} - {'done' if ok else 'FAILED'}", state="complete" if ok else "error")
    return ok, lines


# ------------------------------------------------------------------ 1 run
if page == PAGES[0]:
    st.header("1 · Run the pipeline")
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("A. New lecture → draft lessons")
        up = st.file_uploader("Lecture PDF", type=["pdf"])
        series = st.text_input("Series folder (optional)", placeholder="e.g. Control from Zero",
                               help="Leave empty and the local model decides the series and order.")
        if st.button("Extract lessons & draft facts", type="primary", disabled=up is None):
            folder = ROOT / "lectures" / (series.strip() if series.strip() else "")
            folder.mkdir(parents=True, exist_ok=True)
            (folder / up.name).write_bytes(up.getbuffer())
            ok, _ = stream_panel(f"Ingesting {up.name} with {model}", ["ingest_all.py"],
                                 [("######## ", "planning lessons"), ("lessons drafted", "facts drafted"), ("Done.", "finished")])
            if ok:
                st.success("Draft lessons created. Go to **2 · Fact review** - nothing is rendered until you approve them.")
    with c2:
        st.subheader("B. Approved lesson → video")
        todo = [k for k, s in sheets.items() if H.kind_of(s) == "approved"]
        pick = st.selectbox("Approved lesson", todo, format_func=lambda k: f"{k}  ({H.series_of(k)})") if todo else None
        if not todo:
            st.info("No approved lessons yet. Review the drafts first.")
        if st.button("Generate script → voice → video", disabled=pick is None):
            ok, _ = stream_panel(f"Building {pick} with {model}", ["make_short.py", pick],
                                 [("=== script ===", "writing script"), ("=== voice ===", "recording voice"),
                                  ("=== video ===", "rendering video"), ("DONE", "finished")])
            if ok:
                st.success("Built. See **3 · Scripts & checks** and **4 · Video preview**.")
    st.divider()
    st.caption("Drafts are never rendered: only lessons with an approved fact sheet can be built, and the nightly task skips drafts and rejected lessons.")

# ------------------------------------------------------------------ 2 review
elif page == PAGES[1]:
    st.header("2 · Fact review")
    drafts = [k for k, s in sheets.items() if H.kind_of(s) == "draft"]
    if not drafts:
        st.success("Nothing to review. All lessons are approved or rejected.")
    else:
        lid = st.selectbox("Lesson waiting for review", drafts, format_func=lambda k: f"{k} - {sheets[k].get('topic', '')}")
        sh = sheets[lid]
        left, right = st.columns([1, 1])
        with left:
            st.subheader(sh.get("topic", lid))
            st.caption(f"Series: {H.series_of(lid)} · source: {sh.get('source', '?')} · drafted by: {sh.get('model', 'unknown')}")
            facts = list(sh.get("facts", []))
            edited = []
            for i, f in enumerate(facts):
                txt = st.text_area(f"Fact {i + 1}", f, key=f"{lid}_f{i}", height=70)
                edited.append(txt)
            extra = st.text_area("Add a fact (optional)", key=f"{lid}_extra", height=70)
            if extra.strip():
                edited.append(extra.strip())
            st.caption("Clear a box to delete that fact. Check each fact against the slide on the right.")
            b1, b2, _ = st.columns([1, 1, 2])
            if b1.button("✅ Approve", type="primary", key=f"ap_{lid}"):
                H.review(lid, edited, "approved")
                st.success("Approved - this lesson can now be built.")
                time.sleep(0.6)
                st.rerun()
            if b2.button("🚫 Reject", key=f"rj_{lid}"):
                H.review(lid, edited, "rejected")
                st.warning("Rejected - it will never be rendered.")
                time.sleep(0.6)
                st.rerun()
        with right:
            pdf, pages = H.source_pages(sh)
            st.subheader("Source slides")
            if pdf is None:
                st.info("No slide images available for this lesson (older fact sheet). Check the facts against your PDF.")
            for p in pages:
                png = H.slide_png(str(pdf), p) if pdf else None
                if png:
                    st.image(png, caption=f"Slide {p}", width="stretch")

# ------------------------------------------------------------------ 3 scripts
elif page == PAGES[2]:
    st.header("3 · Scripts and fact-check flags")
    have = [k for k in sheets if H.lesson_files(k)["script"].exists()]
    if not have:
        st.info("No scripts yet.")
    else:
        lid = st.selectbox("Lesson", have)
        sc = json.loads(H.lesson_files(lid)["script"].read_text(encoding="utf-8"))
        fc = sc.get("fact_check", {})
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Fact check", "PASSED" if fc.get("ok") else "FLAGGED")
        c2.metric("Words", sc.get("word_count", "?"))
        c3.metric("Attempts", sc.get("attempts", "?"))
        c4.metric("Model", sc.get("model", "?"))
        if fc.get("problems"):
            st.warning("Checker flags:\n\n" + "\n".join(f"- {p}" for p in fc["problems"]))
        st.subheader(sc.get("title", lid))
        st.write(sc.get("description", ""))
        rows = [{"#": i, "type": s.get("type"), "on-screen": s.get("text") or " → ".join(s.get("nodes", [])) or s.get("template", ""),
                 "narration": s.get("narration", "")} for i, s in enumerate(sc.get("scenes", []), 1)]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        with st.expander("Facts this script was allowed to use"):
            st.write("\n".join(f"- {f}" for f in sheets[lid].get("facts", [])))

# ------------------------------------------------------------------ 4 video
elif page == PAGES[3]:
    st.header("4 · Video preview")
    have = [k for k in sheets if H.lesson_files(k)["video"].exists()]
    if not have:
        st.info("No videos built yet.")
    else:
        lid = st.selectbox("Lesson", have)
        files = H.lesson_files(lid)
        sc = json.loads(files["script"].read_text(encoding="utf-8")) if files["script"].exists() else {}
        post = build_post(sc, lid)
        c1, c2 = st.columns([1, 2])
        with c1:
            st.video(str(files["video"]))
            st.download_button("⬇ Download video", files["video"].read_bytes(), file_name=f"{lid}.mp4", mime="video/mp4")
        with c2:
            if post["flagged"]:
                st.warning("This script was FLAGGED by the checker. Read it before posting.")
            st.text_input("YouTube title", post["title"])
            st.text_area("Description", post["description"], height=190)
            st.text_area("Caption for Instagram / TikTok / Facebook", post["caption"], height=80)
            words = " ".join(w.get("word", "") for w in json.loads((files["video"].parent / "words.json").read_text(encoding="utf-8"))) \
                if (files["video"].parent / "words.json").exists() else ""
            with st.expander("Burned-in captions (spoken words)"):
                st.write(words)
            st.download_button("⬇ Download post text", post["text"], file_name=f"{lid}.txt")

# ------------------------------------------------------------------ 5 evaluation
elif page == PAGES[4]:
    from eval.summary import summarize
    st.header("5 · Evaluation")
    t1, t2, t3 = st.tabs(["Model comparison", "Human review of facts", "Pipeline timing"])
    with t1:
        rf = ROOT / "eval" / "results" / "comparison.json"
        data = json.loads(rf.read_text(encoding="utf-8")) if rf.exists() else {"rows": []}
        if not data["rows"]:
            st.info("No data yet. Run:  `python eval/compare_models.py --n 5`  (script + fact-check stages, one row per model and lesson).")
        else:
            rows = data["rows"]
            st.caption(f"{len(data.get('lessons', []))} lessons · updated {data.get('updated', '?')} · script + fact-check stages only, one run per pair")
            summ = pd.DataFrame(summarize(rows))
            st.subheader("Per model")
            st.dataframe(summ, hide_index=True, width="stretch")
            c1, c2 = st.columns(2)
            with c1:
                st.caption("Scripts passing the fact-check and structure checks (%)")
                st.bar_chart(summ.set_index("model")[["pass_rate_%", "first_try_pass_%"]], stack=False)
                st.caption("Average attempts per script (lower is better)")
                st.bar_chart(summ.set_index("model")[["avg_attempts"]])
            with c2:
                st.caption("Average seconds per script (script + fact-check)")
                st.bar_chart(summ.set_index("model")[["avg_seconds"]])
                st.caption("Unparseable JSON responses (% of attempts)")
                st.bar_chart(summ.set_index("model")[["parse_fail_rate_%"]])
            st.subheader("Per lesson")
            df = pd.DataFrame(rows)
            st.dataframe(df, hide_index=True, width="stretch")
            piv = df.pivot_table(index="lesson", columns="model", values="attempts", aggfunc="max")
            st.caption("Attempts needed per lesson (4 = hit the limit)")
            st.bar_chart(piv, stack=False)
    with t2:
        ev = [e for e in metrics.read_events("review")]
        if not ev:
            st.info("No data yet. Approve or reject lessons on the Fact review page.")
        else:
            df = pd.DataFrame(ev)
            tot = df[["drafted", "kept", "edited_or_added", "removed"]].sum()
            c = st.columns(5)
            c[0].metric("Lessons reviewed", len(df))
            c[1].metric("Rejected lessons", int((df["decision"] == "rejected").sum()))
            c[2].metric("Facts drafted", int(tot["drafted"]))
            c[3].metric("Facts kept unchanged", int(tot["kept"]))
            c[4].metric("Removed or edited", int(tot["removed"]))
            by = df.groupby("model")[["drafted", "kept", "edited_or_added", "removed"]].sum()
            st.caption("Facts per drafting model: how many survived human review")
            st.bar_chart(by, stack=False)
            st.dataframe(df, hide_index=True, width="stretch")
    with t3:
        ev = metrics.read_events("stage")
        if not ev:
            st.info("No data yet. Stage times are logged when `make_short.py` builds a lesson.")
        else:
            df = pd.DataFrame(ev)
            g = df.groupby("stage")["seconds"].agg(["count", "mean", "max"]).round(1)
            st.dataframe(g, width="stretch")
            st.bar_chart(g[["mean"]])
        ig = metrics.read_events("ingest")
        if ig:
            st.caption("Lecture ingestion runs")
            st.dataframe(pd.DataFrame(ig), hide_index=True, width="stretch")

# ------------------------------------------------------------------ 6 export
else:
    st.header("6 · Export list (upload order)")
    rows, day = [], 0
    for name, lessons in load_series():
        for n, l in enumerate(lessons, 1):
            f = H.lesson_files(l["id"])
            if f["script"].exists() and f["video"].exists():
                day += 1
                sc = json.loads(f["script"].read_text(encoding="utf-8"))
                rows.append({"day": day, "series": name, "part": n, "lesson": l["id"], "title": build_post(sc, l["id"])["title"],
                             "checker": "FLAGGED" if build_post(sc, l["id"])["flagged"] else "ok"})
    if not rows:
        st.info("No finished videos yet.")
    else:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        if st.button("Build posts/ folder (videos + upload text)", type="primary"):
            ok, _ = stream_panel("Exporting", ["export_posts.py"], [("videos exported", "done")])
            if ok:
                shutil.make_archive(str(ROOT / "posts_export"), "zip", ROOT / "posts")
        z = ROOT / "posts_export.zip"
        if z.exists():
            st.download_button("⬇ Download everything (zip)", z.read_bytes(), file_name="posts.zip")
