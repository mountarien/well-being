"""The once-a-second heartbeat: screen light, break timers, reminders, stats."""

import time
from datetime import datetime

import gi

gi.require_version("Notify", "0.7")
from gi.repository import GLib, GObject, Notify  # noqa: E402

from . import light  # noqa: E402
from .xlib import X11  # noqa: E402

ACTIVE_IDLE_LIMIT = 60      # seconds without input before we stop counting screen time
FADE_STEP_K = 40            # Kelvin per second when easing between temperatures
FADE_STEP_DIM = 0.01        # brightness per second
REAPPLY_EVERY = 20          # re-assert gamma in case something else reset it

REMINDERS = {
    "water": ("Drink some water", "A glass now keeps the afternoon headache away."),
    "posture": ("Check your posture", "Feet flat, shoulders down, screen at eye level."),
    "blink": ("Blink slowly", "Close your eyes for two seconds, then blink ten times."),
}


class Engine(GObject.Object):
    __gsignals__ = {
        "tick": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "break-due": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }

    def __init__(self, cfg, stats, icon_path):
        super().__init__()
        self.cfg = cfg
        self.stats = stats
        self.icon_path = icon_path
        self.x = X11()

        self.eye_elapsed = 0
        self.stretch_elapsed = 0
        self.reminder_elapsed = {k: 0 for k in REMINDERS}
        self.idle = 0.0
        self.away_handled = False
        self.in_break = False
        self.paused_until = 0.0
        self.filter_paused_until = 0.0

        self.preview_temp = None
        self.preview_until = 0.0

        self.temp = float(light.MAX_K)
        self.dim = 1.0
        self.target = (light.MAX_K, 1.0)
        self._applied = None
        self._last_apply = 0.0
        self._bedtime_day = None
        self._ticks = 0

    # ---- public controls -------------------------------------------------

    def start(self):
        self.target = self.compute_target(datetime.now())
        self.temp, self.dim = float(self.target[0]), self.target[1]
        self._apply(force=True)
        GLib.timeout_add_seconds(1, self._tick)

    def shutdown(self):
        self.x.reset_gamma()
        self.stats.save(force=True)

    def preview(self, kelvin, seconds=4):
        """Show a temperature immediately while the user drags the strip."""
        self.preview_temp = kelvin
        self.preview_until = time.monotonic() + seconds
        self.temp = float(kelvin)
        self._apply(force=True)

    def apply_now(self):
        """Jump to the scheduled light without easing (after a settings change)."""
        self.target = self.compute_target(datetime.now())
        self.temp, self.dim = float(self.target[0]), self.target[1]
        self._apply(force=True)

    def pause_reminders(self, minutes):
        self.paused_until = time.monotonic() + minutes * 60 if minutes else 0.0
        self.emit("tick")

    def pause_filter(self, minutes):
        self.filter_paused_until = time.monotonic() + minutes * 60 if minutes else 0.0
        self.apply_now()

    @property
    def reminders_paused(self):
        return time.monotonic() < self.paused_until

    @property
    def filter_paused(self):
        return time.monotonic() < self.filter_paused_until

    def seconds_to(self, kind):
        """Seconds of screen time until the next eye or stretch break."""
        if kind == "eye":
            return max(0, self.cfg["eye_every"] * 60 - self.eye_elapsed)
        return max(0, self.cfg["stretch_every"] * 60 - self.stretch_elapsed)

    def break_finished(self, kind, completed):
        self.in_break = False
        if completed:
            self.stats.bump("breaks_taken")
        else:
            self.stats.bump("breaks_skipped")
        self.eye_elapsed = 0
        if kind == "stretch":
            self.stretch_elapsed = 0

    def postpone(self, kind):
        self.in_break = False
        back = self.cfg["postpone_minutes"] * 60
        if kind == "stretch":
            self.stretch_elapsed = max(0, self.cfg["stretch_every"] * 60 - back)
        else:
            self.eye_elapsed = max(0, self.cfg["eye_every"] * 60 - back)

    def take_break_now(self, kind="stretch"):
        if not self.in_break:
            self.in_break = True
            self.emit("break-due", kind)

    # ---- light -----------------------------------------------------------

    def bedtime_active(self, now):
        if not self.cfg["bedtime_enabled"]:
            return False
        start = light.parse_hm(self.cfg["bedtime"])
        end = light.parse_hm(self.cfg["night_end"])
        return light.in_window(now.hour * 60 + now.minute, start, end)

    def compute_target(self, now):
        cfg = self.cfg
        if not cfg["filter_enabled"] or self.filter_paused:
            return light.MAX_K, 1.0
        f = light.night_factor(cfg, now)
        temp = cfg["day_temp"] + (cfg["night_temp"] - cfg["day_temp"]) * f
        dim = 1.0 + (cfg["night_dim"] / 100.0 - 1.0) * f
        if self.bedtime_active(now):
            temp = min(temp, cfg["bedtime_temp"])
        return int(round(temp)), dim

    def _apply(self, force=False):
        temp = int(round(self.temp))
        state = (temp, round(self.dim, 3))
        now = time.monotonic()
        if not force and state == self._applied and now - self._last_apply < REAPPLY_EVERY:
            return
        r, g, b = light.kelvin_to_multipliers(temp)
        self.x.set_gamma(r, g, b, self.dim)
        self._applied = state
        self._last_apply = now

    def _ease_light(self, now):
        if self.preview_temp is not None and time.monotonic() < self.preview_until:
            self._apply()
            return
        self.preview_temp = None
        self.target = self.compute_target(now)
        tk, td = self.target
        if abs(self.temp - tk) <= FADE_STEP_K:
            self.temp = float(tk)
        else:
            self.temp += FADE_STEP_K if tk > self.temp else -FADE_STEP_K
        if abs(self.dim - td) <= FADE_STEP_DIM:
            self.dim = td
        else:
            self.dim += FADE_STEP_DIM if td > self.dim else -FADE_STEP_DIM
        self._apply()

    # ---- the heartbeat ---------------------------------------------------

    def notify(self, title, body):
        try:
            Notify.Notification.new(title, body, self.icon_path).show()
        except GLib.Error:
            pass

    def _tick(self):
        now = datetime.now()
        cfg = self.cfg
        self.idle = self.x.idle_seconds()
        active = self.idle < ACTIVE_IDLE_LIMIT

        if active and not self.in_break:
            self.stats.add_active(now.hour)

        # Time away from the keyboard counts as a break.
        if self.idle >= cfg["away_counts_minutes"] * 60:
            if not self.away_handled:
                self.eye_elapsed = 0
                self.stretch_elapsed = 0
                self.away_handled = True
        else:
            self.away_handled = False

        if active and not self.in_break and not self.reminders_paused:
            self.eye_elapsed += 1
            self.stretch_elapsed += 1
            if cfg["stretch_enabled"] and self.stretch_elapsed >= cfg["stretch_every"] * 60:
                self.in_break = True
                self.emit("break-due", "stretch")
            elif cfg["eye_enabled"] and self.eye_elapsed >= cfg["eye_every"] * 60:
                self.in_break = True
                self.emit("break-due", "eye")

            for key, (title, body) in REMINDERS.items():
                if not cfg[f"{key}_enabled"]:
                    continue
                self.reminder_elapsed[key] += 1
                if self.reminder_elapsed[key] >= cfg[f"{key}_every"] * 60:
                    self.reminder_elapsed[key] = 0
                    self.notify(title, body)

        if cfg["bedtime_enabled"] and now.strftime("%H:%M") == cfg["bedtime"]:
            if self._bedtime_day != now.date():
                self._bedtime_day = now.date()
                self.notify("Time to wind down",
                            "The screen is getting as warm as it goes. "
                            "Save your work and start putting things away.")

        self._ease_light(now)

        self._ticks += 1
        if self._ticks % 60 == 0:
            self.stats.save()

        self.emit("tick")
        return True
