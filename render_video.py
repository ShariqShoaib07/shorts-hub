import json, math, subprocess, argparse, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from mascot import load_envelope, draw_mascot
from viz import draw_viz

W, H, FPS = 1080, 1920, 30
ACCENT = (255, 214, 10)
WHITE = (255, 255, 255)
DARK = (25, 25, 40)

# (top colour, bottom colour) - one palette per scene, cycles if more scenes
PALETTES = [
    ((20, 24, 70), (95, 45, 170)),
    ((10, 50, 80), (20, 140, 150)),
    ((70, 20, 55), (180, 55, 95)),
    ((20, 50, 40), (45, 150, 95)),
    ((55, 35, 15), (190, 105, 35)),
    ((25, 25, 60), (60, 90, 190)),
]

FONT_CANDIDATES = [
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/verdanab.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]

_font_cache = {}
def font(size):
    if size in _font_cache:
        return _font_cache[size]
    for p in FONT_CANDIDATES:
        if Path(p).exists():
            _font_cache[size] = ImageFont.truetype(p, size)
            return _font_cache[size]
    _font_cache[size] = ImageFont.load_default()
    return _font_cache[size]

def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3

def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

def make_gradient(top, bottom, height):
    t = np.linspace(0, 1, height)[:, None, None]
    col = np.array(top)[None, None, :] * (1 - t) + np.array(bottom)[None, None, :] * t
    return np.ascontiguousarray(np.repeat(col, W, axis=1).astype(np.uint8))

def wrap(draw, text, fnt, maxw):
    lines, cur = [], ""
    for w in str(text).split():
        test = (cur + " " + w).strip()
        if draw.textlength(test, font=fnt) <= maxw:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines

def centered_block(draw, text, size, cy, color, maxw=900, offset=0, stroke=0, line_gap=1.18):
    """Draw wrapped, centred text whose vertical centre is cy."""
    fnt = font(size)
    lines = wrap(draw, text, fnt, maxw)
    lh = int(size * line_gap)
    y = cy - lh * len(lines) / 2 + offset
    for ln in lines:
        draw.text((W / 2, y + lh / 2), ln, font=fnt, fill=color, anchor="mm",
                  stroke_width=stroke, stroke_fill=(0, 0, 0))
        y += lh

def make_chunks(words, draw, fnt, maxw=900):
    chunks, cur = [], []
    def width(ws):
        return draw.textlength(" ".join(w["word"] for w in ws), font=fnt)
    for w in words:
        if cur and (width(cur + [w]) > maxw or len(cur) >= 3):
            chunks.append(cur)
            cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    out = []
    for i, c in enumerate(chunks):
        start = c[0]["start"]
        end = chunks[i + 1][0]["start"] if i + 1 < len(chunks) else c[-1]["end"] + 0.5
        out.append({"words": c, "start": start, "end": end})
    return out

def draw_caption(draw, chunks, t, cy=1140):
    fnt = font(84)
    chunk = None
    for c in chunks:
        if c["start"] <= t < c["end"]:
            chunk = c
            break
    if not chunk:
        return
    ws = chunk["words"]
    space = draw.textlength(" ", font=fnt)
    widths = [draw.textlength(w["word"], font=fnt) for w in ws]
    total = sum(widths) + space * (len(ws) - 1)
    x = W / 2 - total / 2
    active = 0
    for i, w in enumerate(ws):
        if w["start"] <= t:
            active = i
    for i, w in enumerate(ws):
        col = ACCENT if i == active else WHITE
        draw.text((x, cy), w["word"], font=fnt, fill=col, anchor="lm",
                  stroke_width=9, stroke_fill=(0, 0, 0))
        x += widths[i] + space

def draw_scene(draw, scene, lt, dur, bg):
    kind = scene.get("type", "text")
    e = ease(lt / 0.35)
    slide = (1 - e) * 70
    fade = lambda c: lerp(bg, c, e)

    if kind == "hook":
        centered_block(draw, scene.get("text", ""), 128, 640, fade(WHITE), offset=slide, stroke=6)
    elif kind == "takeaway":
        draw.text((W / 2, 330 + slide), "KEY IDEA", font=font(56), fill=fade(WHITE), anchor="mm")
        centered_block(draw, scene.get("text", ""), 112, 640, fade(ACCENT), offset=slide, stroke=5)
    elif kind == "diagram":
        nodes = [str(n) for n in scene.get("nodes", [])][:4]
        title = scene.get("text", "")
        top, bottom = 330, 1020
        if title:
            centered_block(draw, title, 66, 250, fade(ACCENT), offset=slide)
            top = 400
        bh, gap = 130, 50
        total = len(nodes) * bh + (len(nodes) - 1) * gap
        y0 = top + (bottom - top - total) / 2
        step = 0.55
        for i, label in enumerate(nodes):
            ne = ease((lt - 0.3 - i * step) / 0.3)
            if ne <= 0:
                continue
            y = y0 + i * (bh + gap) + (1 - ne) * 50
            draw.rounded_rectangle([90, y, W - 90, y + bh], radius=36, fill=lerp(bg, WHITE, ne))
            fnt = font(54)
            lines = wrap(draw, label, fnt, W - 260)[:2]
            if len(lines) == 2:
                fnt = font(44)
                lines = wrap(draw, label, fnt, W - 260)[:2]
            ly = y + bh / 2 - (len(lines) - 1) * 26
            for ln in lines:
                draw.text((W / 2, ly), ln, font=fnt, fill=lerp(bg, DARK, ne), anchor="mm")
                ly += 52
            if i < len(nodes) - 1 and ne > 0.9:
                cx, ay = W / 2, y + bh + 6
                draw.polygon([(cx - 22, ay), (cx + 22, ay), (cx, ay + 36)], fill=ACCENT)
    elif kind == "recap":
        draw.text((W / 2, 400 + slide), "PREVIOUSLY", font=font(58), fill=fade(ACCENT), anchor="mm")
        centered_block(draw, scene.get("text", ""), 100, 640, fade(WHITE), offset=slide, stroke=5)
    elif kind == "next":
        draw.text((W / 2, 400 + slide), "NEXT LESSON", font=font(58), fill=fade(WHITE), anchor="mm")
        centered_block(draw, scene.get("text", ""), 100, 640, fade(ACCENT), offset=slide, stroke=5)
    elif kind == "viz":
        if scene.get("text"):
            centered_block(draw, scene["text"], 62, 250, fade(ACCENT), offset=slide)
        box = (60, 330, W - 60, 1030)
        draw.rounded_rectangle(list(box), radius=40, fill=lerp(bg, lerp(bg, (8, 10, 28), 0.6), e),
                               outline=lerp(bg, (120, 130, 200), e), width=4)
        draw_viz(draw, scene.get("template", ""), scene.get("params", {}), lt, dur, box, font)
    else:  # "text"
        draw.rounded_rectangle([W / 2 - 70, 380 + slide, W / 2 + 70, 392 + slide], radius=6, fill=fade(ACCENT))
        centered_block(draw, scene.get("text", ""), 110, 660, fade(WHITE), offset=slide, stroke=5)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("topic")
    ap.add_argument("--seconds", type=float, default=0, help="render only the first N seconds (quick test)")
    args = ap.parse_args()

    folder = Path("output") / args.topic
    script = json.loads((folder / "script.json").read_text(encoding="utf-8"))
    timing = json.loads((folder / "timing.json").read_text(encoding="utf-8"))
    words = json.loads((folder / "words.json").read_text(encoding="utf-8"))
    scenes = script["scenes"]

    total = timing[-1]["end"]
    if args.seconds:
        total = min(total, args.seconds)
    n_frames = int(math.ceil(total * FPS))
    grad_h = int(H * 1.25)
    grads = [make_gradient(*PALETTES[i % len(PALETTES)], grad_h) for i in range(len(scenes))]
    bgs = [lerp(*PALETTES[i % len(PALETTES)], 0.5) for i in range(len(scenes))]

    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    chunks = make_chunks(words, probe, font(84))
    env = load_envelope(folder / "narration.wav", FPS, n_frames)

    out_path = folder / ("preview.mp4" if args.seconds else "video.mp4")
    log = open(folder / "ffmpeg_log.txt", "wb")
    cmd = ["ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-i", str(folder / "narration.wav"),
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-t", f"{total:.3f}", "-shortest", str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=log)

    try:
        for f in range(n_frames):
            t = f / FPS
            si = len(timing) - 1
            for i, s in enumerate(timing):
                if s["start"] <= t < s["end"]:
                    si = i
                    break
            s = timing[si]
            lt = t - s["start"]
            off = int((grad_h - H) * (0.5 - 0.5 * math.cos(lt * 0.5)))
            img = Image.fromarray(grads[si][off:off + H])
            d = ImageDraw.Draw(img)
            draw_scene(d, scenes[si], lt, s["end"] - s["start"], bgs[si])
            draw_caption(d, chunks, t)
            draw_mascot(img, t, float(env[f]), s["type"])
            if script.get("series"):
                sr = script["series"]
                d.text((W / 2, 120), f"{sr['name']}  -  Part {sr['part']}", font=font(40),
                       fill=(235, 235, 245), anchor="mm", stroke_width=4, stroke_fill=(0, 0, 0))
            d.rectangle([0, 0, int(W * t / total), 10], fill=ACCENT)
            proc.stdin.write(img.tobytes())
            if f % 60 == 0:
                print(f"  frame {f}/{n_frames}", flush=True)
        proc.stdin.close()
    except BrokenPipeError:
        pass
    proc.wait()
    log.close()
    if proc.returncode != 0:
        print("ffmpeg failed. See", folder / "ffmpeg_log.txt")
        sys.exit(1)
    print("Done:", out_path)

if __name__ == "__main__":
    main()
