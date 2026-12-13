import math, wave
import numpy as np
from PIL import Image, ImageDraw

S = 2                 # draw at 2x then shrink, for smooth edges
CW, CH = 420, 400     # final mascot canvas size

BODY = (236, 242, 255)
OUTLINE = (20, 25, 50)
SCREEN = (22, 30, 66)
GLOW = (120, 240, 255)
MOUTH = (255, 140, 165)
ACCENT = (255, 214, 10)
TEAL = (0, 190, 200)


def load_envelope(path, fps, n_frames):
    """Loudness (0..1) of the narration for every video frame -> drives the mouth."""
    with wave.open(str(path), "rb") as w:
        sr, ch = w.getframerate(), w.getnchannels()
        raw = w.readframes(w.getnframes())
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    hop = sr / fps
    env = np.zeros(n_frames, dtype=np.float32)
    for f in range(n_frames):
        seg = a[int(f * hop):int((f + 1) * hop)]
        if len(seg):
            env[f] = math.sqrt(float(np.mean(seg ** 2)))
    ref = np.percentile(env[env > 0], 90) if (env > 0).any() else 1.0
    env = np.clip(env / max(ref, 1e-6), 0, 1)
    env = np.convolve(env, [0.25, 0.5, 0.25], mode="same")
    env[env < 0.08] = 0
    return env


def draw_mascot(img, t, openness, scene_type, y=1270):
    L = Image.new("RGBA", (CW * S, CH * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(L)

    def box(b):
        return [v * S for v in b]

    def rr(b, r, **kw):
        d.rounded_rectangle(box(b), radius=r * S, **kw)

    def circ(cx, cy, r, **kw):
        d.ellipse(box([cx - r, cy - r, cx + r, cy + r]), **kw)

    ow = 6 * S
    # antenna
    d.line(box([210, 42, 210, 80]), fill=OUTLINE, width=8 * S)
    circ(210, 34, 15, fill=ACCENT, outline=OUTLINE, width=ow)
    # body + bow tie
    rr([110, 288, 310, 420], 44, fill=BODY, outline=OUTLINE, width=ow)
    d.polygon(box([210, 318, 172, 296, 172, 340]), fill=ACCENT, outline=OUTLINE)
    d.polygon(box([210, 318, 248, 296, 248, 340]), fill=ACCENT, outline=OUTLINE)
    circ(210, 318, 9, fill=(230, 160, 0), outline=OUTLINE, width=3 * S)
    # ears + head
    circ(52, 178, 20, fill=TEAL, outline=OUTLINE, width=ow)
    circ(368, 178, 20, fill=TEAL, outline=OUTLINE, width=ow)
    rr([60, 76, 360, 284], 64, fill=BODY, outline=OUTLINE, width=ow)
    # screen face
    rr([86, 102, 334, 258], 42, fill=SCREEN)

    blink = (t % 3.4) < 0.13
    happy = scene_type in ("takeaway", "next")
    wide = scene_type == "hook"

    for ex in (155, 265):
        if happy:
            d.arc(box([ex - 24, 148, ex + 24, 190]), 200, 340, fill=GLOW, width=9 * S)
        else:
            ry = 3 if blink else (27 if wide else 22)
            d.ellipse(box([ex - 20, 160 - ry, ex + 20, 160 + ry]), fill=GLOW)
        # teacher glasses
        circ(ex, 160, 38, outline=ACCENT, width=5 * S)
    d.line(box([193, 160, 227, 160]), fill=ACCENT, width=5 * S)
    if wide:
        d.line(box([128, 112, 180, 108]), fill=GLOW, width=6 * S)
        d.line(box([240, 108, 292, 112]), fill=GLOW, width=6 * S)

    # mouth: opens with the loudness of the voice
    if openness < 0.05:
        d.arc(box([182, 196, 238, 232]), 20, 160, fill=MOUTH, width=6 * S)
    else:
        mh = 10 + 38 * float(openness)
        rr([210 - 34, 222 - mh / 2, 210 + 34, 222 + mh / 2], min(mh / 2, 22), fill=MOUTH)

    small = L.resize((CW, CH), Image.LANCZOS)
    bob = int(6 * math.sin(t * 3.5))
    img.paste(small, (int(img.width / 2 - CW / 2), y + bob), small)
