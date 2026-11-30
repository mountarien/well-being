"""Application shell: single instance, panel icon, autostart, break windows."""

import os
import signal
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Notify", "0.7")
from gi.repository import Gdk, Gio, GLib, Gtk, Notify  # noqa: E402

try:
    gi.require_version("AyatanaAppIndicator3", "0.1")
    from gi.repository import AyatanaAppIndicator3 as AppIndicator  # noqa: E402
except (ValueError, ImportError):
    AppIndicator = None

from . import APP_ID, APP_NAME, light  # noqa: E402
from .engine import Engine  # noqa: E402
from .overlay import BreakOverlay  # noqa: E402
from .store import CONFIG_PATH, Config, Stats  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
AUTOSTART = os.path.join(os.path.expanduser("~"), ".config", "autostart", "well-being.desktop")


class WellBeingApp(Gtk.Application):
    def __init__(self, start_hidden):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.start_hidden = start_hidden
        self.window = None
        self.overlay = None
        self._accent = None

    # ---- lifecycle -------------------------------------------------------

    def do_startup(self):
        Gtk.Application.do_startup(self)
        Notify.init(APP_NAME)
        settings = Gtk.Settings.get_default()
        settings.set_property("gtk-application-prefer-dark-theme", True)

        self.icon_path = os.path.join(ROOT, "data", "well-being.svg")
        first_run = not os.path.exists(CONFIG_PATH)
        self.cfg = Config()
        if first_run:
            # Start at login by default; the Reminders page can turn this off.
            self.cfg.save()
            self.set_autostart(True)
        self.stats = Stats()
        self.engine = Engine(self.cfg, self.stats, self.icon_path)
        self.engine.connect("break-due", self._on_break_due)
        self.engine.connect("tick", lambda *_: self._sync_tray())

        screen = Gdk.Screen.get_default()
        base = Gtk.CssProvider()
        base.load_from_path(os.path.join(HERE, "style.css"))
        Gtk.StyleContext.add_provider_for_screen(
            screen, base, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.accent_css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(
            screen, self.accent_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self.set_accent(self.cfg["night_temp"])

        self._build_tray()
        self.engine.start()
        if not self.engine.x.can_tint:
            self.engine.notify("Can't change screen colour",
                               "The blue light filter needs an X11 session.")
        self.hold()

        for sig in (signal.SIGINT, signal.SIGTERM):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, self.quit_app)

    def do_activate(self):
        if self.start_hidden:
            self.start_hidden = False
            return
        self.show_window()

    def show_window(self, page=None):
        if self.window is None:
            from .window import MainWindow
            self.window = MainWindow(self)
            self.window.show_all()
        if page:
            self.window.stack.set_visible_child_name(page)
        self.window.present()
        self.window.refresh()

    def quit_app(self, *_):
        self.engine.shutdown()
        self.release()
        self.quit()
        return False

    # ---- look ------------------------------------------------------------

    def set_accent(self, kelvin):
        """Tint switches, sliders and the readout with the chosen light."""
        hexcol = light.kelvin_to_hex(kelvin)
        if hexcol == self._accent:
            return
        self._accent = hexcol
        self.accent_css.load_from_data(f"""
            .wb .readout {{ color: {hexcol}; }}
            .wb switch:checked {{ background-color: {hexcol}; }}
            .wb scale highlight {{ background-color: {hexcol}; border: none; }}
        """.encode())

    # ---- breaks ----------------------------------------------------------

    def _on_break_due(self, _engine, kind):
        if self.overlay is not None:
            return
        self.overlay = BreakOverlay(self.engine, kind, self._on_break_closed)
        self.overlay.start()

    def _on_break_closed(self, kind, outcome):
        self.overlay = None
        if outcome == "postpone":
            self.engine.postpone(kind)
        else:
            self.engine.break_finished(kind, outcome == "done")

    # ---- panel icon ------------------------------------------------------

    def _build_tray(self):
        self.tray = None
        if AppIndicator is None:
            return
        menu = Gtk.Menu()

        def item(text, cb):
            mi = Gtk.MenuItem(label=text)
            mi.connect("activate", cb)
            menu.append(mi)
            return mi

        item(f"Open {APP_NAME}", lambda *_: self.show_window())
        menu.append(Gtk.SeparatorMenuItem())
        self.tray_filter = Gtk.CheckMenuItem(label="Blue light filter")
        self.tray_filter.set_active(self.cfg["filter_enabled"])
        self._filter_handler = self.tray_filter.connect("toggled", self._tray_filter_toggled)
        menu.append(self.tray_filter)
        item("Rest my eyes now", lambda *_: self.engine.take_break_now("eye"))
        item("Take a stretch break now", lambda *_: self.engine.take_break_now("stretch"))
        self.tray_pause = item("Pause reminders for an hour", self._tray_pause)
        item("Today's screen time", lambda *_: self.show_window("today"))
        menu.append(Gtk.SeparatorMenuItem())
        item("Quit", self.quit_app)
        menu.show_all()

        ind = AppIndicator.Indicator.new(
            "well-being", self.icon_path, AppIndicator.IndicatorCategory.APPLICATION_STATUS)
        ind.set_status(AppIndicator.IndicatorStatus.ACTIVE)
        ind.set_title(APP_NAME)
        ind.set_menu(menu)
        ind.set_secondary_activate_target(menu.get_children()[0])
        self.tray = ind

    def _tray_filter_toggled(self, mi):
        self.cfg["filter_enabled"] = mi.get_active()
        self.cfg.save()
        self.engine.apply_now()
        if self.window:
            self.window.refresh()

    def _tray_pause(self, *_):
        self.engine.pause_reminders(0 if self.engine.reminders_paused else 60)

    def _sync_tray(self):
        if not self.tray:
            return
        if self.tray_filter.get_active() != self.cfg["filter_enabled"]:
            with self.tray_filter.handler_block(self._filter_handler):
                self.tray_filter.set_active(self.cfg["filter_enabled"])
        self.tray_pause.set_label("Resume reminders" if self.engine.reminders_paused
                                  else "Pause reminders for an hour")

    # ---- autostart -------------------------------------------------------

    @staticmethod
    def autostart_enabled():
        return os.path.exists(AUTOSTART)

    @staticmethod
    def set_autostart(enabled):
        if not enabled:
            if os.path.exists(AUTOSTART):
                os.remove(AUTOSTART)
            return
        launcher = os.path.join(ROOT, "well-being")
        os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
        with open(AUTOSTART, "w", encoding="utf-8") as fh:
            fh.write(
                "[Desktop Entry]\nType=Application\n"
                f"Name={APP_NAME}\n"
                "Comment=Blue light filter, breaks and reminders\n"
                f'Exec="{launcher}" --hidden\n'
                f"Icon={os.path.join(ROOT, 'data', 'well-being.svg')}\n"
                "X-GNOME-Autostart-enabled=true\nHidden=false\nNoDisplay=false\n")


def main(argv):
    hidden = "--hidden" in argv
    argv = [a for a in argv if a != "--hidden"]
    app = WellBeingApp(start_hidden=hidden)
    return app.run(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
