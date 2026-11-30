"""The main window: Light, Breaks, Reminders and Today."""

from datetime import datetime

from gi.repository import Gtk

from . import APP_NAME, light
from .widgets import HourChart, SpectrumStrip, WeekChart


def fmt_duration(seconds):
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m = rem // 60
    if h:
        return f"{h} h {m:02d} min"
    return f"{m} min"


def fmt_clock(seconds):
    m, s = divmod(int(seconds), 60)
    return f"{m}:{s:02d}"


def css(widget, *classes):
    ctx = widget.get_style_context()
    for c in classes:
        ctx.add_class(c)
    return widget


def label(text, *classes, xalign=0.0, wrap=False):
    lb = Gtk.Label(label=text, xalign=xalign)
    if wrap:
        lb.set_line_wrap(True)
        lb.set_max_width_chars(70)
    return css(lb, *classes)


class TimePicker(Gtk.Box):
    """Two spin buttons, HH : MM."""

    def __init__(self, value, on_change):
        super().__init__(spacing=4)
        mins = light.parse_hm(value)
        self.h = Gtk.SpinButton.new_with_range(0, 23, 1)
        self.m = Gtk.SpinButton.new_with_range(0, 55, 5)
        self.m.set_wrap(True)
        self.h.set_wrap(True)
        for sb in (self.h, self.m):
            sb.connect("output", self._pad)
        self.h.set_value(mins // 60)
        self.m.set_value((mins % 60) // 5 * 5)
        self.pack_start(self.h, False, False, 0)
        self.pack_start(label(":", "row-sub"), False, False, 0)
        self.pack_start(self.m, False, False, 0)
        self.h.connect("value-changed", lambda *_: on_change(self.value()))
        self.m.connect("value-changed", lambda *_: on_change(self.value()))

    @staticmethod
    def _pad(sb):
        sb.set_text(f"{int(sb.get_value()):02d}")
        return True

    def value(self):
        return f"{int(self.h.get_value()):02d}:{int(self.m.get_value()):02d}"


class MainWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=APP_NAME)
        self.app = app
        self.engine = app.engine
        self.cfg = app.cfg
        self.stats = app.stats
        css(self, "wb")
        self.set_default_size(980, 700)
        self.set_icon_from_file(app.icon_path)
        self.connect("delete-event", self._on_close)

        self.header = Gtk.HeaderBar(title=APP_NAME, show_close_button=True)
        self.set_titlebar(self.header)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE,
                               transition_duration=120)
        self.stack.add_titled(self._scroll(self._light_page()), "light", "Light")
        self.stack.add_titled(self._scroll(self._breaks_page()), "breaks", "Breaks")
        self.stack.add_titled(self._scroll(self._reminders_page()), "reminders", "Reminders")
        self.stack.add_titled(self._scroll(self._today_page()), "today", "Today")

        sidebar = Gtk.StackSidebar(stack=self.stack)
        sidebar.set_size_request(190, -1)
        side = css(Gtk.Box(orientation=Gtk.Orientation.VERTICAL), "sidebar-pane")
        sidebar.set_margin_top(14)
        side.pack_start(sidebar, True, True, 0)
        self.side_status = label("", "sidebar-foot", wrap=True)
        self.side_status.set_max_width_chars(20)
        side.pack_end(self.side_status, False, False, 0)

        body = Gtk.Box()
        body.pack_start(side, False, False, 0)
        body.pack_start(self.stack, True, True, 0)
        self.add(body)

        self._update_light_rows()
        self.engine.connect("tick", lambda *_: self.refresh())
        self.refresh()

    # ---- helpers ---------------------------------------------------------

    def _on_close(self, *_):
        self.hide()
        return True

    @staticmethod
    def _scroll(child):
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        sw.add(child)
        return sw

    def _page(self, title, lede):
        page = css(Gtk.Box(orientation=Gtk.Orientation.VERTICAL), "page")
        page.pack_start(label(title, "page-title"), False, False, 0)
        page.pack_start(label(lede, "page-lede", wrap=True), False, False, 0)
        return page

    def _group(self, parent, title=None):
        if title:
            parent.pack_start(label(title, "group-title"), False, False, 0)
        group = css(Gtk.Box(orientation=Gtk.Orientation.VERTICAL), "group")
        parent.pack_start(group, False, False, 0)
        return group

    def _row(self, group, title, sub=None, control=None, conditional=False):
        row = css(Gtk.Box(spacing=16), "row")
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        text.set_valign(Gtk.Align.CENTER)
        t = label(title, "row-title", wrap=True)
        text.pack_start(t, False, False, 0)
        row.sub_label = None
        if sub is not None:
            row.sub_label = label(sub, "row-sub", wrap=True)
            text.pack_start(row.sub_label, False, False, 0)
        row.pack_start(text, True, True, 0)
        if control is not None:
            control.set_valign(Gtk.Align.CENTER)
            row.pack_end(control, False, False, 0)
        if conditional:
            row.set_no_show_all(True)
        group.pack_start(row, False, False, 0)
        return row

    def _save(self, key, value, relight=False):
        self.cfg[key] = value
        self.cfg.save()
        if relight:
            self.engine.apply_now()
        self.refresh()

    def _switch(self, key, relight=False):
        sw = Gtk.Switch(active=bool(self.cfg[key]))
        sw.connect("notify::active", lambda s, _p: self._save(key, s.get_active(), relight))
        return sw

    def _spin(self, key, lo, hi, step, relight=False, digits=0):
        sb = Gtk.SpinButton.new_with_range(lo, hi, step)
        sb.set_digits(digits)
        sb.set_value(self.cfg[key] if self.cfg[key] is not None else 0)
        conv = float if digits else int
        sb.connect("value-changed", lambda s: self._save(key, conv(s.get_value()), relight))
        return sb

    def _scale(self, key, lo, hi, step, fmt, relight=True, width=220):
        sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
        sc.set_value(self.cfg[key])
        sc.set_size_request(width, -1)
        sc.set_value_pos(Gtk.PositionType.LEFT)
        sc.connect("format-value", lambda _s, v: fmt(v))
        sc.connect("value-changed",
                   lambda s: self._save(key, int(round(s.get_value() / step) * step), relight))
        return sc

    def _show_row(self, row, visible):
        if visible:
            row.set_no_show_all(False)
            row.show_all()
        else:
            row.hide()

    # ---- Light -----------------------------------------------------------

    def _light_page(self):
        page = self._page("Light",
                          "Warmer light in the evening means less blue reaching your eyes, "
                          "which is easier on them and on your sleep.")
        top = Gtk.Box(spacing=36)
        page.pack_start(top, False, False, 0)

        self.strip = SpectrumStrip(self.cfg["night_temp"])
        self.strip.set_valign(Gtk.Align.START)
        self.strip.set_margin_top(6)
        self.strip.connect("changed", self._strip_changed)
        self.strip.connect("released", lambda _s, k: self._save("night_temp", k))
        top.pack_start(self.strip, False, False, 0)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        top.pack_start(right, True, True, 0)

        right.pack_start(label("Evening colour", "row-sub"), False, False, 0)
        read = Gtk.Box(spacing=8)
        self.readout = label("", "readout")
        read.pack_start(self.readout, False, False, 0)
        unit = label("K", "readout-unit")
        unit.set_valign(Gtk.Align.END)
        unit.set_margin_bottom(14)
        read.pack_start(unit, False, False, 0)
        right.pack_start(read, False, False, 0)
        self.readout_line = label("", "readout-line", wrap=True)
        right.pack_start(self.readout_line, False, False, 0)
        self.readout_meta = label("", "readout-meta", wrap=True)
        self.readout_meta.set_margin_top(6)
        right.pack_start(self.readout_meta, False, False, 0)

        g = self._group(right, "Schedule")
        self.filter_switch = self._switch("filter_enabled", True)
        self._row(g, "Use the blue light filter", None, self.filter_switch)

        combo = Gtk.ComboBoxText()
        for key, text in (("always", "All the time"), ("fixed", "Set hours"),
                          ("sun", "Sunset to sunrise")):
            combo.append(key, text)
        combo.set_active_id(self.cfg["schedule"])
        combo.connect("changed", self._schedule_changed)
        self._row(g, "When to warm the screen", None, combo)

        self.row_start = self._row(g, "Evening starts", None,
                                   TimePicker(self.cfg["night_start"],
                                              lambda v: self._save("night_start", v, True)),
                                   conditional=True)
        self.row_end = self._row(g, "Morning starts", "The screen returns to its daytime colour.",
                                 TimePicker(self.cfg["night_end"],
                                            lambda v: self._save("night_end", v, True)),
                                 conditional=True)
        loc = Gtk.Box(spacing=6)
        loc.pack_start(label("Lat", "row-sub"), False, False, 0)
        loc.pack_start(self._spin("lat", -66, 66, 0.1, True, digits=2), False, False, 0)
        loc.pack_start(label("Lon", "row-sub"), False, False, 0)
        loc.pack_start(self._spin("lon", -180, 180, 0.1, True, digits=2), False, False, 0)
        self.row_loc = self._row(g, "Your location", "", loc, conditional=True)
        self.row_fade = self._row(g, "Fade time", "How long the change takes, in minutes.",
                                  self._spin("fade_minutes", 1, 120, 5, True), conditional=True)

        g = self._group(right, "Fine tuning")
        self._row(g, "Dim the screen in the evening",
                  "Lowers brightness along with the colour.",
                  self._scale("night_dim", 40, 100, 5, lambda v: f"{int(v)}%"))
        self.row_day = self._row(g, "Daytime colour",
                                 "Leave at 6500 K for an unfiltered screen during the day.",
                                 self._scale("day_temp", 4500, 6500, 100,
                                             lambda v: f"{int(v)} K"),
                                 conditional=True)
        self.pause_filter_btn = css(Gtk.Button(), "plain")
        self.pause_filter_btn.connect("clicked", self._toggle_filter_pause)
        self._row(g, "Need true colours for a while?",
                  "Photo editing or colour checks need an unfiltered screen.",
                  self.pause_filter_btn)
        return page

    def _strip_changed(self, _strip, k):
        self.cfg["night_temp"] = k
        self.engine.preview(k)
        self._render_readout()

    def _schedule_changed(self, combo):
        self._save("schedule", combo.get_active_id(), True)
        self._update_light_rows()

    def _update_light_rows(self):
        mode = self.cfg["schedule"]
        self._show_row(self.row_start, mode == "fixed")
        self._show_row(self.row_end, mode == "fixed")
        self._show_row(self.row_loc, mode == "sun")
        self._show_row(self.row_fade, mode != "always")
        self._show_row(self.row_day, mode != "always")

    def _toggle_filter_pause(self, _btn):
        self.engine.pause_filter(0 if self.engine.filter_paused else 60)
        self.refresh()

    def _render_readout(self):
        k = self.cfg["night_temp"]
        self.readout.set_text(f"{k}")
        self.readout_line.set_text(light.describe(k))
        self.app.set_accent(k)

    def _light_meta(self):
        cfg, eng = self.cfg, self.engine
        now_k = int(round(eng.temp))
        if not cfg["filter_enabled"]:
            return "The filter is off. Your screen shows its normal colours."
        if eng.filter_paused:
            return "The filter is paused for an hour."
        parts = [f"Right now: {now_k} K"]
        if cfg["night_dim"] < 100:
            parts[0] += f" at {round(eng.dim * 100)}% brightness"
        window = light.night_window(cfg, datetime.now())
        if window:
            parts.append(f"evening {light.format_hm(window[0])} to {light.format_hm(window[1])}")
        if eng.bedtime_active(datetime.now()):
            parts.append(f"bedtime warmth {cfg['bedtime_temp']} K")
        return ", ".join(parts) + "."

    # ---- Breaks ----------------------------------------------------------

    def _breaks_page(self):
        page = self._page("Breaks",
                          "Short pauses for your eyes and longer ones for your body. "
                          "Only time you are actually using the computer counts.")
        self.breaks_status = label("", "readout-line", wrap=True)
        page.pack_start(self.breaks_status, False, False, 0)
        now = Gtk.Box(spacing=8)
        now.set_margin_top(12)
        b1 = css(Gtk.Button(label="Rest my eyes now"), "plain")
        b1.connect("clicked", lambda *_: self.engine.take_break_now("eye"))
        b2 = css(Gtk.Button(label="Take a stretch break now"), "plain")
        b2.connect("clicked", lambda *_: self.engine.take_break_now("stretch"))
        now.pack_start(b1, False, False, 0)
        now.pack_start(b2, False, False, 0)
        page.pack_start(now, False, False, 0)

        g = self._group(page, "Eye breaks")
        self._row(g, "Rest my eyes regularly",
                  "The 20-20-20 rule: every 20 minutes, look about 6 metres away for 20 seconds.",
                  self._switch("eye_enabled"))
        self._row(g, "Every", "Minutes of screen time.", self._spin("eye_every", 5, 60, 5))
        self._row(g, "For", "Seconds.", self._spin("eye_length", 10, 120, 5))

        g = self._group(page, "Stretch breaks")
        self._row(g, "Get up and move", "Stand, stretch, refill your water.",
                  self._switch("stretch_enabled"))
        self._row(g, "Every", "Minutes of screen time.", self._spin("stretch_every", 20, 120, 5))
        self._row(g, "For", "Minutes.", self._spin("stretch_length", 1, 15, 1))

        g = self._group(page, "How breaks behave")
        self._row(g, "Allow skipping",
                  "Turn off if you keep skipping and want to be held to it.",
                  self._switch("allow_skip"))
        self._row(g, "Postpone by", "Minutes, when you are in the middle of something.",
                  self._spin("postpone_minutes", 1, 30, 1))
        self._row(g, "Time away counts as a break after",
                  "Minutes without touching the keyboard or mouse.",
                  self._spin("away_counts_minutes", 2, 30, 1))
        return page

    # ---- Reminders -------------------------------------------------------

    def _reminders_page(self):
        page = self._page("Reminders",
                          "Gentle notifications in the corner of the screen. "
                          "They never interrupt what you are doing.")
        g = self._group(page, "Water")
        self._row(g, "Remind me to drink water", None, self._switch("water_enabled"))
        self._row(g, "Every", "Minutes.", self._spin("water_every", 15, 120, 5))
        drink = css(Gtk.Button(label="I drank a glass"), "plain")
        drink.connect("clicked", self._drank)
        self.water_row = self._row(g, "Glasses today", "", drink)

        g = self._group(page, "Body")
        self._row(g, "Posture check", "Feet flat, shoulders down, screen at eye level.",
                  self._switch("posture_enabled"))
        self._row(g, "Every", "Minutes.", self._spin("posture_every", 10, 120, 5))
        self._row(g, "Blink reminder", "Screens make us blink about half as often.",
                  self._switch("blink_enabled"))
        self._row(g, "Every", "Minutes.", self._spin("blink_every", 5, 60, 5))

        g = self._group(page, "Bedtime")
        self._row(g, "Wind down at bedtime",
                  "Turns the screen as warm as it goes and sends one reminder. "
                  "Lasts until morning.",
                  self._switch("bedtime_enabled", True))
        self._row(g, "Bedtime", None,
                  TimePicker(self.cfg["bedtime"], lambda v: self._save("bedtime", v, True)))
        self._row(g, "Bedtime colour", None,
                  self._scale("bedtime_temp", 1900, 3400, 100, lambda v: f"{int(v)} K"))

        g = self._group(page, "App")
        auto = Gtk.Switch(active=self.app.autostart_enabled())
        auto.connect("notify::active", lambda s, _p: self.app.set_autostart(s.get_active()))
        self._row(g, "Start when I log in", "Runs quietly in the panel.", auto)
        self.pause_btn = css(Gtk.Button(), "plain")
        self.pause_btn.connect("clicked", self._toggle_pause)
        self.pause_row = self._row(g, "Pause breaks and reminders", "", self.pause_btn)
        return page

    def _drank(self, _btn):
        self.stats.bump("water")
        self.stats.save()
        self.refresh()

    def _toggle_pause(self, _btn):
        self.engine.pause_reminders(0 if self.engine.reminders_paused else 60)

    # ---- Today -----------------------------------------------------------

    def _today_page(self):
        page = self._page("Today", "Time spent at the screen, counted only while you were using it.")
        self.today_total = label("", "big-figure")
        page.pack_start(self.today_total, False, False, 0)

        figs = Gtk.Box(spacing=48)
        figs.set_margin_top(10)
        self.fig = {}
        for key, text in (("breaks_taken", "Breaks taken"), ("breaks_skipped", "Breaks skipped"),
                          ("water", "Glasses of water"), ("longest", "Since your last break")):
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            self.fig[key] = label("", "figure")
            col.pack_start(self.fig[key], False, False, 0)
            col.pack_start(label(text, "figure-label"), False, False, 0)
            figs.pack_start(col, False, False, 0)
        page.pack_start(figs, False, False, 0)

        page.pack_start(label("By hour", "group-title"), False, False, 0)
        self.hour_chart = HourChart()
        page.pack_start(self.hour_chart, False, False, 0)
        page.pack_start(label("Last seven days", "group-title"), False, False, 0)
        self.week_chart = WeekChart()
        page.pack_start(self.week_chart, False, False, 0)
        return page

    # ---- refresh ---------------------------------------------------------

    def refresh(self):
        eng, cfg = self.engine, self.cfg
        self._render_readout()
        if self.filter_switch.get_active() != bool(cfg["filter_enabled"]):
            self.filter_switch.set_active(bool(cfg["filter_enabled"]))
        self.readout_meta.set_text(self._light_meta())
        self.pause_filter_btn.set_label("Resume the filter" if eng.filter_paused
                                        else "Pause for an hour")

        if eng.reminders_paused:
            status = "Breaks and reminders are paused for now."
        else:
            bits = []
            if cfg["eye_enabled"]:
                bits.append(f"Next eye break in {fmt_clock(eng.seconds_to('eye'))}")
            if cfg["stretch_enabled"]:
                bits.append(f"stretch break in {fmt_clock(eng.seconds_to('stretch'))}")
            status = (", ".join(bits) + ".") if bits else "Breaks are turned off."
            status = status[0].upper() + status[1:]
        self.breaks_status.set_text(status)
        self.pause_btn.set_label("Resume now" if eng.reminders_paused else "Pause for an hour")
        self.pause_row.sub_label.set_text(
            "Paused. Everything resumes within the hour." if eng.reminders_paused
            else "Useful for presentations and calls.")

        today = self.stats.today()
        self.water_row.sub_label.set_text(f"{today['water']} of {cfg['water_goal']}")

        self.header.set_subtitle(f"Screen at {int(round(eng.temp))} K")
        self.side_status.set_text(status)

        if self.stack.get_visible_child_name() == "today" and self.get_visible():
            total = sum(today["active"])
            self.today_total.set_text(fmt_duration(total))
            self.fig["breaks_taken"].set_text(str(today["breaks_taken"]))
            self.fig["breaks_skipped"].set_text(str(today["breaks_skipped"]))
            self.fig["water"].set_text(str(today["water"]))
            self.fig["longest"].set_text(fmt_duration(eng.stretch_elapsed))
            accent = light.kelvin_to_rgb(cfg["night_temp"])
            self.hour_chart.update(today["active"], datetime.now().hour, accent)
            self.week_chart.update(self.stats.last_days(7), accent)
