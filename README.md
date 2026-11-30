# Well Being

A calm, lightweight helper for Linux that looks after your eyes and body at the computer.

**[⬇ Download for Linux Mint, Ubuntu and Debian (.deb, 20 KB)](https://github.com/mountarien/well-being/releases/download/v1.0.0/well-being_1.0.0_all.deb)**

Double-click the downloaded file and choose **Install Package**. See [Install](#install) for other options.

- **Blue light filter.** Warms the screen in the evening, from daylight white down to candlelight. Choose the warmth on a strip of real colour temperatures (6500 K to 1900 K) with familiar lamps marked along it.
- **Eye breaks.** Follows the 20-20-20 rule: every 20 minutes, a quiet full-screen countdown asks you to look about 6 metres away for 20 seconds.
- **Stretch breaks.** Every 50 minutes it asks you to stand up and move for 5 minutes, with a short suggestion each time.
- **Reminders.** Gentle notifications to drink water, check your posture and blink, plus a bedtime wind-down that makes the screen as warm as it goes.
- **Today.** Shows how long you used the screen, hour by hour, for today and the last seven days.

It runs quietly from the panel. Only time you actually spend using the computer counts, and if you step away for 5 minutes, that counts as a break.

![The Light page, with the colour temperature strip](docs/screenshots/light.png)

| Breaks | Reminders |
|---|---|
| ![Breaks page](docs/screenshots/breaks.png) | ![Reminders page](docs/screenshots/reminders.png) |

![An eye break](docs/screenshots/break.png)

## Install

### Linux Mint, Ubuntu, Debian (easiest)

1. Download [well-being_1.0.0_all.deb](https://github.com/mountarien/well-being/releases/download/v1.0.0/well-being_1.0.0_all.deb). Every version is also on the [releases page](https://github.com/mountarien/well-being/releases).
2. Double-click the file and choose **Install Package**. Or install it from a terminal:

   ```bash
   sudo apt install ./well-being_1.0.0_all.deb
   ```

3. Open **Well Being** from your applications menu. After the first launch it starts by itself each time you log in. You can turn that off on the Reminders page.

To remove it:

```bash
sudo apt remove well-being
```

### From source (any distribution)

You need Python 3 with PyGObject, GTK 3, libnotify and the X11 RandR and XScreenSaver libraries. On Debian and Ubuntu:

```bash
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-notify-0.7 gir1.2-ayatanaappindicator3-0.1 libxrandr2 libxss1
```

Then:

```bash
git clone https://github.com/mountarien/well-being.git
cd well-being
./install.sh
```

`install.sh` copies the app to `~/.local/share/well-being`, adds it to your menu and sets it to start when you log in. `./uninstall.sh` removes it. You can also run it straight from the folder with `./well-being`.

## Requirements

- **An X11 session**, such as Xfce, Cinnamon or MATE, or GNOME and KDE when they run on X11. The filter changes the screen colour through X11, so it does not work on Wayland. On a Wayland session, use your desktop's built-in night light instead.
- **Python 3.8 or newer.**

## How it works

- The filter sets the screen's colour ramps directly through the X11 RandR extension. Nothing extra such as redshift is needed.
- Colour temperatures follow the black-body curve. 6500 K leaves the screen untouched.
- The **Sunset to sunrise** schedule works out sun times from the latitude and longitude you enter. Like a phone's night light, it doesn't need a light sensor.
- Settings are saved in `~/.config/well-being/config.json` and screen time in `~/.local/share/well-being/stats.json`. Nothing is sent anywhere.

## Build the .deb yourself

```bash
./packaging/build-deb.sh
```

The package is written to `dist/`.

## License

MIT. See [LICENSE](LICENSE).
