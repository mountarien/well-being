"""Thin ctypes bindings for the two X11 features we need.

* RandR CRTC gamma ramps: tint and dim every screen (the blue light filter).
* XScreenSaver idle time: how long since the last keyboard/mouse input.

Using libX11 directly keeps the app free of extra packages such as redshift.
"""

import ctypes
from ctypes import POINTER, c_char_p, c_int, c_ulong, c_ushort, c_void_p


class _XRRScreenResources(ctypes.Structure):
    _fields_ = [
        ("timestamp", c_ulong),
        ("configTimestamp", c_ulong),
        ("ncrtc", c_int),
        ("crtcs", POINTER(c_ulong)),
        ("noutput", c_int),
        ("outputs", POINTER(c_ulong)),
        ("nmode", c_int),
        ("modes", c_void_p),
    ]


class _XRRCrtcGamma(ctypes.Structure):
    _fields_ = [
        ("size", c_int),
        ("red", POINTER(c_ushort)),
        ("green", POINTER(c_ushort)),
        ("blue", POINTER(c_ushort)),
    ]


class _XScreenSaverInfo(ctypes.Structure):
    _fields_ = [
        ("window", c_ulong),
        ("state", c_int),
        ("kind", c_int),
        ("til_or_since", c_ulong),
        ("idle", c_ulong),
        ("eventMask", c_ulong),
    ]


def _load(name):
    try:
        return ctypes.cdll.LoadLibrary(name)
    except OSError:
        return None


_x11 = _load("libX11.so.6")
_xrr = _load("libXrandr.so.2")
_xss = _load("libXss.so.1")

if _x11:
    _x11.XOpenDisplay.restype = c_void_p
    _x11.XOpenDisplay.argtypes = [c_char_p]
    _x11.XDefaultRootWindow.restype = c_ulong
    _x11.XDefaultRootWindow.argtypes = [c_void_p]
    _x11.XFlush.argtypes = [c_void_p]
    _x11.XFree.argtypes = [c_void_p]
    _x11.XCloseDisplay.argtypes = [c_void_p]

if _xrr:
    _xrr.XRRGetScreenResourcesCurrent.restype = POINTER(_XRRScreenResources)
    _xrr.XRRGetScreenResourcesCurrent.argtypes = [c_void_p, c_ulong]
    _xrr.XRRFreeScreenResources.argtypes = [POINTER(_XRRScreenResources)]
    _xrr.XRRGetCrtcGammaSize.restype = c_int
    _xrr.XRRGetCrtcGammaSize.argtypes = [c_void_p, c_ulong]
    _xrr.XRRAllocGamma.restype = POINTER(_XRRCrtcGamma)
    _xrr.XRRAllocGamma.argtypes = [c_int]
    _xrr.XRRSetCrtcGamma.argtypes = [c_void_p, c_ulong, POINTER(_XRRCrtcGamma)]
    _xrr.XRRFreeGamma.argtypes = [POINTER(_XRRCrtcGamma)]

if _xss:
    _xss.XScreenSaverAllocInfo.restype = POINTER(_XScreenSaverInfo)
    _xss.XScreenSaverQueryInfo.restype = c_int
    _xss.XScreenSaverQueryInfo.argtypes = [c_void_p, c_ulong, POINTER(_XScreenSaverInfo)]


class X11:
    """One private X connection used for gamma and idle queries."""

    def __init__(self):
        self.dpy = None
        if _x11:
            self.dpy = _x11.XOpenDisplay(None)
        self.root = _x11.XDefaultRootWindow(self.dpy) if self.dpy else 0
        self._ss_info = _xss.XScreenSaverAllocInfo() if (self.dpy and _xss) else None

    @property
    def can_tint(self):
        return bool(self.dpy and _xrr)

    @property
    def can_detect_idle(self):
        return bool(self._ss_info)

    def idle_seconds(self):
        """Seconds since the last keyboard or mouse input (0 if unknown)."""
        if not self._ss_info:
            return 0.0
        if not _xss.XScreenSaverQueryInfo(self.dpy, self.root, self._ss_info):
            return 0.0
        return self._ss_info.contents.idle / 1000.0

    def set_gamma(self, r, g, b, brightness=1.0):
        """Scale each colour channel of every active screen.

        r, g, b are multipliers in 0..1 (1 = untouched); brightness is 0..1.
        Returns the number of screens changed.
        """
        if not self.can_tint:
            return 0
        res = _xrr.XRRGetScreenResourcesCurrent(self.dpy, self.root)
        if not res:
            return 0
        changed = 0
        try:
            for i in range(res.contents.ncrtc):
                crtc = res.contents.crtcs[i]
                size = _xrr.XRRGetCrtcGammaSize(self.dpy, crtc)
                if size <= 1:
                    continue
                ramp = _xrr.XRRAllocGamma(size)
                if not ramp:
                    continue
                gr, gg, gb = ramp.contents.red, ramp.contents.green, ramp.contents.blue
                step = 1.0 / (size - 1)
                kr, kg, kb = r * brightness * 65535, g * brightness * 65535, b * brightness * 65535
                for j in range(size):
                    v = j * step
                    gr[j] = min(65535, int(v * kr))
                    gg[j] = min(65535, int(v * kg))
                    gb[j] = min(65535, int(v * kb))
                _xrr.XRRSetCrtcGamma(self.dpy, crtc, ramp)
                _xrr.XRRFreeGamma(ramp)
                changed += 1
        finally:
            _xrr.XRRFreeScreenResources(res)
            _x11.XFlush(self.dpy)
        return changed

    def reset_gamma(self):
        return self.set_gamma(1.0, 1.0, 1.0, 1.0)
