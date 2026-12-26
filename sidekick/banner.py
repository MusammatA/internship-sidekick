"""Animated pixel-art banner: today's real weather + the season + the sidekick in a seasonal outfit.

Weather comes from Open-Meteo (free, no API key). Only a city-level latitude/longitude is sent.
"""
import io, json, math, random, time, urllib.parse, urllib.request
from pathlib import Path

from PIL import Image, ImageDraw

W, H, S = 160, 56, 4          # logical pixels, scaled 4x -> 640x224
FRAMES, MS = 14, 110
GROUND = 48

# WMO weather codes -> scene
def condition(code):
    if code in (95, 96, 99):
        return "storm"
    if code in (71, 73, 75, 77, 85, 86):
        return "snow"
    if code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
        return "rain"
    if code in (45, 48):
        return "fog"
    if code == 3:
        return "overcast"
    if code == 2:
        return "cloudy"
    return "clear"


WORDS = {"overcast": "Overcast", "storm": "Thunderstorms", "snow": "Snow", "rain": "Rain", "fog": "Fog", "cloudy": "Cloudy", "clear": "Clear skies"}


def get_weather(lat, lon, cache_file):
    try:
        c = json.loads(Path(cache_file).read_text())
        if time.time() - c["at"] < 1800:
            return c["w"]
    except Exception:
        pass
    url = (f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
           "&current=temperature_2m,weather_code,is_day&temperature_unit=fahrenheit&timezone=auto")
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            cur = json.load(r)["current"]
        w = {"temp": round(cur["temperature_2m"]), "cond": condition(cur["weather_code"]), "day": bool(cur["is_day"])}
    except Exception:
        w = {"temp": None, "cond": "clear", "day": True}
    Path(cache_file).write_text(json.dumps({"at": time.time(), "w": w}))
    return w


def geocode(city):
    """'Chicago' -> (lat, lon, 'Chicago, Illinois'). Uses Open-Meteo's free geocoder."""
    url = "https://geocoding-api.open-meteo.com/v1/search?count=1&name=" + urllib.parse.quote(city)
    with urllib.request.urlopen(url, timeout=15) as r:
        res = (json.load(r).get("results") or [None])[0]
    if not res:
        raise ValueError(f"could not find a place called {city!r}")
    label = ", ".join(x for x in (res.get("name"), res.get("admin1")) if x)
    return round(res["latitude"], 2), round(res["longitude"], 2), label


def season_for(month, southern=False):
    if southern:
        month = (month + 5) % 12 + 1
    return {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
            6: "summer", 7: "summer", 8: "summer"}.get(month, "fall")


_SPRITES = None


def sprite(season, mood, f):
    """One frame of the sidekick from sprite.json (a 32x32 grid of palette letters)."""
    global _SPRITES
    if _SPRITES is None:
        _SPRITES = json.loads((Path(__file__).with_name("sprite.json")).read_text())
    frames = _SPRITES["frames"].get(f"{season}/{mood}") or _SPRITES["frames"][f"{season}/idle"]
    if mood == "working":
        g = frames[f % min(2, len(frames))]
    else:
        g = frames[-1] if (f == FRAMES - 1 and len(frames) > 1) else frames[0]
    return {"grid": g, "palette": _SPRITES["palette"], "outline": _SPRITES["outline"]}


def _hex(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


SKY = {  # (top, bottom) colors
    ("clear", True): ("#4aa3f0", "#bfe3ff"), ("cloudy", True): ("#8fa6bb", "#d5dee6"),
    ("rain", True): ("#56677a", "#9fb0bf"), ("overcast", True): ("#9aa8b6", "#dbe2e8"), ("storm", True): ("#3b3553", "#6d6487"),
    ("snow", True): ("#a9bfd6", "#eef4fa"), ("fog", True): ("#b9c2c9", "#e4e8eb"),
}
NIGHT = ("#141a33", "#3a3f6b")
GRASS = {"spring": ("#6cc070", "#4f9f55"), "summer": ("#5cb85c", "#3f9142"),
         "fall": ("#b8873b", "#8f6428"), "winter": ("#f4f7fb", "#d9e3ee")}


def _cloud(d, x, y, col, scale=1):
    for dx, dy, r in ((0, 2, 4), (5, 0, 5), (11, 2, 4), (4, 4, 4), (8, 4, 4)):
        d.ellipse([x + dx * scale - r, y + dy * scale - r, x + dx * scale + r, y + dy * scale + r], fill=col)


# ---- pixel sprites for the spring and fall trees
def _stamp(d, x, y, rows, cmap):
    x, y = int(x), int(y)
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch in cmap:
                d.point((x + i, y + j), fill=cmap[ch])


PETAL_COL = {"P": (255, 196, 216), "p": (232, 120, 160), "w": (255, 240, 246)}
PETALS = [["wP.", "PPp", ".p."], [".wP", "pPP", ".p."], [".P.", "wPP", ".pp"], ["Pw.", "PPp", "..p"]]
LEAF_MAPLE = [".L.L.", "LLVLL", ".LVL.", "LLVLL", "..s.."]
LEAVES = [LEAF_MAPLE,
          [list(r) for r in zip(*LEAF_MAPLE[::-1])],                     # turned 90 degrees
          LEAF_MAPLE[::-1],                                             # upside down
          [list(r) for r in zip(*LEAF_MAPLE)][::-1]]
LEAVES = [["".join(r) for r in l] for l in LEAVES]
LEAF_COLS = [{"L": (214, 64, 40), "V": (150, 36, 24), "s": (110, 74, 48)},
             {"L": (240, 140, 40), "V": (176, 84, 20), "s": (110, 74, 48)},
             {"L": (246, 196, 60), "V": (190, 132, 28), "s": (110, 74, 48)}]
FLOWER = [".w.", "wcw", ".w."]
FLOWER_COL = {"w": (255, 238, 244), "c": (214, 51, 108)}
SMALL_LEAF = [".a.", "aab", ".b."]


def _blossom_tree(d, season):
    bark, bark_dk, bark_lt = (112, 76, 50), (78, 50, 34), (150, 108, 74)
    # roots + trunk with bark texture
    d.polygon([(13, GROUND), (16, GROUND - 6), (21, GROUND - 6), (24, GROUND)], fill=bark)
    d.rectangle([16, 26, 21, GROUND - 4], fill=bark)
    d.line([(16, 27), (16, GROUND - 3)], fill=bark_dk); d.line([(19, 30), (19, 34)], fill=bark_dk)
    d.line([(18, 38), (18, 42)], fill=bark_dk); d.line([(20, 27), (20, GROUND - 5)], fill=bark_lt)
    # branches reaching into the crown
    for a, b in (((17, 30), (8, 20)), ((20, 29), (30, 19)), ((18, 27), (17, 12)), ((17, 31), (5, 27)), ((21, 31), (33, 27))):
        d.line([a, b], fill=bark, width=2); d.line([a, b], fill=bark_dk)
    if season == "spring":
        dark, mid, light = (214, 104, 150), (240, 152, 186), (255, 196, 216)
    else:
        dark, mid, light = (170, 58, 30), (226, 110, 40), (246, 172, 64)
    clusters = ((18, 13, 9), (8, 19, 7), (29, 18, 8), (4, 26, 5), (33, 26, 5), (18, 22, 7), (11, 11, 6), (26, 10, 6))
    for cx, cy, r in clusters:                     # shadow side
        d.ellipse([cx - r + 1, cy - r + 2, cx + r + 1, cy + r + 2], fill=dark)
    for cx, cy, r in clusters:                     # body
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=mid)
    for cx, cy, r in clusters:                     # sunlit tops
        d.ellipse([cx - r + 2, cy - r + 1, cx + r - 3, cy - 1], fill=light)
    # branch tips peeking through the crown
    for a, b in (((12, 22), (8, 20)), ((26, 21), (30, 19)), ((17, 17), (17, 13))):
        d.line([a, b], fill=bark_dk)
    rnd = random.Random(7)
    if season == "spring":
        spots = [(rnd.randrange(1, 37), rnd.randrange(5, 31)) for _ in range(60)]
        for x, y in spots:
            if any((x - cx) ** 2 + (y - cy) ** 2 < (r - 1) ** 2 for cx, cy, r in clusters):
                _stamp(d, x - 1, y - 1, FLOWER, FLOWER_COL)
        for x in range(2, 40, 5):                  # fallen petals at the roots
            d.point((x, GROUND + 1 + x % 3), fill=(255, 196, 216))
    else:
        cols = [{"a": (214, 64, 40), "b": (150, 36, 24)}, {"a": (250, 200, 70), "b": (196, 136, 30)},
                {"a": (240, 140, 40), "b": (176, 84, 20)}]
        for k in range(55):
            x, y = rnd.randrange(1, 37), rnd.randrange(4, 31)
            if any((x - cx) ** 2 + (y - cy) ** 2 < (r - 1) ** 2 for cx, cy, r in clusters):
                _stamp(d, x - 1, y - 1, SMALL_LEAF, cols[k % 3])
        for k, x in enumerate(range(3, 44, 4)):     # leaf pile on the ground
            _stamp(d, x, GROUND + 1 + k % 2, [".a.", "aab"], cols[k % 3])


def render(weather, season, seed=None):
    """Returns (gif_bytes, theme) for the scene."""
    rnd = random.Random(seed or time.strftime("%Y%m%d"))
    cond, day = weather["cond"], weather["day"]
    top, bot = (NIGHT if not day else SKY[(cond, True)])
    top, bot = _hex(top), _hex(bot)
    mood = {"clear": "celebrating", "storm": "thinking", "rain": "idle", "snow": "idle"}.get(cond, "working")
    sprites = [sprite(season, mood, t) for t in range(FRAMES)]  # noqa
    drops = [(rnd.randrange(W + 40) - 20, rnd.randrange(GROUND)) for _ in range(70)]
    flakes = [(rnd.randrange(W), rnd.randrange(GROUND), rnd.random() * 6.28) for _ in range(45)]
    stars = [(rnd.randrange(W), rnd.randrange(GROUND - 16)) for _ in range(28)]
    petals = [(rnd.randrange(W), rnd.randrange(GROUND), rnd.random() * 6.28) for _ in range(18 if season == 'spring' else 13)]
    flies = [(rnd.randrange(W), 25 + rnd.randrange(20), rnd.random() * 6.28) for _ in range(8)]
    clouds = [(rnd.randrange(W), 4 + rnd.randrange(14), rnd.choice((1, 1, 2))) for _ in range({"clear": 2, "overcast": 7}.get(cond, 4))]
    frames = []
    for f in range(FRAMES):
        im = Image.new("RGB", (W, H))
        d = ImageDraw.Draw(im)
        for y in range(GROUND):                              # sky gradient
            d.line([(0, y), (W, y)], fill=_mix(top, bot, y / GROUND))
        if cond == "storm" and f in (5, 6):                  # lightning flash
            d.rectangle([0, 0, W, GROUND], fill=(205, 200, 235))
            d.line([(60, 0), (55, 14), (62, 14), (52, 34)], fill=(255, 250, 200), width=1)
        if not day:                                          # stars
            for i, (x, y) in enumerate(stars):
                if (i + f) % 5:
                    d.point((x, y), fill=(255, 255, 230) if (i + f) % 3 else (170, 180, 220))
        # distant hills for depth
        h1 = _mix(_hex(GRASS[season][0]), bot, 0.55)
        for cx, r in ((40, 26), (95, 20), (150, 30)):
            d.ellipse([cx - r * 2, GROUND - r * 0.55, cx + r * 2, GROUND + r], fill=h1)
        cloud_col = {"rain": (120, 132, 148), "storm": (78, 72, 102), "snow": (225, 232, 240)}.get(cond, (245, 248, 252))
        if not day:
            cloud_col = (70, 76, 110)
        for x, y, sc in clouds:                              # drifting clouds
            cx = (x + f * (1 if sc == 1 else 2) * 0.8) % (W + 30) - 15
            if cond == "clear" and 30 < cx < 70:
                continue
            _cloud(d, cx, y, cloud_col, sc)
        if not day and cond in ("clear", "cloudy"):          # moon
            d.ellipse([44, 7, 55, 18], fill=(245, 240, 210)); d.ellipse([47, 5, 58, 16], fill=_mix(top, bot, 0.15))
        elif cond in ("clear", "cloudy"):                    # sun with turning rays
            cx, cy = 50, 16
            for k in range(8):
                a = k * math.pi / 4 + f * math.pi / 28
                r1, r2 = 9, 12 + (k + f) % 2
                d.line([(cx + r1 * math.cos(a), cy + r1 * math.sin(a)), (cx + r2 * math.cos(a), cy + r2 * math.sin(a))],
                       fill=(255, 214, 90))
            d.ellipse([cx - 7, cy - 7, cx + 7, cy + 7], fill=(255, 205, 60))
            d.ellipse([cx - 5, cy - 6, cx + 1, cy - 2], fill=(255, 235, 150))
        if cond == "cloudy" and day:                         # a cloud slides over the sun
            _cloud(d, 41 + (f % 14) * 0.6, 14, (236, 241, 246), 1)
        if cond == "fog":
            for k in range(4):
                y = 18 + k * 8
                off = (f * (k + 1)) % 40
                for x in range(-40, W, 40):
                    d.line([(x + off, y), (x + off + 26, y)], fill=(236, 239, 242), width=2)
        # ground
        g1, g2 = _hex(GRASS[season][0]), _hex(GRASS[season][1])
        d.rectangle([0, GROUND, W, H], fill=g1)
        for x in range(0, W, 3):
            d.point((x, GROUND + 1 + (x // 3) % 2), fill=g2)
        if season == "spring":
            for x in range(4, W, 13):
                d.point((x, GROUND + 3), fill=(255, 170, 200))
        # seasonal tree, left side
        if season in ("spring", "fall"):
            _blossom_tree(d, season)
        elif season == "winter":
            for i, w in enumerate((3, 6, 9, 12)):
                y = 16 + i * 7
                d.polygon([(14, y - 6), (14 - w, y + 4), (14 + w, y + 4)], fill=(46, 110, 76))
                d.line([(14 - w + 1, y + 4), (14 + w - 1, y + 4)], fill=(245, 248, 252))
            d.rectangle([13, 40, 15, GROUND], fill=(110, 74, 48))
        elif season == "summer":
            d.rectangle([12, 26, 15, GROUND], fill=(110, 74, 48))
            for cx, cy, r in ((14, 19, 10), (5, 24, 6), (23, 24, 7)):
                d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(70, 160, 80))
        # falling petals / leaves: real little shapes that tumble as they fall
        if season in ("spring", "fall"):
            for i, (x, y, ph) in enumerate(petals):
                px = (x + f * 1.4 + 4 * math.sin(ph + f / 2.2)) % (W + 6) - 3
                py = (y + f * 1.3 + i % 3) % (GROUND + 2) - 2
                if season == "spring":
                    _stamp(d, px, py, PETALS[(f + i) % 4], PETAL_COL)
                else:
                    _stamp(d, px, py, LEAVES[(f + i) % 4], LEAF_COLS[i % 3])
        if season == "summer" and not day:
            for x, y, ph in flies:
                if math.sin(ph + f) > -0.2:
                    d.point((x + 2 * math.sin(ph + f / 3), y + math.cos(ph + f / 2)), fill=(240, 255, 120))
        # mailbox: it's an email, after all
        mx = 92
        d.rectangle([mx + 3, GROUND - 9, mx + 4, GROUND], fill=(110, 74, 48))
        d.rectangle([mx, GROUND - 15, mx + 8, GROUND - 9], fill=(52, 98, 196))
        d.ellipse([mx, GROUND - 17, mx + 8, GROUND - 12], fill=(52, 98, 196))
        d.rectangle([mx + 1, GROUND - 12, mx + 2, GROUND - 10], fill=(30, 60, 140))
        up = f % 7 < 4
        d.line([(mx + 9, GROUND - 13), (mx + 9, GROUND - (19 if up else 15))], fill=(90, 90, 90))
        d.rectangle([mx + 10, GROUND - (19 if up else 15), mx + 12, GROUND - (17 if up else 13)], fill=(230, 50, 60))
        if up:
            d.rectangle([mx + 2, GROUND - 16, mx + 5, GROUND - 14], fill=(255, 255, 255))
        # Bjorn (with an umbrella if it's wet)
        sp = sprites[f] or sprites[0]
        bx, by = 112, GROUND - 31
        wet = cond in ("rain", "storm")
        if wet:   # pole first, so Bjorn's fist (sprite columns 6-7, rows 20-22) closes around it
            px = bx + 7
            d.line([(px, by - 6), (px, by + 24)], fill=(70, 60, 50))
            d.pieslice([px - 16, by - 14, px + 16, by + 2], 180, 360, fill=(214, 51, 108))
            for k in range(-16, 17, 8):
                d.point((px + k, by - 6), fill=(160, 30, 75))
            d.point((px, by - 15), fill=(70, 60, 50))
        if sp:
            grid, pal, out = sp["grid"], {k: _hex(v) for k, v in sp["palette"].items()}, _hex(sp["outline"])
            if wet:   # the umbrella hand can't also hold the fall mug: clear everything left of his body
                grid = ["." * 6 + row[6:] for row in grid]
            filled = lambda x, y: 0 <= y < len(grid) and 0 <= x < len(grid[y]) and grid[y][x] != "."
            for y in range(-1, 33):
                for x in range(-1, 33):
                    if not filled(x, y) and any(filled(x + a, y + b) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                        d.point((bx + x, by + y), fill=out)
            for y, row in enumerate(grid):
                for x, ch in enumerate(row):
                    if ch in pal:
                        d.point((bx + x, by + y), fill=pal[ch])
        # rain / snow in front of everything
        if cond in ("rain", "storm"):
            for x, y in drops:
                px, py = (x - f * 2) % (W + 40) - 20, (y + f * 6) % GROUND
                if not (bx - 9 <= px <= bx + 23 and py > by - 14):
                    d.line([(px, py), (px - 1, py + 3)], fill=(190, 210, 235))
            for k in range(6):                                # splashes
                sx = (k * 29 + f * 11) % W
                if (k + f) % 3 == 0:
                    d.point((sx - 1, GROUND), fill=(210, 225, 240)); d.point((sx + 1, GROUND), fill=(210, 225, 240))
        if cond == "snow":
            for x, y, ph in flakes:
                px = (x + 2 * math.sin(ph + f / 2)) % W
                py = (y + f * 1.6) % GROUND
                d.point((px, py), fill=(255, 255, 255))
        frames.append(im.resize((W * S, H * S), Image.NEAREST).quantize(colors=96, method=Image.Quantize.MEDIANCUT))
    buf = io.BytesIO()
    frames[0].save(buf, format="GIF", save_all=True, append_images=frames[1:], duration=MS, loop=0, optimize=True, disposal=1)
    return buf.getvalue(), theme(weather, season)


def theme(weather, season):
    """Email colors that match the scene."""
    t = {"spring": {"accent": "#d6336c", "soft": "#fff0f6", "ink": "#a61e4d"},
         "summer": {"accent": "#0c8599", "soft": "#e3fafc", "ink": "#0b7285"},
         "fall": {"accent": "#e8590c", "soft": "#fff4e6", "ink": "#c2410c"},
         "winter": {"accent": "#1c7ed6", "soft": "#e7f5ff", "ink": "#1864ab"}}[season]
    t["weather_tint"] = {"rain": "#e9eef3", "storm": "#ece9f5", "snow": "#f1f6fb", "fog": "#eef0f2",
                         "cloudy": "#eef2f5", "overcast": "#eceff2", "clear": "#fff9e6"}[weather["cond"]]
    return t
