import asyncio, json, subprocess, argparse
from pathlib import Path
import edge_tts

VOICE = "en-US-AndrewMultilingualNeural"
FALLBACK_VOICE = "en-US-AndrewNeural"   # only used if the main voice keeps failing
RATE = "+8%"        # slightly faster pace suits Shorts
SCENE_GAP = 0.3     # seconds of silence after each scene
TIMEOUT = 40        # seconds to wait for one scene before giving up and retrying

def run(cmd):
    subprocess.run(cmd, check=True, capture_output=True)

def duration(path):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True, check=True)
    return float(r.stdout.strip())

async def synth_once(text, path, voice):
    """Save speech to path and return word timings (seconds, relative to this scene)."""
    try:
        comm = edge_tts.Communicate(text, voice, rate=RATE, boundary="WordBoundary")
    except TypeError:  # older edge-tts versions
        comm = edge_tts.Communicate(text, voice, rate=RATE)
    words = []
    with open(path, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 1e7
                words.append({"word": chunk["text"], "start": start,
                              "end": start + chunk["duration"] / 1e7})
    return words

async def synth(text, path):
    """The free voice service sometimes drops a connection: retry with a pause, then fall back."""
    plan = [(VOICE, 0), (VOICE, 2), (VOICE, 5), (FALLBACK_VOICE, 5)]
    last = None
    for n, (voice, wait) in enumerate(plan, 1):
        if wait:
            await asyncio.sleep(wait)
        try:
            words = await asyncio.wait_for(synth_once(text, path, voice), timeout=TIMEOUT)
            if voice != VOICE:
                print(f"  WARNING: main voice failed, used {voice} for this scene")
            return words
        except Exception as e:
            last = e
            print(f"  voice attempt {n}/{len(plan)} failed ({type(e).__name__ or 'timeout'}), retrying...")
    raise last

async def build_scene_audio(scenes, folder):
    wavs, scene_words = [], []
    for i, s in enumerate(scenes, 1):
        print(f"  voice for scene {i}/{len(scenes)}", flush=True)
        mp3 = folder / f"scene_{i:02d}.mp3"
        wav = folder / f"scene_{i:02d}.wav"
        words = await synth(s["narration"], mp3)
        run(["ffmpeg", "-y", "-i", str(mp3), "-ar", "44100", "-ac", "1",
             "-af", f"apad=pad_dur={SCENE_GAP}", str(wav)])
        wavs.append(wav)
        scene_words.append(words)
    return wavs, scene_words

def even_words(text, total):
    """Fallback if the voice gave no word timings: spread words evenly."""
    parts = text.split()
    step = total / max(len(parts), 1)
    return [{"word": w, "start": k * step, "end": (k + 1) * step} for k, w in enumerate(parts)]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("topic")
    args = ap.parse_args()

    folder = Path("output") / args.topic
    script = json.loads((folder / "script.json").read_text(encoding="utf-8"))
    scenes = script["scenes"]

    wavs, scene_words = asyncio.run(build_scene_audio(scenes, folder))

    t, timing, all_words = 0.0, [], []
    for i, w in enumerate(wavs):
        d = duration(w)
        words = scene_words[i] or even_words(scenes[i]["narration"], d - SCENE_GAP)
        for x in words:
            all_words.append({"word": x["word"],
                              "start": round(t + x["start"], 2),
                              "end": round(t + x["end"], 2)})
        timing.append({"scene": i + 1, "type": scenes[i]["type"],
                       "start": round(t, 2), "end": round(t + d, 2)})
        t += d

    listfile = folder / "list.txt"
    listfile.write_text("".join(f"file '{w.resolve().as_posix()}'\n" for w in wavs), encoding="utf-8")
    narration = folder / "narration.wav"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listfile), "-c", "copy", str(narration)])

    (folder / "timing.json").write_text(json.dumps(timing, indent=2), encoding="utf-8")
    (folder / "words.json").write_text(json.dumps(all_words, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Total audio: {t:.1f}s, {len(all_words)} words")
    for x in timing:
        print(x)

if __name__ == "__main__":
    main()
