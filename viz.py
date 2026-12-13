import math

ACCENT = (255, 214, 10)
GLOW = (120, 240, 255)
SOFT = (200, 210, 255)
INK = (20, 25, 50)


def _clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))

def _smooth(x):
    x = _clamp(x)
    return x * x * (3 - 2 * x)

def _lerp(a, b, t):
    return a + (b - a) * t

def _arrow(draw, x0, y0, x1, y1, color, width=10, head=28):
    draw.line([x0, y0, x1, y1], fill=color, width=width)
    ang = math.atan2(y1 - y0, x1 - x0)
    p1 = (x1 - head * math.cos(ang - 0.5), y1 - head * math.sin(ang - 0.5))
    p2 = (x1 - head * math.cos(ang + 0.5), y1 - head * math.sin(ang + 0.5))
    draw.polygon([(x1, y1), p1, p2], fill=color)


# ---------- ball rolling down an error curve (gradient descent) ----------
DESCENT_MODES = {
    "good": (0.30, "Just-right steps"),
    "big": (0.93, "Steps too big!"),
    "small": (0.05, "Steps too small..."),
}

def _descent(draw, mode, lt, dur, box, font):
    lr, label = DESCENT_MODES.get(mode, DESCENT_MODES["good"])
    xs = [0.6]
    for _ in range(8):                       # real gradient descent on error = (x-3)^2
        xs.append(xs[-1] - lr * 2 * (xs[-1] - 3))
    x0, y0, x1, y1 = box
    ax0, ax1 = x0 + 70, x1 - 50
    ay0, ay1 = y0 + 170, y1 - 110
    px = lambda x: ax0 + x / 6 * (ax1 - ax0)
    py = lambda y: ay1 - y / 9.2 * (ay1 - ay0)
    f = lambda x: (x - 3) ** 2

    draw.text(((x0 + x1) / 2, y0 + 60), label, font=font(52), fill=ACCENT, anchor="mm")
    draw.text((ax0, y0 + 120), "error", font=font(42), fill=SOFT, anchor="lm")
    draw.text(((ax0 + ax1) / 2, y1 - 50), "model parameter", font=font(42), fill=SOFT, anchor="mm")
    draw.line([(px(i / 60 * 6), py(f(i / 60 * 6))) for i in range(61)], fill=SOFT, width=10, joint="curve")

    n = len(xs) - 1
    p = _clamp((lt - 0.4) / max(dur - 0.9, 0.5)) * n
    i = min(int(p), n - 1)
    fr = _smooth(p - i) if p < n else 1.0
    cx = _lerp(xs[i], xs[i + 1], fr)
    for k in range(i + 1):                   # trail of visited spots
        tx, ty = px(xs[k]), py(f(xs[k]))
        draw.ellipse([tx - 9, ty - 9, tx + 9, ty + 9], fill=GLOW)
    bx, by = px(cx), py(f(cx))
    if p < n:                                # arrow = direction of the next step
        d = 1 if xs[i + 1] >= xs[i] else -1
        _arrow(draw, bx, by - 80, bx + d * 120, by - 80, GLOW)
    draw.ellipse([bx - 32, by - 32, bx + 32, by + 32], fill=ACCENT, outline=INK, width=6)


# ---------- layers of neurons with signals flowing through ----------
def _network(draw, layers, lt, dur, box, font):
    try:
        layers = [max(1, min(6, int(n))) for n in layers][:5]
    except Exception:
        layers = [3, 4, 2]
    if len(layers) < 2:
        layers = [3, 4, 2]
    x0, y0, x1, y1 = box
    ax0, ax1 = x0 + 110, x1 - 110
    ay0, ay1 = y0 + 110, y1 - 170
    nl = len(layers)
    pos = []
    for li, n in enumerate(layers):
        xx = _lerp(ax0, ax1, li / (nl - 1))
        gap = min(120, (ay1 - ay0) / max(n, 1))
        pos.append([(xx, (ay0 + ay1) / 2 + (k - (n - 1) / 2) * gap) for k in range(n)])

    for li in range(nl - 1):
        for a in pos[li]:
            for b in pos[li + 1]:
                draw.line([a, b], fill=(80, 92, 150), width=3)

    prog = _clamp((lt - 0.4) / max(dur - 0.9, 0.8)) * (nl - 1)
    for li in range(nl - 1):
        ph = prog - li
        if 0 < ph < 1:
            q = _smooth(ph)
            for a in pos[li]:
                for b in pos[li + 1]:
                    cx, cy = _lerp(a[0], b[0], q), _lerp(a[1], b[1], q)
                    draw.ellipse([cx - 11, cy - 11, cx + 11, cy + 11], fill=GLOW)
    for li, col in enumerate(pos):
        lit = li == 0 or prog >= li
        for cx, cy in col:
            draw.ellipse([cx - 30, cy - 30, cx + 30, cy + 30],
                         fill=ACCENT if lit else (230, 235, 255), outline=INK, width=5)
        name = "Input" if li == 0 else ("Output" if li == nl - 1 else "Hidden")
        draw.text((col[0][0], y1 - 60), name, font=font(40), fill=SOFT, anchor="mm")


# ---------- a cycle of steps with a signal travelling around it (Sense -> Plan -> Act) ----------
def _wrap(draw, text, fnt, maxw):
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

def _loop(draw, nodes, lt, dur, box, font):
    nodes = [str(n) for n in (nodes or ["Sense", "Plan", "Act"])][:4]
    if len(nodes) < 3:
        nodes = ["Sense", "Plan", "Act"]
    n = len(nodes)
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2 - 10
    rx, ry = 300, 235
    angles = [-90, 30, 150] if n == 3 else [-90, 0, 90, 180]
    pts = [(cx + rx * math.cos(math.radians(a)), cy + ry * math.sin(math.radians(a))) for a in angles]

    for i in range(n):                                   # arrows between steps
        a, b = pts[i], pts[(i + 1) % n]
        draw.line([a, b], fill=(110, 125, 200), width=6)
        _arrow(draw, _lerp(a[0], b[0], 0.50), _lerp(a[1], b[1], 0.50),
               _lerp(a[0], b[0], 0.64), _lerp(a[1], b[1], 0.64), (110, 125, 200), width=6, head=26)

    p = max(0.0, (lt - 0.4) / 1.15)                      # 1.15 s per step, loops while the scene lasts
    seg = int(p) % n
    fr = _smooth(p - int(p))
    active = (seg + 1) % n if fr > 0.85 else seg
    for i, (px_, py_) in enumerate(pts):
        w, h = 150, 58
        on = p > 0 and i == active
        draw.rounded_rectangle([px_ - w, py_ - h, px_ + w, py_ + h], radius=30,
                               fill=ACCENT if on else (240, 244, 255), outline=INK, width=5)
        for size in (44, 38, 33, 29, 26):
            fnt = font(size)
            lines = _wrap(draw, nodes[i], fnt, 2 * w - 30)[:2]
            if len(lines) < 2 and all(draw.textlength(l, font=fnt) <= 2 * w - 30 for l in lines):
                break
        ty = py_ - (len(lines) - 1) * 21
        for ln in lines:
            draw.text((px_, ty), ln, font=fnt, fill=INK, anchor="mm")
            ty += 42
    if p > 0 and 0.10 < (p - int(p)) < 0.90:             # the travelling signal
        a, b = pts[seg], pts[(seg + 1) % n]
        dx, dy = _lerp(a[0], b[0], fr), _lerp(a[1], b[1], fr)
        draw.ellipse([dx - 16, dy - 16, dx + 16, dy + 16], fill=GLOW, outline=INK, width=4)


# ---------- events appearing one by one down a vertical timeline ----------
def _timeline(draw, events, lt, dur, box, font):
    evs = []
    for e in (events or [])[:5]:
        if isinstance(e, dict):
            evs.append((str(e.get("when", "")), str(e.get("what", ""))))
        else:
            evs.append((str(e[0]), str(e[1])))
    if not evs:
        return
    x0, y0, x1, y1 = box
    n = len(evs)
    lx = x0 + 300
    top, bottom = y0 + 100, y1 - 90
    ys = [top + (bottom - top) * (i / max(n - 1, 1)) for i in range(n)]
    step = max(0.5, (dur - 1.4) / n)
    shown = [lt >= 0.4 + i * step for i in range(n)]
    last = max([i for i in range(n) if shown[i]], default=-1)
    draw.line([(lx, top), (lx, bottom)], fill=(60, 70, 120), width=8)
    if last >= 0:
        draw.line([(lx, top), (lx, ys[last])], fill=SOFT, width=8)
    for i, (when, what) in enumerate(evs):
        if not shown[i]:
            continue
        e = _smooth((lt - (0.4 + i * step)) / 0.35)
        off = (1 - e) * 40
        y = ys[i]
        draw.ellipse([lx - 20, y - 20, lx + 20, y + 20], fill=ACCENT, outline=INK, width=5)
        draw.text((lx - 40 - off, y), when, font=font(40), fill=ACCENT, anchor="rm")
        fnt = font(38)
        lines = _wrap(draw, what, fnt, x1 - 30 - (lx + 45))[:3]
        ty = y - (len(lines) - 1) * 24
        for ln in lines:
            draw.text((lx + 45 + off, ty), ln, font=fnt, fill=(255, 255, 255), anchor="lm")
            ty += 48


# ---------- step response of a control system (damping, overshoot, settling) ----------
def _step_response(z, t):
    """Unit-step response of a 2nd-order system with natural frequency 1 and damping ratio z."""
    if z <= 0.001:
        return 1 - math.cos(t)
    if z < 0.999:
        wd = math.sqrt(1 - z * z)
        return 1 - math.exp(-z * t) / wd * math.sin(wd * t + math.acos(z))
    if z <= 1.001:
        return 1 - (1 + t) * math.exp(-t)
    r = math.sqrt(z * z - 1)
    s1, s2 = z - r, z + r
    return 1 - (s2 * math.exp(-s1 * t) - s1 * math.exp(-s2 * t)) / (s2 - s1)

def response_label(z):
    if z <= 0.001:
        return "No damping: swings forever"
    if z < 0.999:
        return "Underdamped: overshoots, then settles"
    if z <= 1.001:
        return "Critically damped: fastest, no overshoot"
    return "Overdamped: slow, no overshoot"

def _response(draw, zeta, lt, dur, box, font):
    try:
        z = max(0.0, min(3.0, float(zeta)))
    except Exception:
        z = 0.4
    x0, y0, x1, y1 = box
    ax0, ax1 = x0 + 90, x1 - 50
    ay0, ay1 = y0 + 170, y1 - 120
    T, YMIN, YMAX = 16.0, -0.1, 2.05
    px = lambda t: ax0 + t / T * (ax1 - ax0)
    py = lambda y: ay1 - (y - YMIN) / (YMAX - YMIN) * (ay1 - ay0)

    draw.text(((x0 + x1) / 2, y0 + 60), response_label(z), font=font(44), fill=ACCENT, anchor="mm")
    draw.line([(ax0, ay0 - 10), (ax0, ay1), (ax1, ay1)], fill=(110, 125, 200), width=5)
    draw.text((ax0 + 10, y0 + 120), "output", font=font(38), fill=SOFT, anchor="lm")
    draw.text(((ax0 + ax1) / 2, y1 - 50), "time", font=font(38), fill=SOFT, anchor="mm")
    ty = py(1.0)                                               # dashed target line
    for xx in range(int(ax0), int(ax1), 36):
        draw.line([(xx, ty), (xx + 18, ty)], fill=(255, 255, 255), width=4)
    draw.text((ax1, ty - 28), "target", font=font(36), fill=(255, 255, 255), anchor="rm")

    p = _clamp((lt - 0.4) / max(dur - 0.9, 0.8))
    tmax = p * T
    n = max(2, int(p * 160))
    pts = [(px(T * i / 160), py(_step_response(z, T * i / 160))) for i in range(n + 1)]
    if len(pts) > 1:
        draw.line(pts, fill=GLOW, width=9, joint="curve")
    if z < 0.999 and z > 0.001:                                 # mark the overshoot once the curve reaches its peak
        tp = math.pi / math.sqrt(1 - z * z)
        if tmax >= tp:
            ypk = _step_response(z, tp)
            draw.ellipse([px(tp) - 12, py(ypk) - 12, px(tp) + 12, py(ypk) + 12], fill=ACCENT, outline=INK, width=4)
            draw.text((px(tp) + 26, py(ypk) - 10), "overshoot", font=font(38), fill=ACCENT, anchor="lm")
    cx, cy = pts[-1]
    draw.ellipse([cx - 15, cy - 15, cx + 15, cy + 15], fill=ACCENT, outline=INK, width=4)


def draw_viz(draw, template, params, lt, dur, box, font):
    params = params or {}
    if template == "descent":
        _descent(draw, params.get("mode", "good"), lt, dur, box, font)
    elif template == "network":
        _network(draw, params.get("layers"), lt, dur, box, font)
    elif template == "loop":
        _loop(draw, params.get("nodes"), lt, dur, box, font)
    elif template == "timeline":
        _timeline(draw, params.get("events"), lt, dur, box, font)
    elif template == "response":
        _response(draw, params.get("zeta", 0.4), lt, dur, box, font)
    else:
        draw.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), "(visual: %s)" % template,
                  font=font(48), fill=SOFT, anchor="mm")
