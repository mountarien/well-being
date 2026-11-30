"""Settings and daily statistics, stored as small JSON files."""

import json
import os
from datetime import date, timedelta

CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".config", "well-being")
DATA_DIR = os.path.join(os.path.expanduser("~"), ".local", "share", "well-being")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")
STATS_PATH = os.path.join(DATA_DIR, "stats.json")

DEFAULTS = {
    # Light
    "filter_enabled": True,
    "schedule": "fixed",          # always | fixed | sun
    "night_temp": 3400,
    "day_temp": 6500,
    "night_start": "18:30",
    "night_end": "07:00",
    "fade_minutes": 30,
    "night_dim": 100,             # screen brightness at night, percent
    "lat": None,
    "lon": None,
    # Breaks
    "eye_enabled": True,
    "eye_every": 20,              # minutes of screen time
    "eye_length": 20,             # seconds
    "stretch_enabled": True,
    "stretch_every": 50,          # minutes
    "stretch_length": 5,          # minutes
    "allow_skip": True,
    "postpone_minutes": 5,
    "away_counts_minutes": 5,
    # Reminders
    "water_enabled": True,
    "water_every": 45,
    "posture_enabled": True,
    "posture_every": 30,
    "blink_enabled": False,
    "blink_every": 15,
    "bedtime_enabled": True,
    "bedtime": "23:30",
    "bedtime_temp": 2300,
    "water_goal": 8,
}


def _read(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    os.replace(tmp, path)


class Config(dict):
    def __init__(self):
        super().__init__(DEFAULTS)
        saved = _read(CONFIG_PATH)
        self.update({k: v for k, v in saved.items() if k in DEFAULTS})

    def save(self):
        _write(CONFIG_PATH, dict(self))


def _empty_day():
    return {"active": [0] * 24, "breaks_taken": 0, "breaks_skipped": 0, "water": 0}


class Stats:
    KEEP_DAYS = 14

    def __init__(self):
        self.days = _read(STATS_PATH).get("days", {})
        self.dirty = False

    def today(self):
        key = date.today().isoformat()
        if key not in self.days:
            self.days[key] = _empty_day()
            cutoff = (date.today() - timedelta(days=self.KEEP_DAYS)).isoformat()
            for old in [k for k in self.days if k < cutoff]:
                del self.days[old]
        return self.days[key]

    def add_active(self, hour, seconds=1):
        self.today()["active"][hour] += seconds
        self.dirty = True

    def bump(self, field, amount=1):
        self.today()[field] += amount
        self.dirty = True

    def day_total(self, key):
        day = self.days.get(key)
        return sum(day["active"]) if day else 0

    def last_days(self, count=7):
        today = date.today()
        out = []
        for back in range(count - 1, -1, -1):
            d = today - timedelta(days=back)
            out.append((d, self.day_total(d.isoformat())))
        return out

    def save(self, force=False):
        if self.dirty or force:
            _write(STATS_PATH, {"days": self.days})
            self.dirty = False
