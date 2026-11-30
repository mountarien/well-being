"""Colour temperature maths, lamp references and the night schedule."""

import math
from datetime import datetime, timedelta, timezone

MIN_K = 1900
MAX_K = 6500

# Familiar light sources, so a Kelvin number means something.
REFERENCES = [
    (1900, "candle flame"),
    (2200, "sodium street lamp"),
    (2700, "incandescent bulb"),
    (3000, "halogen lamp"),
    (3500, "warm white LED"),
    (4000, "neutral white office light"),
    (5000, "sun near the horizon"),
    (5600, "photographic daylight"),
    (6500, "overcast daylight"),
]

# The subset drawn beside the colour strip.
STRIP_MARKS = [
    (1900, "Candle"),
    (2700, "Incandescent"),
    (3000, "Halogen"),
    (4000, "Neutral white"),
    (5000, "Low sun"),
    (6500, "Daylight"),
]


def kelvin_to_rgb(kelvin):
    """Approximate sRGB colour (0..1 floats) of a black body at `kelvin`."""
    t = max(1000, min(40000, kelvin)) / 100.0
    if t <= 66:
        r = 255.0
        g = 99.4708025861 * math.log(t) - 161.1195681661
        b = 0.0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307
    else:
        r = 329.698727446 * ((t - 60) ** -0.1332047592)
        g = 288.1221695283 * ((t - 60) ** -0.0755148492)
        b = 255.0
    clamp = lambda x: max(0.0, min(255.0, x)) / 255.0
    return clamp(r), clamp(g), clamp(b)


_WHITE = kelvin_to_rgb(MAX_K)


def kelvin_to_multipliers(kelvin):
    """Per-channel screen multipliers; 6500 K leaves the screen untouched."""
    r, g, b = kelvin_to_rgb(kelvin)
    return (min(1.0, r / _WHITE[0]), min(1.0, g / _WHITE[1]), min(1.0, b / _WHITE[2]))


def kelvin_to_hex(kelvin):
    r, g, b = kelvin_to_rgb(kelvin)
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def blue_cut_percent(kelvin):
    return round((1.0 - kelvin_to_multipliers(kelvin)[2]) * 100)


def describe(kelvin):
    """One plain sentence about what this light is like."""
    if kelvin >= MAX_K - 50:
        return "Your screen's own white. Nothing is filtered."
    name = min(REFERENCES, key=lambda ref: abs(ref[0] - kelvin))[1]
    article = "an" if name[0] in "aeiou" else "a"
    return f"About as warm as {article} {name}. Blue light cut by {blue_cut_percent(kelvin)}%."


def parse_hm(text):
    h, m = text.split(":")
    return int(h) * 60 + int(m)


def format_hm(minutes):
    minutes = int(round(minutes)) % 1440
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def sun_times(day, lat, lon):
    """Local sunrise and sunset (minutes after midnight) via the NOAA equations.

    Returns (None, None) during polar day or night.
    """
    n = day.timetuple().tm_yday
    g = 2 * math.pi / 365 * (n - 1)
    eqtime = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                       - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g)
            - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g)
            - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    phi = math.radians(lat)
    cos_ha = (math.cos(math.radians(90.833)) / (math.cos(phi) * math.cos(decl))
              - math.tan(phi) * math.tan(decl))
    if not -1 <= cos_ha <= 1:
        return None, None
    ha = math.degrees(math.acos(cos_ha))
    midnight_utc = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)

    def to_local(utc_minutes):
        local = (midnight_utc + timedelta(minutes=utc_minutes)).astimezone()
        return local.hour * 60 + local.minute

    return to_local(720 - 4 * (lon + ha) - eqtime), to_local(720 - 4 * (lon - ha) - eqtime)


def night_window(cfg, now):
    """(start, end) of the night in minutes after midnight, or None for 'always'."""
    mode = cfg["schedule"]
    if mode == "always":
        return None
    if mode == "sun" and cfg.get("lat") is not None and cfg.get("lon") is not None:
        sunrise, sunset = sun_times(now.date(), cfg["lat"], cfg["lon"])
        if sunrise is not None:
            return sunset, sunrise
    return parse_hm(cfg["night_start"]), parse_hm(cfg["night_end"])


def in_window(now_min, start, end):
    return (now_min - start) % 1440 < (end - start) % 1440


def night_factor(cfg, now):
    """0 at full day, 1 at full night, fading over `fade_minutes` at each edge."""
    window = night_window(cfg, now)
    if window is None:
        return 1.0
    start, end = window
    now_min = now.hour * 60 + now.minute + now.second / 60.0
    since = (now_min - start) % 1440
    length = (end - start) % 1440
    if since >= length:
        return 0.0
    fade = max(1.0, float(cfg["fade_minutes"]))
    return max(0.0, min(1.0, since / fade, (length - since) / fade))
