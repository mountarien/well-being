#!/usr/bin/env bash
# Build dist/well-being_<version>_all.deb for Debian, Ubuntu and Linux Mint.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="$(python3 -c "import sys; sys.path.insert(0, '$ROOT'); import wellbeing; print(wellbeing.__version__)")"
STAGE="$ROOT/build/deb"
OUT="$ROOT/dist/well-being_${VERSION}_all.deb"

rm -rf "$STAGE"
mkdir -p "$STAGE/DEBIAN" "$STAGE/usr/share/well-being" "$STAGE/usr/bin" \
         "$STAGE/usr/share/applications" "$STAGE/usr/share/icons/hicolor/scalable/apps" \
         "$STAGE/usr/share/doc/well-being" "$ROOT/dist"

cp -r "$ROOT/wellbeing" "$ROOT/data" "$ROOT/well-being" "$STAGE/usr/share/well-being/"
find "$STAGE" -name __pycache__ -type d -prune -exec rm -rf {} +
ln -s ../share/well-being/well-being "$STAGE/usr/bin/well-being"
cp "$ROOT/data/well-being.svg" "$STAGE/usr/share/icons/hicolor/scalable/apps/well-being.svg"
cp "$ROOT/LICENSE" "$STAGE/usr/share/doc/well-being/copyright"

cat > "$STAGE/usr/share/applications/well-being.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=Well Being
GenericName=Blue light filter and break reminders
Comment=Warm the screen at night, take eye and stretch breaks, drink water
Exec=well-being
Icon=well-being
Categories=Utility;
Keywords=blue light;night light;redshift;break;eye;health;
Terminal=false
StartupNotify=false
DESK

SIZE="$(du -sk "$STAGE/usr" | cut -f1)"
cat > "$STAGE/DEBIAN/control" <<CTRL
Package: well-being
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Installed-Size: $SIZE
Depends: python3 (>= 3.8), python3-gi, python3-gi-cairo, python3-cairo, gir1.2-gtk-3.0, gir1.2-notify-0.7, libx11-6, libxrandr2, libxss1
Recommends: gir1.2-ayatanaappindicator3-0.1, fonts-urw-base35, fonts-noto-core
Maintainer: mountarien <mountarien@users.noreply.github.com>
Homepage: https://github.com/mountarien/well-being
Description: Blue light filter, break reminders and screen time for Linux
 Well Being warms your screen in the evening to cut blue light, reminds you
 to rest your eyes (20-20-20 rule), stand up and stretch, drink water and
 check your posture, and shows how long you spent at the screen today.
 Works on X11 desktops such as Xfce, Cinnamon and MATE.
CTRL

cat > "$STAGE/DEBIAN/postinst" <<'POST'
#!/bin/sh
set -e
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
POST
chmod 755 "$STAGE/DEBIAN/postinst"

chmod 755 "$STAGE" "$STAGE/DEBIAN"
find "$STAGE/usr" -type d -exec chmod 755 {} +
find "$STAGE/usr" -type f -exec chmod 644 {} +
chmod 755 "$STAGE/usr/share/well-being/well-being"

dpkg-deb --root-owner-group --build "$STAGE" "$OUT" >/dev/null
echo "$OUT"
