"""Pointer and glow of every app an agent uses right now. One process draws them all: it starts with the first app,
reads who owns what from the lock files and ends a second after the last app was given back."""
import ctypes, ctypes.wintypes as wt, math, os, time, zlib
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
from tool import (V, DEMO, LOCK_S, PALETTE, STATE_DIR, agent_color, dwm, g32, hands_off, hidden, k32, load_json, locked, overlay_name, panic,
                  pid_of, reap, rect, save_json, stack_above, u, vis_rect)

TICK = 0.05
u.MsgWaitForMultipleObjects.argtypes = [wt.DWORD, V, wt.BOOL, wt.DWORD, wt.DWORD]
u.DefWindowProcW.argtypes = [V, wt.UINT, wt.WPARAM, wt.LPARAM]
# The glow: strength (--s) 0.3, width (--w) 0.4, period (--t) 2 s.
GLOW_STRENGTH = 0.3
GLOW_WIDTH = 0.4
GLOW_PERIOD = 2.0
# (spread px, blur px, alpha, colour) from the two box-shadow layers of the HTML; first entry is the top layer.
GLOW_BASE = [(1.5, 0, .85, 'c'), (2, 10, .75, 'c'), (6, 28, .5, 'c'), (12, 64, .28, 'c'), (24, 130, .14, 'c')]
GLOW_HOT = [(2.5, 0, .95, 'h'), (4, 18, .8, 'h'), (10, 48, .55, 'c'), (22, 110, .25, 'c')]   # pulsing layer


def inset_layer(w, h, spread, blur, alpha, rgb):
    """CSS `inset 0 0 blur spread` as an RGBA layer: a blurred mask outside the spread-shrunk box."""
    sp = max(0, min(round(spread * GLOW_WIDTH), w // 2 - 1, h // 2 - 1))
    bl = blur * GLOW_WIDTH
    pad = int(3 * bl) + 2
    mask = Image.new('L', (w + 2 * pad, h + 2 * pad), 255)
    ImageDraw.Draw(mask).rectangle((pad + sp, pad + sp, pad + w - 1 - sp, pad + h - 1 - sp), fill=0)
    if bl > 0: mask = mask.filter(ImageFilter.GaussianBlur(bl / 2))
    a = mask.crop((pad, pad, pad + w, pad + h)).point([round(v * alpha * GLOW_STRENGTH) for v in range(256)])
    layer = Image.new('RGBA', (w, h), rgb + (0,)); layer.putalpha(a)
    return layer


def glow_layers(width, height, name):
    """Static parts of the glow for one window size: (::before base, ::after pulse layer), both non-premultiplied.
    Outer colour = the agent's pointer colour; the pulse core is a lighter tint of it."""
    c = agent_color(name); cols = {'c': c, 'h': tuple(min(255, round(v + (255 - v) * 0.25)) for v in c)}; out = []
    for parts in (GLOW_BASE, GLOW_HOT):
        im = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        for spread, blur, a, k in reversed(parts): im = Image.alpha_composite(im, inset_layer(width, height, spread, blur, a, cols[k]))
        out.append(im)
    return out


def glow_opacity():
    """CSS keyframes claude-pulse: 0.15 -> 1 -> 0.15 over GLOW_PERIOD, ease-in-out (sine)."""
    return 0.15 + 0.85 * (1 - math.cos(2 * math.pi * (time.monotonic() % GLOW_PERIOD) / GLOW_PERIOD)) / 2


def blend(op): return (ctypes.c_ubyte * 4)(0, 0, round(255 * op), 1)   # AC_SRC_OVER, opacity, AC_SRC_ALPHA


def layered(cls, title):
    """LAYERED | TRANSPARENT (click-through) | NOACTIVATE | TOOLWINDOW (no taskbar / Alt-Tab); not topmost: stack_above()
    keeps it right above its app, so it never shows on top of other apps. Visible to the user, absent from screenshots."""
    hw = u.CreateWindowExW(0x80000 | 0x20 | 0x8000000 | 0x80, cls, title, 0x80000000, 0, 0, 1, 1, None, None, k32.GetModuleHandleW(None), None)
    if not hw: raise OSError(f'no overlay window for {title}')
    u.SetWindowDisplayAffinity(hw, 0 if DEMO else 0x11); return hw


def paint(hw, im, op=1):
    """Hand a picture to Windows once; it keeps its own copy, so nothing of it stays in this process."""
    r, g, b, a = im.split(); m = ImageChops.multiply; raw = Image.merge('RGBA', (m(b, a), m(g, a), m(r, a), a)).tobytes()   # premultiplied BGRA
    sdc = u.GetDC(None); mdc = g32.CreateCompatibleDC(sdc); bits = V()
    bi = (ctypes.c_uint32 * 10)(40, im.width, (-im.height) & 0xFFFFFFFF, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)
    bmp = g32.CreateDIBSection(mdc, bi, 0, ctypes.byref(bits), None, 0); ok = False
    if bmp:
        old = g32.SelectObject(mdc, bmp); ctypes.memmove(bits, raw, len(raw))
        ok = u.UpdateLayeredWindow(hw, sdc, None, (ctypes.c_long * 2)(*im.size), mdc, (ctypes.c_long * 2)(0, 0), 0, blend(op), 2)
        g32.SelectObject(mdc, old); g32.DeleteObject(bmp)
    g32.DeleteDC(mdc); u.ReleaseDC(None, sdc)
    if not ok: raise OSError('cannot draw the overlay')


class Arrow:
    """Live, visible stand-in for the virtual mouse: arrow, the agent's name and its task."""
    S, HOT = 48, 12  # arrow area, arrow tip offset inside it

    def __init__(self, name): self.name, self.hw, self.key, self.up = name, layered('vuiPointer', 'vui pointer: ' + name), None, 0

    def picture(self, task, ring):
        o = self.HOT
        try: font, small = ImageFont.truetype('segoeuib.ttf', 11), ImageFont.truetype('segoeui.ttf', 11)
        except OSError: font = small = ImageFont.load_default()
        task = task if len(task) <= 60 else task[:59] + '…'
        label = self.name.split(' #')[0]
        d = ImageDraw.Draw(Image.new('RGBA', (1, 1)))
        tw, kw = d.textlength(label, font=font), d.textlength(task, font=small) if task else 0
        im = Image.new('RGBA', (int(max(self.S, o + 27 + tw, o + 27 + kw)), self.S + (18 if task else 0))); d = ImageDraw.Draw(im); col = agent_color(self.name)
        d.rounded_rectangle((o + 13, o + 15, o + 23 + tw, o + 31), radius=8, fill=col + (235,))   # name tag
        d.text((o + 18, o + 16), label, font=font, fill=(255, 255, 255, 255))
        if task:   # what the agent is using the app for
            d.rounded_rectangle((o + 13, o + 34, o + 23 + kw, o + 50), radius=6, fill=(24, 24, 27, 215))
            d.text((o + 18, o + 35), task, font=small, fill=(255, 255, 255, 255))
        if ring: d.ellipse((o - 11, o - 11, o + 11, o + 11), fill=(255, 140, 0, 90), outline=(255, 140, 0, 230), width=2)
        d.polygon([(o + x, o + y) for x, y in [(0, 0), (0, 17), (4, 13), (7, 20), (10, 19), (7, 12), (12, 12)]],
                  fill=(255, 140, 0, 255) if ring else col + (255,), outline=(255, 255, 255, 255))
        return im

    def draw(self, task):
        key = (task, time.monotonic() < self.up)   # the flash stays visible after short clicks
        if key != self.key: paint(self.hw, self.picture(*key)); self.key = key


class App:
    """What is drawn for one app: glow, pulse and pointer. The pulse is a window of its own: both pictures are handed to
    Windows once per size, after that only the pulse's opacity changes."""
    def __init__(self, pid):
        self.pid, self.glow, self.pulse = pid, layered('vuiBorder', f'vui border: {pid}'), layered('vuiBorder', f'vui pulse: {pid}')
        self.arrow = self.size = self.d = self.stamp = self.rel = None; self.shown = False; self.checked = 0

    def windows(self): return [w for w in (self.glow, self.pulse, self.arrow and self.arrow.hw) if w]

    def close(self):
        for w in self.windows(): u.DestroyWindow(w)

    def read(self, path):
        """False when nobody uses the app any more."""
        s = os.stat(path); stamp = (s.st_mtime_ns, s.st_size, s.st_ino)
        if stamp != self.stamp:
            d = load_json(path)
            if d is None: return True   # being replaced right now
            if self.d and (d.get('pos'), d.get('hwnd')) != (self.d.get('pos'), self.d.get('hwnd')): self.rel = None
            self.d, self.stamp = d, stamp
        d = self.d; h = d.get('hwnd')
        if not (d.get('agent') and d.get('pointer') and h): return False
        if time.time() - d.get('ts', 0) >= LOCK_S: reap(); return False   # its agent is gone: the app belongs to the user again
        return bool(u.IsWindow(h)) and pid_of(h)[0] == self.pid

    def unstick(self, path):
        """A system dialog opened or the app hangs: faked focus would keep it stuck."""
        h = self.d['hwnd']
        if self.d.get('idle') or time.monotonic() - self.checked < 0.5: return
        self.checked = time.monotonic()
        if u.IsWindowEnabled(h) and not u.IsHungAppWindow(h): return
        with locked():
            d = load_json(path)
            if d: hands_off(self.pid, d); save_json(path, d)

    def draw(self):
        h, name = self.d['hwnd'], self.d['pointer']
        if hidden(h):   # minimized or on another desktop
            if self.shown: [u.ShowWindow(w, 0) for w in self.windows()]; self.shown = False
            return
        r = vis_rect(h); size = (r.right - r.left, r.bottom - r.top, name); first = not self.shown
        if size[0] <= 0 or size[1] <= 0: return
        if size != self.size: [paint(w, im, op) for w, im, op in zip((self.glow, self.pulse), glow_layers(*size), (1, glow_opacity()))]; self.size = size
        else: u.UpdateLayeredWindow(self.pulse, None, None, None, None, None, 0, blend(glow_opacity()), 2)
        for w in (self.pulse, self.glow): stack_above(w, h, r.left, r.top, first)
        self.shown = True
        if self.arrow and (self.arrow.name != name or not self.d.get('show', True)): u.DestroyWindow(self.arrow.hw); self.arrow = None
        if not self.d.get('show', True): return
        fresh = first or not self.arrow; self.arrow = self.arrow or Arrow(name); self.arrow.draw(self.d.get('task') or '')
        q = rect(h); p = self.rel or self.d.get('pos') or ((q.right - q.left) // 2, (q.bottom - q.top) // 2)
        stack_above(self.arrow.hw, h, int(q.left + p[0]) - Arrow.HOT, int(q.top + p[1]) - Arrow.HOT, fresh)


def serve():
    k32.CreateMutexW.restype = V; k32.CreateMutexW.argtypes = [V, wt.BOOL, wt.LPCWSTR]
    one = k32.CreateMutexW(None, False, overlay_name())
    if not one or k32.GetLastError() == 183: return   # another one draws already

    class WNDCLASS(ctypes.Structure):
        _fields_ = [('style', wt.UINT), ('proc', V), ('cls', ctypes.c_int), ('wnd', ctypes.c_int), ('inst', V),
                    ('icon', V), ('cursor', V), ('bg', V), ('menu', wt.LPCWSTR), ('name', wt.LPCWSTR)]
    k32.GetModuleHandleW.restype = V; k32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
    for c in ('vuiPointer', 'vuiBorder'):
        u.RegisterClassW(ctypes.byref(WNDCLASS(0, ctypes.cast(u.DefWindowProcW, V).value, 0, 0, k32.GetModuleHandleW(None), None, None, None, None, c)))
    apps = {}; msg = wt.MSG(); hot = False; tried = 0; used = time.monotonic()

    def look():
        """Match apps with the lock files: new ones appear, given back ones go."""
        alive = set()
        for e in os.scandir(STATE_DIR):
            if not e.name.endswith('.json') or not e.name[:-5].isdigit(): continue
            pid = int(e.name[:-5]); known = pid in apps
            try:
                if not known and not used_by_agent(e.path): continue
                a = apps.get(pid) or App(pid)
                if a.read(e.path): apps[pid] = a; alive.add(pid); a.unstick(e.path)
                elif not known: a.close()
            except FileNotFoundError: pass
        for pid in set(apps) - alive: apps.pop(pid).close()

    idle = {}
    def used_by_agent(path):
        """Files of apps nobody uses stay until those apps end: read each only when it changed."""
        t = os.stat(path).st_mtime_ns
        if idle.get(path) == t: return False
        d = load_json(path) or {}
        if d.get('agent') and time.time() - d.get('ts', 0) < LOCK_S: return True
        idle[path] = t; return False

    while True:
        while u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
            m, a = msg.message, next((a for a in apps.values() if a.arrow and a.arrow.hw == msg.hWnd), None)
            if m == 0x312: panic()   # WM_HOTKEY Ctrl+Alt+F12
            elif m == 0x8000 and a: q = rect(a.d['hwnd']); a.rel = (ctypes.c_int32(msg.wParam).value - q.left, ctypes.c_int32(msg.lParam).value - q.top)
            elif m == 0x8001 and a: a.arrow.up = time.monotonic() + (30 if msg.wParam else 0.15)
            else: u.DispatchMessageW(ctypes.byref(msg))
        look()
        for a in apps.values():
            try: a.draw()
            except OSError: a.size = None   # try again next time
        now = time.monotonic()
        if apps: used = now
        elif now - used > 1:
            with locked():   # an agent that takes an app right now either is seen here or starts a new overlay
                look()
                if not apps: k32.CloseHandle(one); return
        if not hot and now - tried > 1: tried = now; hot = bool(u.RegisterHotKey(None, 1, 0x4003, 0x7B))
        u.MsgWaitForMultipleObjects(0, None, False, round(TICK * 1000), 0x4FF)   # wakes at once when the pointer moves
