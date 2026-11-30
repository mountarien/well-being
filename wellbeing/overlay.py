"""The full-screen break: a dark, quiet room with a countdown."""

import math
import random

import cairo
from gi.repository import GLib, Gtk

from . import light

EYE_TIPS = [
    "Look at something at least six metres away until the timer ends.",
    "Find the farthest thing you can see out of a window and rest your eyes on it.",
    "Look away from the screen and let your focus go soft.",
]

STRETCH_TIPS = [
    "Stand up and walk to a window. Let your eyes rest on the distance.",
    "Roll your shoulders back five times, then stretch your arms overhead.",
    "Refill your water and take the long way back.",
    "Stretch your wrists: palms together in front of your chest, hold for ten seconds.",
    "Stand, look up at the ceiling, and take three slow breaths.",
]


class BreakOverlay(Gtk.Window):
    def __init__(self, engine, kind, on_close):
        super().__init__(title="Break")
        self.engine = engine
        self.kind = kind
        self.on_close = on_close
        cfg = engine.cfg
        self.total = cfg["eye_length"] if kind == "eye" else cfg["stretch_length"] * 60
        self.left = self.total
        self._closed = False

        self.get_style_context().add_class("wb-overlay")
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_app_paintable(True)
        self.connect("draw", self._draw_bg)
        self.connect("delete-event", lambda *a: True)
        self.connect("key-press-event", self._key)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_halign(Gtk.Align.CENTER)
        box.set_valign(Gtk.Align.CENTER)

        title = Gtk.Label(label="Rest your eyes" if kind == "eye" else "Time to stand up")
        title.get_style_context().add_class("ov-title")
        tip = Gtk.Label(label=random.choice(EYE_TIPS if kind == "eye" else STRETCH_TIPS))
        tip.set_line_wrap(True)
        tip.set_max_width_chars(48)
        tip.set_justify(Gtk.Justification.CENTER)
        tip.get_style_context().add_class("ov-body")
        self.count = Gtk.Label()
        self.count.get_style_context().add_class("ov-count")
        self.count.set_margin_top(18)
        self.count.set_margin_bottom(18)

        buttons = Gtk.Box(spacing=10)
        buttons.set_halign(Gtk.Align.CENTER)
        if kind == "stretch":
            later = Gtk.Button(label=f"Remind me in {cfg['postpone_minutes']} minutes")
            later.connect("clicked", lambda *_: self._finish("postpone"))
            buttons.pack_start(later, False, False, 0)
        if cfg["allow_skip"]:
            skip = Gtk.Button(label="Skip this break")
            skip.get_style_context().add_class("quiet")
            skip.connect("clicked", lambda *_: self._finish("skip"))
            buttons.pack_start(skip, False, False, 0)

        foot = Gtk.Label(label="Esc skips the break" if cfg["allow_skip"] else
                         "Skipping is turned off. The screen comes back when the timer ends.")
        foot.get_style_context().add_class("ov-foot")
        foot.set_margin_top(14)

        for w in (title, tip, self.count, buttons, foot):
            box.pack_start(w, False, False, 0)
        self.add(box)
        self._render_count()

    def start(self):
        self.show_all()
        self.fullscreen()
        self.present()
        GLib.timeout_add_seconds(1, self._step)

    def _render_count(self):
        m, s = divmod(max(0, self.left), 60)
        self.count.set_text(f"{m}:{s:02d}")
        self.queue_draw()

    def _step(self):
        if self._closed:
            return False
        self.left -= 1
        self._render_count()
        if self.left <= 0:
            self.count.set_text("Done")
            GLib.timeout_add(1200, lambda: self._finish("done") and False)
            return False
        return True

    def _key(self, _w, ev):
        from gi.repository import Gdk
        if ev.keyval == Gdk.KEY_Escape and self.engine.cfg["allow_skip"]:
            self._finish("skip")
            return True
        return False

    def _finish(self, outcome):
        if self._closed:
            return False
        self._closed = True
        self.destroy()
        self.on_close(self.kind, outcome)
        return False

    def _draw_bg(self, _w, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        cr.set_source_rgb(0x15 / 255, 0x19 / 255, 0x26 / 255)
        cr.paint()
        r, g, b = light.kelvin_to_rgb(int(self.engine.temp))
        cx, cy = w / 2, h / 2
        glow = cairo.RadialGradient(cx, cy, 0, cx, cy, max(w, h) * 0.55)
        glow.add_color_stop_rgba(0, r, g, b, 0.10)
        glow.add_color_stop_rgba(1, r, g, b, 0.0)
        cr.set_source(glow)
        cr.paint()
        # A thin ring that empties as the break runs.
        frac = self.left / float(self.total) if self.total else 0
        radius = min(w, h) * 0.36
        cr.set_line_width(2)
        cr.set_source_rgba(1, 1, 1, 0.06)
        cr.arc(cx, cy, radius, 0, 2 * math.pi)
        cr.stroke()
        cr.set_source_rgba(0x8c / 255, 0xc5 / 255, 0xb0 / 255, 0.55)
        cr.arc(cx, cy, radius, -math.pi / 2, -math.pi / 2 + 2 * math.pi * frac)
        cr.stroke()
        return False
