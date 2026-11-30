"""Custom-drawn widgets: the colour temperature strip and the two charts."""

import math

import cairo
from gi.repository import Gdk, GObject, Gtk

from . import light

DUSK = (0x1b / 255, 0x20 / 255, 0x30 / 255)
PAPER = (0xe7 / 255, 0xe2 / 255, 0xd9 / 255)
MUTED = (0x98 / 255, 0xa1 / 255, 0xb4 / 255)
RULE = (0x34 / 255, 0x3d / 255, 0x52 / 255)
RAISED = (0x2b / 255, 0x33 / 255, 0x47 / 255)


def _rounded(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def _font(cr, size, bold=False, serif=False):
    cr.select_font_face("C059" if serif else "Noto Sans", cairo.FONT_SLANT_NORMAL,
                        cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(size)


class SpectrumStrip(Gtk.DrawingArea):
    """A vertical slider painted with real black-body colours.

    Cool daylight sits at the top, candle light at the bottom. Drag, scroll
    or use the arrow keys to pick a temperature.
    """

    __gsignals__ = {
        "changed": (GObject.SignalFlags.RUN_FIRST, None, (int,)),
        "released": (GObject.SignalFlags.RUN_FIRST, None, (int,)),
    }

    STRIP_W = 52
    PAD = 14
    STEP = 100

    def __init__(self, value):
        super().__init__()
        self.value = int(value)
        self.set_size_request(210, 380)
        self.set_can_focus(True)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.SCROLL_MASK
                        | Gdk.EventMask.SMOOTH_SCROLL_MASK | Gdk.EventMask.KEY_PRESS_MASK)
        self._dragging = False
        self.connect("draw", self._draw)
        self.connect("button-press-event", self._press)
        self.connect("button-release-event", self._release)
        self.connect("motion-notify-event", self._motion)
        self.connect("scroll-event", self._scroll)
        self.connect("key-press-event", self._key)
        self.connect("focus-in-event", lambda *a: self.queue_draw())
        self.connect("focus-out-event", lambda *a: self.queue_draw())
        self.set_tooltip_text("Drag to choose how warm the screen gets at night")

    def _span(self):
        h = self.get_allocated_height()
        return self.PAD, h - 2 * self.PAD

    def _y_for(self, k):
        top, span = self._span()
        return top + (light.MAX_K - k) / (light.MAX_K - light.MIN_K) * span

    def _k_for(self, y):
        top, span = self._span()
        frac = min(1.0, max(0.0, (y - top) / span))
        k = light.MAX_K - frac * (light.MAX_K - light.MIN_K)
        return int(round(k / 50.0) * 50)

    def set_value(self, k, emit=True):
        k = max(light.MIN_K, min(light.MAX_K, int(k)))
        if k == self.value:
            return
        self.value = k
        self.queue_draw()
        if emit:
            self.emit("changed", k)

    def _press(self, _w, ev):
        if ev.button == 1:
            self.grab_focus()
            self._dragging = True
            self.set_value(self._k_for(ev.y))
        return True

    def _release(self, _w, ev):
        if ev.button == 1 and self._dragging:
            self._dragging = False
            self.emit("released", self.value)
        return True

    def _motion(self, _w, ev):
        if self._dragging:
            self.set_value(self._k_for(ev.y))
        return True

    def _scroll(self, _w, ev):
        direction = 0
        if ev.direction == Gdk.ScrollDirection.UP:
            direction = 1
        elif ev.direction == Gdk.ScrollDirection.DOWN:
            direction = -1
        elif ev.direction == Gdk.ScrollDirection.SMOOTH:
            direction = -1 if ev.delta_y > 0 else (1 if ev.delta_y < 0 else 0)
        if direction:
            self.set_value(self.value + direction * self.STEP)
            self.emit("released", self.value)
        return True

    def _key(self, _w, ev):
        keys = {Gdk.KEY_Up: self.STEP, Gdk.KEY_Down: -self.STEP,
                Gdk.KEY_Page_Up: 500, Gdk.KEY_Page_Down: -500}
        if ev.keyval in keys:
            self.set_value(self.value + keys[ev.keyval])
            self.emit("released", self.value)
            return True
        return False

    def _draw(self, _w, cr):
        x0 = 4
        top, span = self._span()

        grad = cairo.LinearGradient(0, top, 0, top + span)
        for k in range(light.MAX_K, light.MIN_K - 1, -100):
            r, g, b = light.kelvin_to_rgb(k)
            grad.add_color_stop_rgb((light.MAX_K - k) / (light.MAX_K - light.MIN_K), r, g, b)
        _rounded(cr, x0, top, self.STRIP_W, span, 12)
        cr.set_source(grad)
        cr.fill()

        # Lamp references along the right edge.
        _font(cr, 11)
        for k, name in light.STRIP_MARKS:
            y = self._y_for(k)
            cr.set_source_rgb(*RULE)
            cr.set_line_width(1)
            cr.move_to(x0 + self.STRIP_W + 6, y + 0.5)
            cr.line_to(x0 + self.STRIP_W + 14, y + 0.5)
            cr.stroke()
            cr.set_source_rgb(*MUTED)
            cr.move_to(x0 + self.STRIP_W + 20, y + 4)
            cr.show_text(f"{name}  {k} K")

        # Marker for the chosen value.
        y = self._y_for(self.value)
        cr.set_source_rgb(*DUSK)
        _rounded(cr, x0 - 4, y - 5, self.STRIP_W + 8, 10, 5)
        cr.fill()
        cr.set_source_rgb(*PAPER)
        _rounded(cr, x0 - 2, y - 3, self.STRIP_W + 4, 6, 3)
        cr.fill()

        if self.has_focus():
            cr.set_source_rgba(*MUTED, 0.9)
            cr.set_line_width(1.5)
            cr.set_dash([3, 3])
            _rounded(cr, x0 - 3, top - 3, self.STRIP_W + 6, span + 6, 14)
            cr.stroke()
        return False


class HourChart(Gtk.DrawingArea):
    """Minutes of screen time in each hour of today."""

    def __init__(self):
        super().__init__()
        self.values = [0] * 24
        self.current_hour = 0
        self.accent = (1.0, 0.75, 0.5)
        self.set_size_request(-1, 150)
        self.connect("draw", self._draw)

    def update(self, values, hour, accent):
        self.values, self.current_hour, self.accent = list(values), hour, accent
        self.queue_draw()

    def _draw(self, _w, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        base = h - 22
        gap = 4
        bar_w = (w - gap * 23) / 24.0
        _font(cr, 10)
        for i, secs in enumerate(self.values):
            x = i * (bar_w + gap)
            frac = min(1.0, secs / 3600.0)
            bh = max(2.0, frac * (base - 6))
            if i == self.current_hour:
                cr.set_source_rgb(*self.accent)
            elif secs > 0:
                cr.set_source_rgb(*MUTED)
            else:
                cr.set_source_rgb(*RULE)
            _rounded(cr, x, base - bh, bar_w, bh, min(3, bar_w / 2, bh / 2))
            cr.fill()
            if i % 6 == 0:
                cr.set_source_rgb(*MUTED)
                cr.move_to(x, h - 4)
                cr.show_text(f"{i:02d}:00")
        return False


class WeekChart(Gtk.DrawingArea):
    """Total screen time for each of the last seven days."""

    def __init__(self):
        super().__init__()
        self.days = []
        self.accent = (1.0, 0.75, 0.5)
        self.set_size_request(-1, 120)
        self.connect("draw", self._draw)

    def update(self, days, accent):
        self.days, self.accent = days, accent
        self.queue_draw()

    def _draw(self, _w, cr):
        if not self.days:
            return False
        w, h = self.get_allocated_width(), self.get_allocated_height()
        base = h - 22
        top_val = max(4 * 3600, max(v for _, v in self.days))
        n = len(self.days)
        gap = 14
        bar_w = (w - gap * (n - 1)) / n
        for i, (day, secs) in enumerate(self.days):
            x = i * (bar_w + gap)
            bh = max(2.0, secs / top_val * (base - 18))
            cr.set_source_rgb(*(self.accent if i == n - 1 else MUTED if secs else RULE))
            _rounded(cr, x, base - bh, bar_w, bh, min(4, bh / 2))
            cr.fill()
            _font(cr, 10)
            if secs >= 360:
                label = f"{secs / 3600:.1f} h"
                ext = cr.text_extents(label)
                cr.set_source_rgb(*PAPER)
                cr.move_to(x + (bar_w - ext.width) / 2, base - bh - 5)
                cr.show_text(label)
            cr.set_source_rgb(*MUTED)
            name = "Today" if i == n - 1 else day.strftime("%a")
            ext = cr.text_extents(name)
            cr.move_to(x + (bar_w - ext.width) / 2, h - 4)
            cr.show_text(name)
        return False
