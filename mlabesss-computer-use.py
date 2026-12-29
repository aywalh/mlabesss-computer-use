"""mlabesss Computer Use - test a native Windows app with a VIRTUAL mouse, keyboard and focus, and record its frames.

Frida hooks inside the target process only fake GetCursorPos/GetKeyState/GetForegroundWindow/GetFocus...;
the input itself is posted as WM_* messages. The user's real cursor, keyboard and focus are never touched.

PLAIN COMMANDS (start here; each one waits for the app and reports what is new on screen; join several with the word: then)
  look [text]  |  click "Label" [n]  |  click X Y  |  dclick, rclick, hover: same  |  type "text" [--into "Label"] [--clear] [--enter]
  set "Label" on|off  |  scroll down|up|left|right [n] [--on "Label" | --at X,Y]  |  scroll to "Label"  |  key ctrl+s [more]
  drag X1 Y1 X2 Y2  |  wait "text" [seconds]      TARGET only the first time, then the last window is used

  mlabesss-computer-use.py check                                   report tool availability (no target restrictions)
  mlabesss-computer-use.py testdata [dir]                          build synthetic test files (default %TEMP%\\vui-testdata)
  mlabesss-computer-use.py start <exe> [args..] [--size WxH] [--cwd dir]       launch in chosen cwd (default testdata; '{testdata}' in args is replaced),
                                                 place the window there without activating it
  mlabesss-computer-use.py place  TARGET [--size WxH] [--at x,y]   move a running window (x,y inside the allowed area or the main monitor)
  mlabesss-computer-use.py inspect TARGET [--filter text] [--all] [--json]   labelled controls: type, name, centre, state (no screenshot needed)
  mlabesss-computer-use.py shot   [out.png] TARGET [--scale 0.5] [--crop x,y,w,h]    screenshot of the window (no input at all)
  mlabesss-computer-use.py run    <scenario.json|'[json]'> TARGET [--dur s] [--out dir]
                                                 play scenario + record ~45 fps frames; a live pointer shows
                                                 the virtual mouse to the user (excluded from the frames)
  mlabesss-computer-use.py do     <steps.json|'[json]'> TARGET      computer-use style: perform steps now, no frames; the fake mouse
                                                 (hover, held button) stays for the next `do`. Reports what changed;
                                                 --shot [out.png] also saves the picture afterwards
  mlabesss-computer-use.py release TARGET                          end `do` mode: the app sees the real mouse/keyboard again
  mlabesss-computer-use.py agents [--json]                         shared board: which agent drives which app, task, window, mouse
  mlabesss-computer-use.py claim TARGET --task "text"              lock an app for this agent and say what it's for (also: --task on run/do)
  mlabesss-computer-use.py panic | resume                          emergency stop: hand every app back to the user (hotkey Ctrl+Alt+F12)
  mlabesss-computer-use.py pointer on|off [--all]                  live pointer overlay; run/do accept --no-pointer

Multi-agent: --agent NAME (or env VUI_AGENT) on run/do/release/pointer. Every agent has its own colored pointer with
a name tag and a matching glowing window border; one agent per app at a time (others get "busy"). Several agents can drive several apps in parallel:
put the windows side by side with `place TARGET --at x,y --size WxH`.
  mlabesss-computer-use.py analyze <dir> x0 y0 x1 y1               when a window-relative region starts/stops changing
  mlabesss-computer-use.py stop   TARGET                           WM_CLOSE (polite close)

TARGET = --hwnd H | --pid N | --proc name(.exe) | --title "substring"   (combinable; without --hwnd the largest
         matching window wins). Several apps in one call: --hwnd A,B or --pid N,M on shot/do/claim/release.
  mlabesss-computer-use.py windows --pid N|--proc name [--json]   list a process's windows: hwnd, title, rect, minimized (* = default pick)
Windows on every monitor can be used. To keep agents on one monitor, set VUI_MON="x0,y0,x1,y1" or put that into monitor.txt.
Scenario steps (window-relative px, title bar included; same frame as `shot`):
  ["move",x,y,ms] ["click",x,y] ["dclick",x,y] ["rclick",x,y] ["down"] ["up"] ["wheel",n(+down/-up)]
  ["mclick",x,y] ["hwheel",n(+right)] ["leave"]   clicks and wheels take a last argument "ctrl" / "shift" / "ctrl+shift"
  ["key","ctrl+t"] ["type","text"] ["wait",ms]
  ["clicktext","Label",nth]            click a control by its label (nth only when several match)
  ["clickuntil",x,y,"text",ms]         click again until that window or label appears
  ["waitfor","text",ms] ["waitidle",ms]   wait for a window/label, or until the picture stands still
  ["file","C:\\full\\path"]            fill in and confirm an open Windows file dialog
"""
import ctypes, ctypes.wintypes as wt, sys, os, re, time, json, glob, subprocess, threading, tempfile, random, struct, zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from PIL import Image, ImageStat, ImageChops, ImageDraw, ImageFont, ImageFilter
import math

for _s in (sys.stdout, sys.stderr):   # a pipe is cp1252 by default and dies on "ū" or an emoji in a window title
    if _s: _s.reconfigure(encoding='utf-8', errors='replace')
u = ctypes.windll.user32; g32 = ctypes.windll.gdi32
u.SetProcessDPIAware()
u.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
u.WindowFromPoint.argtypes = [wt.POINT]; u.WindowFromPoint.restype = wt.HWND
u.GetAncestor.restype = wt.HWND; u.GetForegroundWindow.restype = wt.HWND
u.GetClassLongPtrW.restype = ctypes.c_size_t
u.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
# 64-bit handles everywhere (default ctypes int truncates/overflows them)
V, I = ctypes.c_void_p, ctypes.c_int
u.FindWindowW.restype = V; u.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
u.GetDC.restype = V; u.GetDC.argtypes = [V]; u.ReleaseDC.argtypes = [V, V]
u.CreateWindowExW.restype = V
u.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, I, I, I, I, V, V, V, V]
u.SetWindowPos.argtypes = [V, V, I, I, I, I, wt.UINT]; u.ShowWindow.argtypes = [V, I]
u.UpdateLayeredWindow.argtypes = [V, V, V, V, V, V, wt.DWORD, V, wt.DWORD]
u.SetWindowDisplayAffinity.argtypes = [V, wt.DWORD]; u.DestroyWindow.argtypes = [V]
g32.CreateCompatibleDC.restype = V; g32.CreateCompatibleDC.argtypes = [V]
g32.CreateCompatibleBitmap.restype = V; g32.CreateCompatibleBitmap.argtypes = [V, I, I]
g32.CreateDIBSection.restype = V; g32.CreateDIBSection.argtypes = [V, V, wt.UINT, ctypes.POINTER(V), V, wt.DWORD]
g32.SelectObject.restype = V; g32.SelectObject.argtypes = [V, V]; g32.DeleteObject.argtypes = [V]; g32.DeleteDC.argtypes = [V]
g32.BitBlt.argtypes = [V, I, I, I, I, V, I, I, wt.DWORD]; g32.GetDIBits.argtypes = [V, V, wt.UINT, wt.UINT, V, V, wt.UINT]
u.SendMessageTimeoutW.argtypes = [V, wt.UINT, ctypes.c_size_t, V, wt.UINT, wt.UINT, V]
u.GetDlgItem.restype = V; u.GetDlgItem.argtypes = [V, I]; u.GetDlgCtrlID.argtypes = [V]
u.IsWindowEnabled.argtypes = [V]; u.IsHungAppWindow.argtypes = [V]; u.RegisterHotKey.argtypes = [V, I, wt.UINT, wt.UINT]
u.VkKeyScanW.argtypes = [wt.WCHAR]; u.VkKeyScanW.restype = ctypes.c_short
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)   # uia.py
def _area():
    """Where windows may be operated: VUI_MON or monitor.txt next to this script ("x0,y0,x1,y1"), otherwise every monitor."""
    s = os.environ.get('VUI_MON')
    if not s:
        try: s = open(os.path.join(HERE, 'monitor.txt'), encoding='utf-8').read()
        except OSError: pass
    if s and s.strip(): return tuple(map(int, s.split(','))), True
    x, y, w, h = (u.GetSystemMetrics(i) for i in (76, 77, 78, 79)); return (x, y, x + w, y + h), False


MON, MON_SET = _area()
TESTDATA = os.path.join(tempfile.gettempdir(), 'vui-testdata')
STATE_DIR = os.environ.get('VUI_STATE_DIR') or os.path.join(tempfile.gettempdir(), 'vui-state')   # per target pid: hook block address, owner agent, last pos
DEMO = os.environ.get('VUI_DEMO') == '1'   # let screen recorders see the pointer and the glow, for demo videos
LOCK_S = 60   # an agent owns a target until `release`, or this long after its last action
VK = {'ctrl': 0x11, 'shift': 0x10, 'alt': 0x12, 'win': 0x5B, 'esc': 0x1B, 'enter': 0x0D, 'back': 0x08, 'space': 0x20,
      'tab': 0x09, 'up': 0x26, 'down': 0x28, 'left': 0x25, 'right': 0x27, 'home': 0x24, 'end': 0x23, 'pgup': 0x21,
      'pgdn': 0x22, 'del': 0x2E, 'ins': 0x2D, 'escape': 0x1B, 'return': 0x0D, 'backspace': 0x08, 'delete': 0x2E,
      'insert': 0x2D, 'pageup': 0x21, 'pagedown': 0x22, 'apps': 0x5D, 'plus': 0xBB, '+': 0xBB, 'period': 0xBE, 'comma': 0xBC, 'minus': 0xBD, 'equals': 0xBB, **{f'f{i}': 0x6F + i for i in range(1, 13)}}
# step -> allowed argument kinds: n number, s text, m modifiers; after | optional
STEPS = {'move': 'nn|n', 'click': 'nn|m', 'dclick': 'nn|m', 'rclick': 'nn|m', 'mclick': 'nn|m', 'down': '', 'up': '', 'wheel': 'n|m',
         'hwheel': 'n|m', 'key': 's', 'type': 's', 'wait': 'n', 'leave': '', 'clicktext': 's|ns', 'scrollto': 's', 'set': 'ss', 'clickuntil': 'nns|n', 'waitfor': 's|n',
         'waitidle': '|n', 'file': 's'}
PANIC = os.path.join(STATE_DIR, 'panic.flag')   # set by `panic` / the hotkey: nobody drives anything until `resume`


class Stop(Exception):
    """A step could not be done: the remaining steps are skipped and reported."""


def parse_keys(combo):
    """'ctrl+shift+t', 'ctrl+.', 'ctrl++' -> virtual key codes. Punctuation goes through the keyboard layout (ord('.') is VK_DELETE)."""
    s = combo.lower(); parts = [p for p in s[:-1].split('+') if p] + ['+'] if s.endswith('+') else s.split('+'); out = []
    for p in parts:
        if p in VK: out.append(VK[p])
        elif len(p) == 1 and p.isascii() and p.isalnum(): out.append(ord(p.upper()))
        else:
            v = u.VkKeyScanW(p) if len(p) == 1 else -1
            if v == -1 or v >> 8 & 6: raise ValueError(f'unknown key {p!r} in {combo!r}')
            if v >> 8 & 1 and 0x10 not in out: out.append(0x10)
            out.append(v & 0xFF)
    return out


def alive(h, ms=1000):
    """Does the window's thread still handle messages?"""
    return bool(u.SendMessageTimeoutW(h, 0, 0, None, 2, ms, None))


@contextmanager
def locked(name='vui-state'):
    """Machine-wide mutex around read-check-write of the shared state; Windows frees it when the holder dies."""
    k = ctypes.windll.kernel32; k.CreateMutexW.restype = V; k.CreateMutexW.argtypes = [V, wt.BOOL, wt.LPCWSTR]
    k.WaitForSingleObject.argtypes = [V, wt.DWORD]; k.ReleaseMutex.argtypes = [V]; k.CloseHandle.argtypes = [V]
    m = k.CreateMutexW(None, False, 'Local\\' + name)
    if k.WaitForSingleObject(m, 30000) not in (0, 0x80): sys.exit('abort: the shared state is locked by another process')
    try: yield
    finally: k.ReleaseMutex(m); k.CloseHandle(m)


def load_json(f):
    try:
        with open(f) as fh: return json.load(fh)
    except (OSError, ValueError): return None


def save_json(f, d):
    """Swap the finished file in, so nobody ever reads a half-written one."""
    t = f'{f}.{os.getpid()}.tmp'
    with open(t, 'w') as fh: json.dump(d, fh)
    for i in range(100):
        try: return os.replace(t, f)
        except PermissionError: time.sleep(0.01)   # someone is reading it right now
    os.remove(t); raise OSError(f'cannot write {f}')


# ---------- processes, windows, guard ----------
def norm(n): return n.lower().removesuffix('.exe')


def procs():
    """(name, pid) of every process via a Toolhelp snapshot: instant, where tasklist can take 20+ s on a busy system."""
    class PE(ctypes.Structure):
        _fields_ = [('size', wt.DWORD), ('usage', wt.DWORD), ('pid', wt.DWORD), ('heap', ctypes.c_size_t), ('mod', wt.DWORD),
                    ('threads', wt.DWORD), ('ppid', wt.DWORD), ('prio', ctypes.c_long), ('flags', wt.DWORD), ('exe', ctypes.c_wchar * 260)]
    k = ctypes.windll.kernel32
    k.CreateToolhelp32Snapshot.restype = wt.HANDLE
    snap = k.CreateToolhelp32Snapshot(0x2, 0)   # TH32CS_SNAPPROCESS
    out, e = [], PE(); e.size = ctypes.sizeof(PE)
    ok = k.Process32FirstW(snap, ctypes.byref(e))
    while ok:
        out.append((norm(e.exe), e.pid)); ok = k.Process32NextW(snap, ctypes.byref(e))
    k.CloseHandle(snap)
    return out


def rect(h):
    r = wt.RECT(); u.GetWindowRect(h, ctypes.byref(r)); return r


def pid_of(h):
    p = wt.DWORD(); tid = u.GetWindowThreadProcessId(h, ctypes.byref(p)); return p.value, tid


def find_window(pids=None, title=None):
    hw = []
    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def cb(h, _):
        if (pids is None or pid_of(h)[0] in pids) and u.IsWindowVisible(h) and u.GetWindowTextLengthW(h) and not u.GetWindow(h, 4):
            t = ctypes.create_unicode_buffer(512); u.GetWindowTextW(h, t, 512)
            if title is None or title.lower() in t.value.lower(): hw.append(h)
        return True
    u.EnumWindows(cb, 0)
    area = lambda h: (lambda r: (r.right - r.left) * (r.bottom - r.top))(rect(h))
    return max(hw, key=area) if hw else None


def targets(a):
    """All windows the command addresses. --hwnd H[,H2..] picks exact windows (one process can have several with the
    same title; list them with `windows`); --pid N[,N2..] takes the largest visible window of each pid;
    --proc / --title as before (largest match). --pid together with --hwnd checks that each window belongs to a pid."""
    opt = lambda k: a[a.index(k) + 1] if k in a else None
    pid, proc, title, hw = opt('--pid'), opt('--proc'), opt('--title'), opt('--hwnd')
    if not (pid or proc or title or hw):   # no target given: the window this agent used last
        try: old, p = map(int, open(last_file(a), encoding='utf-8').read().split())
        except (OSError, ValueError): old = p = 0
        if old and u.IsWindow(old) and pid_of(old)[0] == p: return [old]
        sys.exit('need a target: --proc name | --title text | --pid N | --hwnd H (after the first command it is remembered)')
    pids = [int(p) for p in pid.split(',')] if pid else None
    if hw:
        hs = [int(x, 0) for x in hw.split(',')]
        for h in hs:
            if not u.IsWindow(h): sys.exit(f'no such window: --hwnd {h} (list them with: mlabesss-computer-use.py windows --pid N)')
            if pids and pid_of(h)[0] not in pids: sys.exit(f'window {h} belongs to pid {pid_of(h)[0]}, not {pid}')
        return hs
    ps = procs()
    if pids: return [find_window({p}, title) or sys.exit(f'no matching visible window for --pid {p}') for p in pids]
    return [find_window({p for n, p in ps if n == norm(proc)} if proc else None, title) or sys.exit('no matching visible window')]


def last_file(a): return os.path.join(STATE_DIR, 'last-' + re.sub(r'[^\w-]', '_', agent_name(a)) + '.txt')


def remember(a, h):
    with open(last_file(a), 'w', encoding='utf-8') as f: f.write(f'{int(h)} {pid_of(h)[0]}')


def target(a):
    hs = targets(a)
    if len(hs) > 1: sys.exit('this command takes one target window')
    return hs[0]


def windows(a):
    """Every visible top-level window of the matching processes: hwnd, pid, title, rect, minimized; * = default pick."""
    opt = lambda k: a[a.index(k) + 1] if k in a else None
    ps = procs(); names = {p: n for n, p in ps}
    pids = ({int(p) for p in opt('--pid').split(',')} if opt('--pid') else
            {p for n, p in ps if n == norm(opt('--proc'))} if opt('--proc') else None)
    title = opt('--title'); rows = []
    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def cb(h, _):
        if (pids is None or pid_of(h)[0] in pids) and u.IsWindowVisible(h) and u.GetWindowTextLengthW(h):
            t = ctypes.create_unicode_buffer(512); u.GetWindowTextW(h, t, 512)
            if title is None or title.lower() in t.value.lower(): rows.append((h, t.value))
        return True
    u.EnumWindows(cb, 0)
    picks = {find_window({p}) for p in {pid_of(h)[0] for h, _ in rows}}
    out = []
    for h, t in rows:
        r = rect(h); p = pid_of(h)[0]
        out.append(dict(hwnd=h, pid=p, app=names.get(p, '?'), title=t, rect=[r.left, r.top, r.right - r.left, r.bottom - r.top],
                        minimized=bool(u.IsIconic(h)), owned_popup=bool(u.GetWindow(h, 4)), default=h in picks))
    if '--json' in a: return print(json.dumps(out, indent=1))
    if not out: print('no visible windows')
    for w in out:
        print(f"{'*' if w['default'] else ' '} --hwnd {w['hwnd']:<10} {w['app']} --pid {w['pid']}  \"{w['title'][:50]}\"  "
              f"{w['rect'][0]},{w['rect'][1]} {w['rect'][2]}x{w['rect'][3]}" + ('  minimized' if w['minimized'] else '')
              + ('  (popup)' if w['owned_popup'] else ''))


def place(h, size=None, at=None):
    """at = (x, y) inside the allowed area, e.g. to put several apps side by side for parallel agents."""
    r = rect(h); w, hh = size or (r.right - r.left, r.bottom - r.top)
    x, y = at or (40, 40)
    m = MON if MON_SET else (0, 0, u.GetSystemMetrics(0), u.GetSystemMetrics(1))   # no area given: the main monitor
    w, hh = min(w, m[2] - m[0] - x), min(hh, m[3] - m[1] - y)
    u.ShowWindow(h, 4)  # SW_SHOWNOACTIVATE (also un-maximizes)
    u.SetWindowPos(h, 0, m[0] + x, m[1] + y, w, hh, 0x10)  # HWND_TOP so BitBlt sees it, SWP_NOACTIVATE
    r = rect(h); print(f'window at {r.left},{r.top} {r.right - r.left}x{r.bottom - r.top} (not activated)')


def popup_of(w, h):
    """w is a menu, dropdown or dialog that belongs to window h (own top-level window, same UI thread)."""
    if w == h or not u.IsWindowVisible(w) or pid_of(w) != pid_of(h): return False
    c = cls_of(w)
    if c in OVERLAYS: return False
    if c in ('#32768', 'ComboLBox'): return True
    o = u.GetWindow(w, 4)
    while o:
        if o == h: return True
        o = u.GetWindow(o, 4)
    return bool(u.GetWindowLongW(w, -16) & 0x80000000 and u.GetWindowLongW(w, -16) & 0xC00000 != 0xC00000)   # WS_POPUP without title bar


def popups(h):
    """Popups of h, topmost first."""
    out, w = [], u.GetTopWindow(None)
    while w:
        if popup_of(w, h) and not hidden(w): out.append(w)
        w = u.GetWindow(w, 2)
    return out


def inside(w, x, y):
    r = rect(w); return r.left <= x < r.right and r.top <= y < r.bottom


def hit(h, x, y):
    """The control a click at screen x,y must go to: popups of h first, then the deepest child. Does not ask Windows
    for the topmost window there, so it is right even while other apps cover the target."""
    w = next((p for p in popups(h) if inside(p, x, y) and not u.GetWindowLongW(p, -20) & 0x20), h)
    while True:
        c = u.GetWindow(w, 5)   # first child = top of the z-order
        while c:
            cn = cls_of(c).lower(); st = u.GetWindowLongW(c, -16)
            glass = u.GetWindowLongW(c, -20) & 0x20 or (st & 0xF == 7 and 'button' in cn) or ('static' in cn and not st & 0x100)   # group box, label
            if u.IsWindowVisible(c) and not glass and inside(c, x, y): break
            c = u.GetWindow(c, 2)
        if not c: return w
        w = c


def covered(h, raise_first=True):
    """How many visible windows lie above h and overlap it (any amount). Our own pointer overlay, click-through
    and cloaked (hidden by DWM) windows don't count. Raises h first (without activating) unless told not to."""
    if raise_first: u.SetWindowPos(h, 0, 0, 0, 0, 0, 0x1 | 0x2 | 0x10)  # HWND_TOP, NOSIZE|NOMOVE|NOACTIVATE
    r = rect(h); n = 0
    w = u.GetWindow(h, 3)  # GW_HWNDPREV: next window above
    while w:
        if u.IsWindowVisible(w) and not u.IsIconic(w):
            o = rect(w)
            cloaked = ctypes.c_int(0); dwm.DwmGetWindowAttribute(w, 14, ctypes.byref(cloaked), 4)  # DWMWA_CLOAKED
            ex = u.GetWindowLongW(w, -20)
            if (not cloaked.value and not ex & 0x20 and not popup_of(w, h) and o.right - o.left > 1 and o.bottom - o.top > 1
                    and o.left < r.right and o.right > r.left and o.top < r.bottom and o.bottom > r.top):
                n += 1
        w = u.GetWindow(w, 3)
    return n


def on_mon(h):
    r = rect(h) if MON_SET else vis_rect(h)   # a maximized window reaches 8 px over the edge
    return MON[0] <= r.left and r.right <= MON[2] and MON[1] <= r.top and r.bottom <= MON[3]


# ---------- overlays (pointer, glow) stacked right above their target ----------
dwm = ctypes.windll.dwmapi
dwm.DwmGetWindowAttribute.argtypes = [V, wt.DWORD, V, wt.DWORD]
u.GetWindow.restype = V; u.GetWindow.argtypes = [V, wt.UINT]; u.GetTopWindow.restype = V; u.GetTopWindow.argtypes = [V]
OVERLAYS = ('vuiPointer', 'vuiBorder')


def vis_rect(h):
    """Visible bounds (DWM extended frame); GetWindowRect also counts the invisible resize borders."""
    r = wt.RECT()
    return rect(h) if dwm.DwmGetWindowAttribute(h, 9, ctypes.byref(r), ctypes.sizeof(r)) else r


def hidden(h):
    """Minimized, invisible, or cloaked (other virtual desktop, suspended UWP)."""
    c = ctypes.c_int(0); dwm.DwmGetWindowAttribute(h, 14, ctypes.byref(c), 4)
    return not u.IsWindowVisible(h) or u.IsIconic(h) or bool(c.value)


def cls_of(w):
    c = ctypes.create_unicode_buffer(32); u.GetClassNameW(w, c, 32); return c.value


def stack_above(hw, h, x, y, show=False):
    """Move overlay hw to x,y and put it DIRECTLY above target h in the z-order: under every other window that lies
    above h. So it is only visible where h (and its rim) is visible and is never painted over another app,
    whether h is focused or not. Other vui overlays right above h are skipped (pointer and glow share the slot)."""
    w, mine = u.GetWindow(h, 3), False   # GW_HWNDPREV: next window above
    while w and cls_of(w) in OVERLAYS:
        mine = mine or w == hw; w = u.GetWindow(w, 3)
    top = u.GetWindowLongW(h, -20) & 8   # target is always-on-top itself
    r = rect(hw)
    if mine and not show and (r.left, r.top) == (x, y): return   # nothing moved
    if mine: after, f = 0, 0x4           # already in place: just move (SWP_NOZORDER)
    elif w and (top or not u.GetWindowLongW(w, -20) & 8): after, f = w, 0   # just below the window above h
    else: after, f = (-1 if top else -2), 0   # nothing (non-topmost) above h: top of its band
    u.SetWindowPos(hw, V(after), x, y, 0, 0, 0x1 | 0x10 | f | (0x40 if show else 0))   # NOSIZE|NOACTIVATE[|SHOW]


def owned(name):
    """(hwnd, task, window-relative pos) of the app the pointer `name` drives right now, from the lock files; None if idle."""
    now = time.time()
    for f in glob.glob(os.path.join(STATE_DIR, '*.json')):
        d = load_json(f)
        if not d: continue
        h = d.get('hwnd')
        if (d.get('agent') and d.get('pointer') == name and h and now - d.get('ts', 0) < LOCK_S
                and u.IsWindow(h) and pid_of(h)[0] == int(os.path.basename(f)[:-5])):
            return h, d.get('task') or '', d.get('pos')
    return None


# ---------- synthetic test data ----------
def testdata(d=TESTDATA):
    """Only generated files: nothing is copied from the user's own folders."""
    random.seed(1)
    for i in range(12):
        s = os.path.join(d, f'Folder {i + 1:02d}', 'sub'); os.makedirs(s, exist_ok=True)
        open(os.path.join(s, 'a.txt'), 'w').write('test\n')
    for n, t in (('notes.txt', 'Lorem ipsum dolor sit amet.\n' * 20), ('readme.md', '# Test\n\n- one\n- two\n'),
                 ('data.csv', 'a,b,c\n' + ''.join(f'{i},{i * 2},{i * 3}\n' for i in range(100))),
                 ('config.json', json.dumps({'name': 'test', 'items': list(range(20))}, indent=2))):
        open(os.path.join(d, n), 'w').write(t)
    for i in range(1, 201):
        p = os.path.join(d, f'file_{i:03d}.txt')
        if not os.path.exists(p): open(p, 'w').write('x' * random.randint(1, 5000))
    img = os.path.join(d, 'Images'); os.makedirs(img, exist_ok=True)
    for i in range(6):
        a, b = [tuple(random.randrange(256) for _ in range(3)) for _ in range(2)]
        im = Image.new('RGB', (640, 400)); dr = ImageDraw.Draw(im)
        for y in range(400): dr.line([(0, y), (640, y)], fill=tuple(int(a[k] + (b[k] - a[k]) * y / 399) for k in range(3)))
        dr.ellipse((200 + i * 20, 100, 440 + i * 20, 300), outline=(255, 255, 255), width=6)
        im.save(os.path.join(img, f'test_image_{i + 1}.{"png" if i % 2 else "jpg"}'))
    print('testdata ok:', d)
    return d


def start(a):
    size = tuple(map(int, a[a.index('--size') + 1].split('x'))) if '--size' in a else None
    cwd = a[a.index('--cwd') + 1] if '--cwd' in a else TESTDATA
    rest = [x for i, x in enumerate(a[1:], 1) if x not in ('--size', '--cwd', '--force') and a[i - 1] not in ('--size', '--cwd')]
    if not rest: sys.exit('usage: mlabesss-computer-use.py start <exe> [args..]')
    exe = rest[0]
    if not os.path.isdir(TESTDATA): testdata()
    me = norm(os.path.basename(exe)); before = {q for n, q in procs() if n == me}   # other instances (parallel agents)
    p = subprocess.Popen([exe] + [x.replace('{testdata}', TESTDATA) for x in rest[1:]], cwd=cwd)
    h = None
    for _ in range(75):  # launcher stubs exit and hand over to another pid -> fall back to NEW processes of that exe
        time.sleep(0.2)
        h = find_window({p.pid}) or find_window({q for n, q in procs() if n == me} - before)
        if h: break
    if not h: sys.exit('started, but no window appeared (packaged/UWP apps: start them yourself, then use place)')
    time.sleep(0.5); place(h, size); print(f'pid {pid_of(h)[0]}  (use --pid {pid_of(h)[0]})')


# ---------- frames ----------
def grab_box(box):
    """BitBlt just this screen region (ImageGrab all_screens copies the whole desktop -> ~13 fps)."""
    x, y, w, h = box[0], box[1], box[2] - box[0], box[3] - box[1]
    sdc = u.GetDC(0); mdc = g32.CreateCompatibleDC(sdc); bmp = g32.CreateCompatibleBitmap(sdc, w, h)
    g32.SelectObject(mdc, bmp); g32.BitBlt(mdc, 0, 0, w, h, sdc, x, y, 0x00CC0020)
    bi = (ctypes.c_uint32 * 10)(40, w, (-h) & 0xFFFFFFFF, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4)
    g32.GetDIBits(mdc, bmp, 0, h, buf, bi, 0)
    g32.DeleteObject(bmp); g32.DeleteDC(mdc); u.ReleaseDC(0, sdc)
    return Image.frombuffer('RGB', (w, h), buf, 'raw', 'BGRX', 0, 1)


def grab_pw(h, pops=True):
    """The window's OWN content via PrintWindow(PW_RENDERFULLCONTENT): works while it is covered and can never
    contain another window, so it is the private-safe way to capture when something lies on top."""
    r = rect(h); w, hh = r.right - r.left, r.bottom - r.top
    vp = ctypes.c_void_p   # 64-bit handles: without argtypes ctypes truncates them to int
    u.GetWindowDC.restype = vp; g32.CreateCompatibleDC.restype = vp; g32.CreateCompatibleBitmap.restype = vp
    g32.CreateCompatibleDC.argtypes = [vp]; g32.CreateCompatibleBitmap.argtypes = [vp, ctypes.c_int, ctypes.c_int]
    g32.SelectObject.argtypes = [vp, vp]; u.PrintWindow.argtypes = [vp, vp, ctypes.c_uint]
    g32.GetDIBits.argtypes = [vp, vp, ctypes.c_uint, ctypes.c_uint, vp, vp, ctypes.c_uint]
    g32.DeleteObject.argtypes = [vp]; g32.DeleteDC.argtypes = [vp]; u.ReleaseDC.argtypes = [vp, vp]
    wdc = u.GetWindowDC(h); mdc = g32.CreateCompatibleDC(wdc); bmp = g32.CreateCompatibleBitmap(wdc, w, hh)
    g32.SelectObject(mdc, bmp); done = u.PrintWindow(h, mdc, 2)
    bi = (ctypes.c_uint32 * 10)(40, w, (-hh) & 0xFFFFFFFF, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * hh * 4)
    g32.GetDIBits(mdc, bmp, 0, hh, buf, bi, 0)
    g32.DeleteObject(bmp); g32.DeleteDC(mdc); u.ReleaseDC(h, wdc)
    if not done: raise OSError('the window did not hand out its picture')
    im = Image.frombuffer('RGB', (w, hh), buf, 'raw', 'BGRX', 0, 1)
    if pops:   # menus, dropdowns and dialogs are windows of their own: paste them where they are
        im = im.copy()
        for p in reversed(popups(h)):
            q = rect(p)
            try: im.paste(grab_pw(p, False), (q.left - r.left, q.top - r.top))
            except (OSError, ValueError): pass
    return im


PW_MODE = '--pw' in sys.argv   # capture with PrintWindow: own content only, so coverage doesn't matter


def blank(im): return all(a == b for a, b in im.getextrema())


def picture(h, allow=False):
    """(image, note). Screen copy while the window is free; its own content (PrintWindow) when something covers it. The
    window is only raised when neither works, so taking a picture does not disturb what the user has on top."""
    if u.IsIconic(h): raise OSError('the window is minimized; use `place` first')
    if not alive(h, 3000): raise OSError('the app does not respond right now')
    if not PW_MODE and (allow or not covered(h, False)):
        r = rect(h); im = grab_box((r.left, r.top, r.right, r.bottom))
        if allow or not covered(h, False): return im, ''
    im = grab_pw(h)
    if not blank(im): return im, '' if PW_MODE else ', covered: own content'
    if PW_MODE: return im, ', EMPTY: this app does not support --pw'
    if covered(h): raise OSError('another window covers the target and the app gives no picture of its own; no screenshot taken')
    time.sleep(0.1); r = rect(h); im = grab_box((r.left, r.top, r.right, r.bottom))
    if covered(h, False): raise OSError('a window moved over the target while grabbing; screenshot discarded')
    return im, ', raised'


def save_shot(a, h, path):
    """--crop x,y,w,h and --scale 0.5 keep the picture (and its token cost) small; the note says how to convert back."""
    opt = lambda k: a[a.index(k) + 1] if k in a else None
    im, note = picture(h, '--allow-covered' in a); size = f'{im.width}x{im.height}'
    if opt('--crop'):
        x, y, w, hh = map(int, opt('--crop').split(',')); im = im.crop((x, y, min(x + w, im.width), min(y + hh, im.height))); note += f', crop: add {x},{y}'
    if opt('--scale'):
        k = float(opt('--scale')); im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS); note += f', scale {k}: divide by {k} first'
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True); im.save(path)
    print(f'{path}  (--hwnd {h}, {size}{note})')


def changed(a, b):
    """(share of pixels, bbox) that differ between two pictures of the same window; None if they cannot be compared."""
    if a is None or b is None or a.size != b.size: return None
    df = ImageChops.difference(a, b).convert('L').point(lambda v: 255 if v > 8 else 0)
    return df.histogram()[255] / (a.width * a.height), df.getbbox()


def quick(h):
    """Own content for comparing before/after; None when the app gives none."""
    try:
        if u.IsWindow(h) and not u.IsIconic(h) and alive(h, 500):
            im = grab_pw(h); return None if blank(im) else im
    except OSError: pass


FRAME = re.compile(r'\d{3,}_\d{4,}ms\.png$')   # only files with this name are ours to read or delete


def analyze(d, box):
    prev = None; first = last = None
    for f in sorted((f for f in glob.glob(os.path.join(d, '*.png')) if FRAME.match(os.path.basename(f))),
                    key=lambda f: int(os.path.basename(f).split('_')[0])):
        t = int(os.path.basename(f).split('_')[1][:-6])
        im = Image.open(f).convert('RGB').crop(box)
        mean = tuple(round(v) for v in ImageStat.Stat(im).mean)
        if prev is None: print(f'{t:5d}ms  start   mean {mean}')
        else:
            df = ImageChops.difference(im, prev).convert('L').point(lambda v: 255 if v > 4 else 0)
            n = df.histogram()[255]
            if n:
                first = t if first is None else first; last = t
                print(f'{t:5d}ms  changed {n:6d}px  mean {mean}  bbox {df.getbbox()}')
        prev = im
    print(f'-> changes from {first}ms to {last}ms ({last - first}ms, +-1 frame)' if first is not None else '-> no change in that region')


# ---------- virtual input ----------
# Hooks are installed ONCE per target process and never unloaded (the install script is eternalized): unloading
# Interceptor.replace hooks crashed winit/egui apps (c0000005 in freed Frida code, then c000041d) even after
# revert+flush+grace. Runs only flip a shared state block, so teardown can't race a thread inside a hook.
# The block address lives in env var VUI_HOOK_STATE="pid:addr" of the target (pid check: children inherit env).
STATE_JS = r'''
const k32 = Process.getModuleByName('kernel32.dll');
const ABI = Process.arch === 'ia32' ? 'stdcall' : 'default';
const getEnv = new NativeFunction(k32.getExportByName('GetEnvironmentVariableW'), 'uint32', ['pointer', 'pointer', 'uint32'], ABI);
const setEnv = new NativeFunction(k32.getExportByName('SetEnvironmentVariableW'), 'int', ['pointer', 'pointer'], ABI);
const NAME = Memory.allocUtf16String('VUI_HOOK_STATE');
function findState() {
  const b = Memory.alloc(256); if (getEnv(NAME, b, 120) === 0) return null;
  const [pid, addr] = b.readUtf16String().split(':'); return parseInt(pid) === Process.id ? ptr(addr) : null;
}
'''
INSTALL = STATE_JS + r'''
let installed = false;
if (findState() === null) {
  // layout: +0 on, +1 hasFake, +4 x, +8 y, +16 top hwnd, +24 focus hwnd, +32.. key states[256], +288 hwnd under the mouse, +296 hook version, +297 button-up fetched, +298 key-down fetched, +299 app reports mouse messages, +300 fake moves are marked, +301 button-down fetched
  const S = Memory.alloc(512); S.writeByteArray(new Array(512).fill(0)); S.add(296).writeU8(2);
  const on = () => S.readU8() !== 0, hasFake = () => S.add(1).readU8() !== 0, key = vk => S.add(32 + (vk & 255)).readU8() !== 0;
  const u32 = Process.getModuleByName('user32.dll'); const done = new Set();
  function hook(name, ret, args, fn) {
    let f; try { f = u32.getExportByName(name); } catch (e) { return; }
    if (done.has(f.toString())) return; done.add(f.toString());   // aliases (GetPhysicalCursorPos == GetCursorPos)
    const orig = new NativeFunction(f, ret, args, ABI);
    Interceptor.replace(f, new NativeCallback(function (...a) { return on() ? fn(orig, ...a) : orig(...a); }, ret, args, ABI));
  }
  const pos = (orig, p) => { if (!hasFake()) return orig(p); p.writeS32(S.add(4).readS32()); p.add(4).writeS32(S.add(8).readS32()); return 1; };
  hook('GetCursorPos', 'int', ['pointer'], pos);
  hook('GetPhysicalCursorPos', 'int', ['pointer'], pos);
  hook('GetCursorInfo', 'int', ['pointer'], (orig, p) => {   // CURSORINFO.ptScreenPos sits after cbSize, flags, hCursor
    const r = orig(p); if (hasFake()) { const q = p.add(8 + Process.pointerSize); q.writeS32(S.add(4).readS32()); q.add(4).writeS32(S.add(8).readS32()); } return r; });
  hook('GetMessagePos', 'uint32', [], orig => !hasFake() ? orig() : (((S.add(8).readS32() & 0xFFFF) << 16) | (S.add(4).readS32() & 0xFFFF)) >>> 0);
  for (const n of ['GetKeyState', 'GetAsyncKeyState']) hook(n, 'int16', ['int'], (orig, vk) => key(vk) ? -32768 : 0);
  hook('GetKeyboardState', 'int', ['pointer'], (orig, p) => { for (let i = 0; i < 256; i++) p.add(i).writeU8(key(i) ? 0x80 : 0); return 1; });
  // pretend to be the active/focused window (many hovers only draw when focused); real focus stays where it is
  hook('GetForegroundWindow', 'pointer', [], () => S.add(16).readPointer());
  hook('GetActiveWindow', 'pointer', [], () => S.add(16).readPointer());
  hook('GetFocus', 'pointer', [], () => S.add(24).readPointer());
  // A clicked control calls SetFocus. Done for real in a background window, Windows activates the window in the middle of
  // the click (the app drops it) or even takes the foreground from the user. So the focus moves only virtually: both
  // controls get their messages, GetFocus answers +24, Windows itself changes nothing.
  {
    const fn = (n, ret, args) => new NativeFunction(u32.getExportByName(n), ret, args, ABI);
    const send = fn('SendMessageW', 'pointer', ['pointer', 'uint32', 'pointer', 'pointer']), enabled = fn('IsWindowEnabled', 'int', ['pointer']);
    const thread = fn('GetWindowThreadProcessId', 'uint32', ['pointer', 'pointer']);
    hook('SetFocus', 'pointer', ['pointer'], (orig, w) => {
      const me = Process.getCurrentThreadId(), prev = S.add(24).readPointer();
      if (!w.isNull() && (thread(w, NULL) !== me || !enabled(w))) return orig(w);
      if (prev.equals(w)) return prev;
      S.add(24).writePointer(w);
      if (!prev.isNull() && thread(prev, NULL) === me) send(prev, 8, w, NULL);
      if (!w.isNull() && S.add(24).readPointer().equals(w)) send(w, 7, prev, NULL);
      return prev; });
    hook('SetForegroundWindow', 'int', ['pointer'], () => 1);
    hook('SetActiveWindow', 'pointer', ['pointer'], () => S.add(16).readPointer());
  }
  // on mouse-up many buttons ask which window lies under the mouse; when another app covers the target the honest
  // answer is that app and the click is dropped. Answer with the control the fake mouse is on (+288).
  {
    const x64 = Process.pointerSize === 8, sig = x64 ? ['int64'] : ['int', 'int'];
    hook('WindowFromPoint', 'pointer', sig, (orig, a, b) => {
      const x = x64 ? int64(a).toNumber() << 0 : a, y = x64 ? int64(a).shr(32).toNumber() << 0 : b, w = S.add(288).readPointer();
      return hasFake() && !w.isNull() && x === S.add(4).readS32() && y === S.add(8).readS32() ? w : (x64 ? orig(a) : orig(a, b)); });
  }
  // TrackMouseEvent checks the REAL cursor and posts WM_MOUSELEAVE at once when it isn't over the window, which makes
  // winit/egui and classic Win32 drop the hover right after each fake move. Swallow the request while faking.
  hook('TrackMouseEvent', 'int', ['pointer'], () => 1);
  // TranslateMessage reads the REAL keyboard, so a posted Ctrl+B would also become the typed letter "b"
  // (File Pilot then types into its filter instead of running the shortcut). While fake Ctrl/Alt is held,
  // don't translate letters/digits; run() posts the matching control character itself.
  hook('TranslateMessage', 'int', ['pointer'], (orig, msg) => {
    const m = msg.add(Process.pointerSize).readU32(); 
    // A real mouse move in the middle of a fake click looks like "dragged off the button" and cancels it. Fake moves carry
    // a mark (removed here); while they do, moves without it come from the user's own mouse and are not for this app.
    if (m === 0x200 && S.add(300).readU8()) {
      const p = msg.add(Process.pointerSize * 2), v = p.readU32();
      if (v & 0x10000000) p.writeU32(v & 0xEFFFFFFF); else if (hasFake()) msg.add(Process.pointerSize).writeU32(0);
    }
    if (m >= 0x200 && m <= 0x209) { S.add(299).writeU8(1); if (m === 0x202 || m === 0x205 || m === 0x208) S.add(297).writeU8(1); else if (m !== 0x200) S.add(301).writeU8(1); }
    else if (m === 0x100 || m === 0x104) S.add(298).writeU8(1);
    const w = msg.add(Process.pointerSize * 2).readU32();
    if ((m === 0x100 || m === 0x104) && (key(0x11) || key(0x12))) return 1;   // any key: punctuation too (Ctrl+, must not type ",")
    return orig(msg);
  });
  setEnv(NAME, Memory.allocUtf16String(Process.id + ':' + S.toString()));
  installed = true;
}
rpc.exports = { installed() { return installed; }, state() { return findState().toString(); } };
'''
k32 = ctypes.windll.kernel32
k32.OpenProcess.restype = V; k32.WriteProcessMemory.argtypes = [V, V, ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.GetProcessTimes.argtypes = [V, V, V, V, V]; k32.CloseHandle.argtypes = [V]


def created(hp):
    t = (ctypes.c_uint64 * 4)(); k32.GetProcessTimes(hp, ctypes.byref(t, 0), ctypes.byref(t, 8), ctypes.byref(t, 16), ctypes.byref(t, 24))
    return t[0]


def locks():
    """(pid, data) of every app some agent drives right now (lock files of exited processes are removed here)."""
    for f in glob.glob(os.path.join(STATE_DIR, '*.json')):
        pid = int(os.path.basename(f)[:-5])
        d = load_json(f)
        if d is None: continue
        hp = k32.OpenProcess(0x1000, False, pid); alive = bool(hp) and created(hp) == d.get('created')
        if hp: k32.CloseHandle(hp)
        if not alive:
            try: os.remove(f)
            except OSError: pass
        elif d.get('agent'): yield pid, d


def hands_off(pid, d):
    """Give the app back to the real mouse and keyboard without being its owner: hooks to passthrough, held button up."""
    hp = k32.OpenProcess(0x0008 | 0x0020 | 0x1000, False, pid)
    if not hp: return
    try:
        if created(hp) != d.get('created') or not d.get('addr'): return
        n = ctypes.c_size_t(); at = int(d['addr'], 16)
        k32.WriteProcessMemory(hp, at, b'\0\0', 2, ctypes.byref(n)); k32.WriteProcessMemory(hp, at + 32, bytes(256), 256, ctypes.byref(n))
    finally: k32.CloseHandle(hp)
    w = d.get('last') or d.get('hwnd')
    if w and u.IsWindow(w) and pid_of(w)[0] == pid:
        for bit, m in ((1, 'lup'), (2, 'rup'), (16, 'mup')):
            if d.get('btn', 0) & bit: u.PostMessageW(w, WM[m], 0, 0)
        u.PostMessageW(w, WM['leave'], 0, 0)
    d.update(btn=0, idle=True)


def reap():
    """An agent that died or forgot `release` must not leave an app deaf to its user."""
    with locked():
        for pid, d in list(locks()):
            if time.time() - d.get('ts', 0) >= LOCK_S and not d.get('idle'):
                hands_off(pid, d); save_json(os.path.join(STATE_DIR, f'{pid}.json'), d)


def owner(h, agent):
    """Exit when another agent is using this app right now."""
    d = load_json(os.path.join(STATE_DIR, f'{pid_of(h)[0]}.json')) or {}
    if d.get('agent') not in (None, agent) and time.time() - d.get('ts', 0) < LOCK_S:
        sys.exit(f'busy: --hwnd {h} is used by agent "{d["agent"]}"' + (f' ({d["task"]})' if d.get('task') else '') + '. Nothing was touched.')


def panic():
    """Emergency stop: every app back to the user, all overlays gone, and nobody continues before `resume`."""
    os.makedirs(STATE_DIR, exist_ok=True); open(PANIC, 'w').close(); n = 0
    with locked():
        for pid, d in list(locks()):
            hands_off(pid, d); d.update(agent=None, task=None, pointer=None, pos=None)
            save_json(os.path.join(STATE_DIR, f'{pid}.json'), d); border(pid, on=False); n += 1
    for _, w in pointers(): Pointer(w).close()
    return n


def check_panic():
    if os.path.exists(PANIC): sys.exit('stopped: the user pressed the emergency stop. Ask the user; after their OK run: mlabesss-computer-use.py resume')


def board(as_json=False):
    """Shared board for all agents: who drives which app with which pointer, what for, since when, where its window
    and mouse are. One agent can drive several apps at once; each app then has its own pointer (claude, claude #2...)."""
    names = {p: n for n, p in procs()}; rows = []
    for pid, d in locks():
        now = time.time(); hw = d.get('hwnd'); title, win = '', None
        if hw and u.IsWindow(hw):
            b = ctypes.create_unicode_buffer(80); u.GetWindowTextW(hw, b, 80); title = b.value; r = rect(hw)
            win = [r.left, r.top, r.right - r.left, r.bottom - r.top]
        rows.append(dict(agent=d['agent'], pointer=d.get('pointer') or d['agent'], app=names.get(pid, '?'), pid=pid, title=title, task=d.get('task') or '',
                         since_s=int(now - d.get('since', now)), idle_s=int(now - d.get('ts', now)),
                         expired=now - d.get('ts', 0) >= LOCK_S, window=win, mouse=d.get('pos')))
    free = [n for n, _ in pointers() if n not in {r['pointer'] for r in rows}]
    if as_json: return print(json.dumps({'busy': rows, 'idle_agents': free}, indent=1))
    if not rows: print('no agent is driving an app right now')
    for r in sorted(rows, key=lambda r: (r['agent'], r['pointer'])):
        w = f"window {r['window'][0]},{r['window'][1]} {r['window'][2]}x{r['window'][3]}" if r['window'] else 'window ?'
        print(f"{r['pointer']:<12} {r['app']} --pid {r['pid']}  \"{r['title'][:40]}\"  {w}  mouse {r['mouse']}"
              f"  since {r['since_s']}s, idle {r['idle_s']}s{' (lock expired)' if r['expired'] else ''}"
              + ('\n' + ' ' * 13 + 'task: ' + r['task'] if r['task'] else ''))
    if free: print('pointers without an app:', ', '.join(free))


def touch(h, agent):
    """`shot` counts as using the app: if this agent already owns it, refresh the lock so glow and pointer stay."""
    pid = pid_of(h)[0]; f = os.path.join(STATE_DIR, f'{pid}.json')
    with locked():
        d = load_json(f)
        if not d or d.get('agent') != agent or time.time() - d.get('ts', 0) >= LOCK_S or not d.get('pointer'): return
        d.update(ts=time.time(), hwnd=int(h)); save_json(f, d)
    border(pid, h, d['pointer']); pointer(d['pointer'])


def install(pid):
    """One Frida attach per target process: install the (eternal) hooks if needed, return the state block address."""
    import frida
    for left in (4, 3, 2, 1, 0):   # agents starting at the same moment race for Frida's helper file
        try: sess = frida.attach(pid); break
        except frida.PermissionDeniedError as e:
            if not left or 'frida-helper' not in str(e): raise
            time.sleep(0.5)
    err = lambda m, d: m['type'] == 'error' and print('hook error:', m.get('description'), file=sys.stderr)
    ins = sess.create_script(INSTALL); ins.on('message', err); ins.load(); api = ins.exports_sync
    try: addr = api.state()
    except Exception: sys.exit('abort: this app does not allow a virtual mouse (it blocks added code). Nothing was touched. For web pages use browser tools.')
    if api.installed(): ins.eternalize()   # hooks stay for the life of the target (idle = passthrough)
    else: ins.unload()                     # hooks were already there; this script holds none
    sess.detach(); return addr


class State:
    """The hook state block inside the target, written with WriteProcessMemory: no Frida after the one-time install,
    so an action costs microseconds (computer-use style `do` calls) and many agents can drive many apps at once.
    Also an owner lock: one agent per target. Cache %TEMP%/vui-state/<pid>.json, keyed by process creation time."""
    def __init__(self, pid):
        self.h = k32.OpenProcess(0x0008 | 0x0010 | 0x0020 | 0x1000, False, pid)   # VM_OPERATION | VM_READ | VM_WRITE | QUERY_LIMITED
        if not self.h: sys.exit('abort: cannot open the target process (elevated app?). Nothing was touched.')
        os.makedirs(STATE_DIR, exist_ok=True); self.f = os.path.join(STATE_DIR, f'{pid}.json'); self.pid = pid
        t = created(self.h)
        with locked(f'vui-install-{pid}'):   # two agents must not hook the same process twice
            self.d = load_json(self.f) or {}
            if self.d.get('created') != t: self.d = {'created': t, 'addr': install(pid)}; self.save()   # new process
        self.addr = int(self.d['addr'], 16)

    def save(self): save_json(self.f, self.d)

    def claim(self, agent, task=None, h=None):
        """Lock the app for this agent and publish what it does (shared board: `mlabesss-computer-use.py agents`)."""
        with locked():   # check and take in one go: two agents asking at the same moment cannot both win
            self.d = load_json(self.f) or self.d; o = self.d.get('agent')
            if o and o != agent and time.time() - self.d.get('ts', 0) < LOCK_S:
                t = self.d.get('task')
                sys.exit(f'busy: agent "{o}" is driving this app' + (f' ({t})' if t else '') +
                         f' until it runs `release` or {LOCK_S}s idle. Nothing was touched. See who does what: mlabesss-computer-use.py agents')
            if o != agent or not self.d.get('pointer'):   # one pointer per app: claude, claude #2, claude #3 ...
                mine = {d.get('pointer') for pid, d in locks() if d.get('agent') == agent and pid != self.pid}
                self.d['pointer'] = next(n for n in (agent if i == 1 else f'{agent} #{i}' for i in range(1, 99)) if n not in mine)
            if o != agent: self.d.update(since=time.time(), task=None, pos=None, btn=0, cap=None, kt=None)
            if task: self.d['task'] = task[:120]
            if h: self.d['hwnd'] = int(h)
            self.d.update(agent=agent, ts=time.time(), idle=False); self.save()
        if h: border(self.pid, h, self.d['pointer'])

    def free(self):
        border(self.pid, on=False)
        p = self.d.get('pointer') or ''
        if ' #' in p:   # extra pointer of an agent with several apps: remove it; the agent's main pointer stays (always on)
            for n, w in pointers():
                if n == p: Pointer(w).close()
        with locked():
            hands_off(self.pid, self.d); self.d.update(agent=None, task=None, pointer=None, pos=None, cap=None, kt=None); self.save()

    def w(self, off, data):
        n = ctypes.c_size_t()
        if not k32.WriteProcessMemory(self.h, self.addr + off, data, len(data), ctypes.byref(n)): raise OSError('write to target failed')

    # same interface the Frida DRIVER had: layout +0 on, +1 hasFake, +4 x, +8 y, +16 top, +24 focus, +32 keys
    def focus(self, t, f): self.w(16, struct.pack('<QQ', t, f)); self.w(0, b'\x01')
    def focused(self):
        """Virtual focus as the app moved it; None when Windows has to be asked."""
        b = ctypes.create_string_buffer(300); n = ctypes.c_size_t(); k32.ReadProcessMemory.argtypes = [V, V, V, ctypes.c_size_t, V]
        ok = k32.ReadProcessMemory(self.h, self.addr, b, 300, ctypes.byref(n))
        return struct.unpack_from('<Q', b.raw, 24)[0] if ok and b.raw[0] and b.raw[296] == 2 else None
    def fetched(self):
        """(button-up fetched, key-down fetched, app reports mouse messages at all, moves marked, button-down fetched)"""
        b = ctypes.create_string_buffer(5); k32.ReadProcessMemory(self.h, self.addr + 297, b, 5, None); return tuple(map(bool, b.raw[:5]))
    def set(self, x, y): self.w(4, struct.pack('<ii', x, y)); self.w(1, b'\x01')
    def key(self, vk, down): self.w(32 + (vk & 255), b'\x01' if down else b'\x00')
    def release(self): self.w(0, b'\x00\x00'); self.w(32, bytes(256))


WM = dict(move=0x200, ldown=0x201, lup=0x202, ldbl=0x203, rdown=0x204, rup=0x205, wheel=0x20A, mdown=0x207, mup=0x208, hwheel=0x20E, leave=0x2A3,
          kdown=0x100, kup=0x101, char=0x102, activate=0x06, setfocus=0x07, killfocus=0x08)


class Pointer:
    """Live, visible stand-in for the virtual mouse: its own layered, click-through, never-activated window with the
    agent's name and current task. Excluded from capture (WDA_EXCLUDEFROMCAPTURE), so BitBlt frames don't contain it.
    It lives in its own background process (`mlabesss-computer-use.py pointer on`) and shows while its agent owns an app (lock file
    with this pointer name, not expired): stacked right above that app's window (never over other apps), at the last
    virtual mouse position, following window moves. Runs only post messages to its window (never block, never focus)."""
    S, HOT = 48, 12  # arrow area, arrow tip offset inside it

    def __init__(self, hw=None, name='claude'):
        self.hw, self.name = hw, name
        if hw is None:  # server: own the window on a thread
            ready = threading.Event()
            self.th = threading.Thread(target=self._loop, args=(ready,), daemon=True); self.th.start(); ready.wait(2)

    def _bitmaps(self, task=''):
        """(normal, pressed) premultiplied BGRA bitmaps + size: arrow, name tag and a task line below it."""
        o = self.HOT
        try: font, small = ImageFont.truetype('segoeuib.ttf', 11), ImageFont.truetype('segoeui.ttf', 11)
        except OSError: font = small = ImageFont.load_default()
        task = task if len(task) <= 60 else task[:59] + '…'
        label = self.name.split(' #')[0]
        d = ImageDraw.Draw(Image.new('RGBA', (1, 1)))
        tw, kw = d.textlength(label, font=font), d.textlength(task, font=small) if task else 0
        W, H = int(max(self.S, o + 27 + tw, o + 27 + kw)), self.S + (18 if task else 0)
        col = agent_color(self.name); out = []
        for ring in (False, True):
            im = Image.new('RGBA', (W, H)); d = ImageDraw.Draw(im)
            d.rounded_rectangle((o + 13, o + 15, o + 23 + tw, o + 31), radius=8, fill=col + (235,))   # name tag
            d.text((o + 18, o + 16), label, font=font, fill=(255, 255, 255, 255))
            if task:   # what the agent is using the app for
                d.rounded_rectangle((o + 13, o + 34, o + 23 + kw, o + 50), radius=6, fill=(24, 24, 27, 215))
                d.text((o + 18, o + 35), task, font=small, fill=(255, 255, 255, 255))
            if ring: d.ellipse((o - 11, o - 11, o + 11, o + 11), fill=(255, 140, 0, 90), outline=(255, 140, 0, 230), width=2)
            arrow = [(0, 0), (0, 17), (4, 13), (7, 20), (10, 19), (7, 12), (12, 12)]
            d.polygon([(o + x, o + y) for x, y in arrow], fill=(255, 140, 0, 255) if ring else col + (255,), outline=(255, 255, 255, 255))
            r, gg, b, a = im.split()  # UpdateLayeredWindow wants premultiplied BGRA
            pm = lambda c: ImageChops.multiply(c, a)
            out.append(Image.merge('RGBA', (pm(b), pm(gg), pm(r), a)).tobytes())
        return out, W, H

    def _loop(self, ready):
        k32 = ctypes.windll.kernel32
        class WNDCLASS(ctypes.Structure):
            _fields_ = [('style', wt.UINT), ('proc', V), ('cls', ctypes.c_int), ('wnd', ctypes.c_int), ('inst', V),
                        ('icon', V), ('cursor', V), ('bg', V), ('menu', wt.LPCWSTR), ('name', wt.LPCWSTR)]
        k32.GetModuleHandleW.restype = V
        wc = WNDCLASS(0, ctypes.cast(u.DefWindowProcW, V).value, 0, 0, k32.GetModuleHandleW(None), None, None, None, None, 'vuiPointer')
        u.RegisterClassW(ctypes.byref(wc))
        # LAYERED | TRANSPARENT (click-through) | NOACTIVATE | TOOLWINDOW (no taskbar / Alt-Tab); not topmost: it is
        # stacked right above the target instead, so it never shows on top of other apps
        hw = u.CreateWindowExW(0x80000 | 0x20 | 0x8000000 | 0x80, 'vuiPointer', 'vui pointer: ' + self.name, 0x80000000,
                               MON[0], MON[1], self.S, self.S, None, None, wc.inst, None)
        u.SetWindowDisplayAffinity(hw, 0 if DEMO else 0x11)  # WDA_EXCLUDEFROMCAPTURE: visible to the user, absent from BitBlt
        sdc = u.GetDC(None); mdc = g32.CreateCompatibleDC(sdc)
        src = (ctypes.c_long * 2)(0, 0); blend = (ctypes.c_ubyte * 4)(0, 0, 255, 1)  # AC_SRC_OVER, alpha 255, AC_SRC_ALPHA
        seen = [time.monotonic()]
        g = dict(task=None, bmp=None, old=None, pressed=0, rel=None, h=None, visible=False, miss=0)

        def render(task):
            imgs, W, H = self._bitmaps(task)
            bi = (ctypes.c_uint32 * 10)(40, W, (-H) & 0xFFFFFFFF, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)
            bits = V(); bmp = g32.CreateDIBSection(mdc, bi, 0, ctypes.byref(bits), None, 0)
            old = g32.SelectObject(mdc, bmp)
            if g['bmp']: g32.DeleteObject(g['bmp'])
            else: g['old'] = old
            g.update(task=task, bmp=bmp, bits=bits, imgs=imgs, size=(ctypes.c_long * 2)(W, H))

        def show(i):
            g['pressed'] = i; ctypes.memmove(g['bits'], g['imgs'][i], len(g['imgs'][i]))
            u.UpdateLayeredWindow(hw, sdc, None, g['size'], mdc, src, 0, blend, 2)  # ULW_ALPHA

        def update():   # every 50 ms and after each move: follow the owned app, or hide when there is none
            t = owned(self.name)
            if t: seen[0] = time.monotonic()
            elif time.monotonic() - seen[0] > 600: u.PostMessageW(hw, 0x8003, 0, 0)   # session is over: no leftover process
            if not t or hidden(t[0]):
                g['miss'] += 1   # a lock file mid-write reads as missing: wait a few ticks before hiding
                if g['visible'] and (g['miss'] > 4 or t): u.ShowWindow(hw, 0); g['visible'] = False
                return
            h, task, pos = t; g['miss'] = 0
            if h != g['h']: g.update(h=h, rel=None)
            if task != g['task']: render(task); show(g['pressed'])
            r = rect(h); p = g['rel'] or pos or ((r.right - r.left) // 2, (r.bottom - r.top) // 2)
            stack_above(hw, h, int(r.left + p[0]) - self.HOT, int(r.top + p[1]) - self.HOT, not g['visible']); g['visible'] = True

        render(''); show(0)
        self.hw = hw; ready.set()
        u.SetTimer(None, 0, 50, None)
        msg = wt.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x8000:  # WM_APP: virtual mouse at screen x,y -> remember it relative to the owned window
                x, y = ctypes.c_int32(msg.wParam).value, ctypes.c_int32(msg.lParam).value
                t = owned(self.name)
                if t: r = rect(t[0]); g.update(h=t[0], rel=(x - r.left, y - r.top))
                update()
            elif msg.message == 0x8001: show(msg.wParam)  # WM_APP+1: 0 normal, 1 pressed
            elif msg.message == 0x8003: break             # WM_APP+3: pointer off
            elif msg.message == 0x113: update()           # WM_TIMER
            else: u.TranslateMessage(ctypes.byref(msg)); u.DispatchMessageW(ctypes.byref(msg))
        u.DestroyWindow(hw); g32.SelectObject(mdc, g['old']); g32.DeleteObject(g['bmp']); g32.DeleteDC(mdc); u.ReleaseDC(None, sdc)

    def _post(self, m, w, l):
        if self.hw: u.PostMessageW(self.hw, m, w & 0xFFFFFFFF, l & 0xFFFFFFFF)

    def move(self, x, y): self._post(0x8000, x, y)

    def press(self, down):
        if down: self._post(0x8001, 1, 0)
        else: threading.Timer(0.15, self._post, (0x8001, 0, 0)).start()  # keep the flash visible after short clicks

    def close(self): self._post(0x8003, 0, 0)


PALETTE = [(20, 120, 255), (255, 140, 0), (250, 204, 21), (34, 197, 94), (236, 72, 153), (168, 85, 247),
           (6, 182, 212), (239, 68, 68), (132, 204, 22)]   # blue, orange, yellow, green, pink, purple, cyan, red, lime
COLOR_FILE = os.path.join(STATE_DIR, 'colors.reg')   # not *.json: locks() reads those as per-pid files


def agent_color(name):
    """One colour per agent (= per Claude session). Pointer, name tag and window glow all use it. A new agent gets the
    first palette colour no other active agent has, so concurrent sessions never share one. Names with ' #n' are the
    extra pointers of the same agent and keep its colour."""
    base = name.split(' #')[0]
    reg = load_json(COLOR_FILE) or {}
    if base in reg: return PALETTE[reg[base]]
    os.makedirs(STATE_DIR, exist_ok=True)
    with locked('vui-colors'):
        reg = load_json(COLOR_FILE) or {}; used = set(reg.values())
        if len(used) >= len(PALETTE):   # all colours taken: forget agents that hold no app any more
            active = {d.get('agent') for _, d in locks()}
            reg = {k: v for k, v in reg.items() if k in active}; used = set(reg.values())
        reg[base] = next((i for i in range(len(PALETTE)) if i not in used), zlib.crc32(base.encode()) % len(PALETTE))
        save_json(COLOR_FILE, reg)
    return PALETTE[reg[base]]


# The glow: strength (--s) 0.3, width (--w) 0.4, period (--t) 2 s.
GLOW_STRENGTH = 0.3
GLOW_WIDTH = 0.4
GLOW_PERIOD = 2.0
# (spread px, blur px, alpha, colour) from the two box-shadow layers of the HTML; first entry is the top layer.
GLOW_BASE = [(1.5, 0, .85, 'c'), (2, 10, .75, 'c'), (6, 28, .5, 'c'), (12, 64, .28, 'c'), (24, 130, .14, 'c')]
GLOW_HOT = [(2.5, 0, .95, 'h'), (4, 18, .8, 'h'), (10, 48, .55, 'c'), (22, 110, .25, 'c')]   # pulsing layer


def glow_colors(name):
    """Outer colour = the agent's pointer colour; the pulse core is a lighter tint of it."""
    c = agent_color(name)
    return c, tuple(min(255, round(v + (255 - v) * 0.25)) for v in c)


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
    """Static parts of the glow for one window size: (::before base, ::after pulse layer), both non-premultiplied."""
    c, hot = glow_colors(name); cols = {'c': c, 'h': hot}
    base = Image.new('RGBA', (width, height), (0, 0, 0, 0))
    for spread, blur, a, k in reversed(GLOW_BASE):
        base = Image.alpha_composite(base, inset_layer(width, height, spread, blur, a, cols[k]))
    pulse = Image.new('RGBA', (width, height), (0, 0, 0, 0))
    for spread, blur, a, k in reversed(GLOW_HOT):
        pulse = Image.alpha_composite(pulse, inset_layer(width, height, spread, blur, a, cols[k]))
    return base, pulse


def glow_opacity(t=None):
    """CSS keyframes claude-pulse: 0.15 -> 1 -> 0.15 over GLOW_PERIOD, ease-in-out (sine)."""
    ph = ((time.monotonic() if t is None else t) % GLOW_PERIOD) / GLOW_PERIOD
    return 0.15 + 0.85 * (1 - math.cos(2 * math.pi * ph)) / 2


def premultiplied(im):
    """BGRA bytes for UpdateLayeredWindow."""
    r, g, b, a = im.split(); m = ImageChops.multiply
    return Image.merge('RGBA', (m(b, a), m(g, a), m(r, a), a)).tobytes()


def border_window(pid):
    return u.FindWindowW('vuiBorder', f'vui border: {pid}')


def border(pid, h=None, name='claude', on=True):
    """One capture-excluded, non-activating border per owned target."""
    hw = border_window(pid)
    if not on:
        if hw: u.PostMessageW(hw, 0x8003, 0, 0)
        return
    if not hw and h:
        subprocess.Popen([os.path.join(os.path.dirname(sys.executable), 'pythonw.exe'), os.path.abspath(__file__),
                          'border', 'serve', str(pid), str(int(h)), name],
                         creationflags=0x8 | 0x200, close_fds=True, cwd=HERE)
        for _ in range(30):
            if border_window(pid): return
            time.sleep(0.05)
        print('border warning: overlay did not start', file=sys.stderr)


def serve_border(pid, h, name):
    """Follow the target until release, lock expiry, target exit or ownership change."""
    class WNDCLASS(ctypes.Structure):
        _fields_ = [('style', wt.UINT), ('proc', V), ('cls', ctypes.c_int), ('wnd', ctypes.c_int), ('inst', V),
                    ('icon', V), ('cursor', V), ('bg', V), ('menu', wt.LPCWSTR), ('name', wt.LPCWSTR)]
    k32.GetModuleHandleW.restype = V
    wc = WNDCLASS(0, ctypes.cast(u.DefWindowProcW, V).value, 0, 0, k32.GetModuleHandleW(None),
                  None, None, None, None, 'vuiBorder')
    u.RegisterClassW(ctypes.byref(wc))
    # A process-wide mutex prevents duplicate borders during concurrent starts.
    k32.CreateMutexW.restype = V
    k32.CreateMutexW.argtypes = [V, wt.BOOL, wt.LPCWSTR]
    mutex = k32.CreateMutexW(None, False, f'Local\\vui-border-{pid}')
    if not mutex: return
    if k32.GetLastError() == 183:
        k32.CloseHandle(mutex); return
    # not topmost: stack_above() keeps it right above the target, so other apps on top of the target hide it
    hw = u.CreateWindowExW(0x80000 | 0x20 | 0x8000000 | 0x80, 'vuiBorder', f'vui border: {pid}',
                           0x80000000, 0, 0, 1, 1, None, None, wc.inst, None)
    if not hw:
        k32.CloseHandle(mutex); return
    # second window for the pulse: both pictures are handed to Windows once per size, then only the pulse's opacity changes
    hp = u.CreateWindowExW(0x80000 | 0x20 | 0x8000000 | 0x80, 'vuiBorder', f'vui pulse: {pid}',
                           0x80000000, 0, 0, 1, 1, None, None, wc.inst, None)
    for w in (hw, hp): u.SetWindowDisplayAffinity(w, 0 if DEMO else 0x11)
    sdc = u.GetDC(None); geometry = None; shown = False; last_read = time.monotonic(); hot = False; ticks = 0
    blend = lambda op: ctypes.byref((ctypes.c_ubyte * 4)(0, 0, round(255 * op), 1))

    def upload(w, im, op):
        mdc = g32.CreateCompatibleDC(sdc); bits = V()
        bi = (ctypes.c_uint32 * 10)(40, im.width, (-im.height) & 0xFFFFFFFF, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)
        bmp = g32.CreateDIBSection(mdc, bi, 0, ctypes.byref(bits), None, 0)
        if not bmp: raise OSError('cannot allocate glow bitmap')
        old = g32.SelectObject(mdc, bmp); raw = premultiplied(im); ctypes.memmove(bits, raw, len(raw))
        ok = u.UpdateLayeredWindow(w, sdc, None, (ctypes.c_long * 2)(*im.size), mdc, (ctypes.c_long * 2)(0, 0), 0, blend(op), 2)
        g32.SelectObject(mdc, old); g32.DeleteObject(bmp); g32.DeleteDC(mdc)
        if not ok: raise OSError('cannot update glow overlay')

    state_path = os.path.join(STATE_DIR, f'{pid}.json')
    msg = wt.MSG()
    try:
        while u.IsWindow(h) and pid_of(h)[0] == pid:
            stop = False
            while u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                if msg.message in (0x8003, 0x12): stop = True; break
                if msg.message == 0x312: panic(); stop = True; break   # WM_HOTKEY Ctrl+Alt+F12
                u.TranslateMessage(ctypes.byref(msg)); u.DispatchMessageW(ctypes.byref(msg))
            if stop: break
            ticks += 1
            if not hot and ticks % 20 == 1: hot = bool(u.RegisterHotKey(hw, 1, 0x4003, 0x7B))   # one overlay holds it for all
            state = load_json(state_path)
            if state is not None: last_read = time.monotonic()
            else:
                if time.monotonic() - last_read > 0.5: break
                time.sleep(0.05); continue
            if not state.get('agent') or not state.get('pointer') or not state.get('hwnd'): break
            if time.time() - state.get('ts', 0) >= LOCK_S: reap(); break   # owner is gone: the app belongs to the user again
            if not state.get('idle') and ticks % 10 == 0 and (not u.IsWindowEnabled(int(state['hwnd'])) or u.IsHungAppWindow(int(state['hwnd']))):
                with locked():   # a system dialog opened or the app hangs: faked focus would keep it stuck
                    d = load_json(state_path)
                    if d: hands_off(pid, d); save_json(state_path, d)
            if state['pointer'] != name:
                name = state['pointer']; geometry = None
            h = int(state['hwnd'])
            if not u.IsWindow(h) or pid_of(h)[0] != pid: break
            r = vis_rect(h)   # any monitor; focused or not; covered parts are hidden by the z-order, not by hiding
            if hidden(h):
                if shown: u.ShowWindow(hw, 0); u.ShowWindow(hp, 0); shown = False
                time.sleep(0.05); continue
            width, height = r.right - r.left, r.bottom - r.top
            if width <= 0 or height <= 0: break
            if geometry != (width, height, name):
                base, pulse = glow_layers(width, height, name); geometry = (width, height, name)
                upload(hw, base, 1); upload(hp, pulse, glow_opacity())
            elif not u.UpdateLayeredWindow(hp, None, None, None, None, None, 0, blend(glow_opacity()), 2):
                raise OSError('cannot update glow overlay')
            stack_above(hp, h, r.left, r.top, not shown)
            stack_above(hw, h, r.left, r.top, not shown)
            shown = True
            time.sleep(0.05)
    finally:
        u.DestroyWindow(hw); u.DestroyWindow(hp); u.ReleaseDC(None, sdc); k32.CloseHandle(mutex)



def default_agent():
    """Each Claude Code or Codex session is its own agent, named after its session id. Set VUI_AGENT to override."""
    sid = os.environ.get('CLAUDE_CODE_SESSION_ID', '')
    if sid: return f'claude-{sid[:6]}'
    sid = os.environ.get('CODEX_THREAD_ID', '')   # its beginning is only a timestamp
    return f'codex-{sid[-6:]}' if sid else 'agent'


def agent_name(a):
    n = (a[a.index('--agent') + 1] if '--agent' in a else os.environ.get('VUI_AGENT') or default_agent()).strip()[:20]
    return n or default_agent()


def pointers():
    out = []
    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def cb(w, _):
        c = ctypes.create_unicode_buffer(32); u.GetClassNameW(w, c, 32)
        if c.value == 'vuiPointer':
            t = ctypes.create_unicode_buffer(64); u.GetWindowTextW(w, t, 64); out.append((t.value.removeprefix('vui pointer: '), w))
        return True
    u.EnumWindows(cb, 0); return out


def pointer(name='claude', on=True, quiet=False):
    """This agent's always-on pointer (own color + name tag); started if needed (detached pythonw, no console).
    on=False removes it ('*' = all agents)."""
    if not on:
        hit = [w for n, w in pointers() if name in ('*', n)]
        for w in hit: Pointer(w).close()
        return None if quiet else print(f'pointer off: {len(hit)}' if hit else 'no such pointer running')
    for n, w in pointers():
        if n == 'vui pointer': Pointer(w).close()   # pre-multi-agent pointer (no name): replace it
    hw = u.FindWindowW('vuiPointer', 'vui pointer: ' + name)
    if not hw:
        subprocess.Popen([os.path.join(os.path.dirname(sys.executable), 'pythonw.exe'), os.path.abspath(__file__), 'pointer', 'serve', name],
                         creationflags=0x8 | 0x200, close_fds=True, cwd=HERE)  # DETACHED_PROCESS | NEW_PROCESS_GROUP
        for _ in range(50):
            time.sleep(0.1); hw = u.FindWindowW('vuiPointer', 'vui pointer: ' + name)
            if hw: break
    return Pointer(hw) if hw else None


def load_scenario(s):
    """Checks every step before anything is touched, so a typo never leaves half a sequence behind."""
    try: sc = json.loads(s) if s.lstrip().startswith(('[', '{')) else json.load(open(s, encoding='utf-8'))
    except (OSError, ValueError) as e: sys.exit(f'cannot read the steps: {e}')
    sc = {'steps': sc} if isinstance(sc, list) else sc
    for st in sc['steps']:
        if not isinstance(st, list) or not st or st[0] not in STEPS: sys.exit(f'unknown step {st!r}; allowed: {sorted(STEPS)}')
        need, _, more = STEPS[st[0]].partition('|'); kinds = need + more; args = st[1:]
        ok = len(need) <= len(args) <= len(kinds) and all(
            isinstance(v, str) if k in 'sm' else isinstance(v, (int, float)) and not isinstance(v, bool) for k, v in zip(kinds, args))
        if not ok: sys.exit(f'wrong arguments in step {st!r}; see --help')
        try:
            if st[0] == 'key': parse_keys(st[1])
            for k, v in zip(kinds, args):
                if k == 'm': [MODS[m] for m in v.lower().split('+')]
        except (ValueError, KeyError) as e: sys.exit(f'step {st!r}: {e}')
        if st[0] == 'set' and st[2] not in ('on', 'off'): sys.exit(f'step {st!r}: say on or off')
        if st[0] == 'clicktext' and st[3:] and st[3] not in ('left', 'right', 'double', 'hover'): sys.exit(f'step {st!r}: left, right, double or hover')
        if st[0] == 'file' and not os.path.isabs(st[1]): sys.exit(f'step {st!r}: give the full path')
    return sc


MODS = {'ctrl': (0x11, 0xA2, 8), 'shift': (0x10, 0xA0, 4), 'alt': (0x12, 0xA4, 0)}   # key, left key, MK_ flag


def field_text(w):
    """Text of a classic edit field; None for other controls and for password fields."""
    c = cls_of(w).lower()
    if ('edit' not in c and 'scintilla' not in c) or u.GetWindowLongW(w, -16) & 0x20: return None
    n = ctypes.c_size_t()
    if not u.SendMessageTimeoutW(w, 0x0E, 0, None, 2, 1000, ctypes.byref(n)): return None
    b = ctypes.create_unicode_buffer(n.value + 1)
    return b.value if u.SendMessageTimeoutW(w, 0x0D, n.value + 1, b, 2, 1000, ctypes.byref(n)) else None


def front(h):
    """(controls the user could click right now, number of controls hidden behind an open dialog)."""
    import uia
    els = uia.controls([*popups(h), h]); return uia.Page(h).on_top(els)   # in this order: the page must know its controls first


def everything(h):
    """All visible controls, also those behind a dialog: much quicker than front()."""
    import uia
    return uia.controls([*popups(h), h])


def reachable(h, text, only=lambda e: True):
    """(controls labelled text that a click would really reach, all visible controls). Only the matches are checked."""
    import uia
    els = everything(h); page = uia.Page(h); fits = [e for e in els if only(e)]; hit = uia.match(fits, text)
    free = [e for e in hit[:8] if not page.cover(e, 0.3)]
    if hit and not free: free = uia.match(page.on_top(fits)[0], text); free = [e for e in free[:8] if not page.cover(e, 0.3)]   # a looser match inside the dialog
    return free, els


def useful(els): return [e for e in els if (e['name'] or e['value']) and e['rect'][2] > e['rect'][0]
                         and e['type'] not in ('titlebar', 'scrollbar', 'thumb', 'image', 'separator', 'window', 'pane', 'document')]


def line(e, r):
    x, y = (e['rect'][0] + e['rect'][2]) // 2 - r.left, (e['rect'][1] + e['rect'][3]) // 2 - r.top
    return (f"{e['type']:<9} {x},{y}  {e['name'][:70]!r}" + (f"  = {e['value'][:60]!r}" if e['value'] and e['type'] != 'link' and e['value'] != e['name'] else '')
            + ('' if e.get('checked') is None else '  [on]' if e['checked'] else '  [off]') + ('' if e['enabled'] else '  (disabled)') + ('  <focus>' if e['focus'] else ''))


def appeared(h, text):
    """A window of this app with that text in its title, or a control with that label."""
    import uia
    pid = pid_of(h)[0]; found = find_window({pid}, text)
    if found and found != h: return f'window --hwnd {found}'
    for p in popups(h):
        t = ctypes.create_unicode_buffer(256); u.GetWindowTextW(p, t, 256)
        if t.value and text.lower() in t.value.lower(): return f'window --hwnd {p}'
    return 'label' if uia.match(everything(h), text) else None


def describe(w):
    t = ctypes.create_unicode_buffer(80); u.GetWindowTextW(w, t, 80); return f'--hwnd {w} "{t.value or cls_of(w)}"'


def fill_file_dialog(h, path):
    """Type the path into the open Windows file dialog of h, check that it arrived, press Open/Save, wait until it closes."""
    end = time.time() + 30; dlg = None   # the first dialog of a process can take many seconds on a busy PC
    while time.time() < end and not dlg:
        dlg = next((w for w in [h, *popups(h)] if cls_of(w) == '#32770' and u.GetDlgItem(w, 1)), None)
        if not dlg: time.sleep(0.1)
    if not dlg: raise Stop('no Windows file dialog is open')
    edits = []
    while time.time() < end and not edits:   # the dialog builds its fields a moment after it appears
        @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
        def cb(w, _):
            if cls_of(w) == 'Edit' and u.GetDlgCtrlID(w) in (1148, 1001) and u.IsWindowVisible(w): edits.append(w)
            return True
        u.EnumChildWindows(V(dlg), cb, 0)
        if not edits: time.sleep(0.1)
    if not edits: raise Stop(f'no file name field found in {describe(dlg)}')
    e = edits[0]; time.sleep(0.2); raw = path.encode('utf-16-le')
    for _ in range(3):   # a dialog still loading its folder can swallow a character: read back, type again
        if not alive(e, 15000): raise Stop('the file dialog does not respond')
        u.SendMessageTimeoutW(e, 0xB1, 0, V(-1), 0, 15000, None)   # EM_SETSEL all; typed characters (not WM_SETTEXT) make the dialog notice
        for c in struct.unpack(f'<{len(raw) // 2}H', raw): u.SendMessageTimeoutW(e, WM['char'], c, None, 0, 15000, None)
        if field_text(e) == path: break
        time.sleep(0.5)
    else: raise Stop(f'the dialog shows {field_text(e)!r} instead of the path')
    before = set(popups(h)) | {dlg}
    u.PostMessageW(u.GetDlgItem(dlg, 1), 0xF5, 0, 0)   # BM_CLICK on Open / Save
    end = time.time() + 20
    while u.IsWindow(dlg) and u.IsWindowVisible(dlg):
        new = [w for w in popups(dlg) if w not in before and cls_of(w) == '#32770']
        if new: raise Stop(f'the dialog asks something: {describe(new[0])}')
        if time.time() > end: raise Stop(f'the file dialog stays open: {describe(dlg)}')
        time.sleep(0.1)
    while u.IsWindow(h) and h != dlg and not (u.IsWindowEnabled(h) and alive(h, 500)):   # closed, but the app takes no clicks yet
        new = [w for w in popups(h) if w not in before and cls_of(w) == '#32770']
        if new: raise Stop(f'the app asks something: {describe(new[0])}')
        if time.time() > end: raise Stop('the file dialog closed, but the app still takes no input')
        time.sleep(0.1)


def real_state():
    c = wt.POINT(); u.GetCursorPos(ctypes.byref(c)); return (c.x, c.y), u.GetForegroundWindow()


@contextmanager
def watchdog(seconds, api, what):
    """No call may hang forever on a frozen app: hand the app back (that usually unfreezes it) and end with exit code 3."""
    def bite():
        try:
            if api: api.free()
        finally: print(f'abort: {what} took longer than {seconds:.0f}s; the app was handed back to the user', flush=True); os._exit(3)
    t = threading.Timer(seconds, bite); t.daemon = True; t.start()
    try: yield
    finally: t.cancel()


def inspect(a):
    """Labelled controls with their centre in window pixels, ready for ["clicktext",...] or ["click",x,y]."""
    import uia
    h = target(a); flt = a[a.index('--filter') + 1].casefold() if '--filter' in a else ''; r = rect(h); touch(h, agent_name(a))
    with watchdog(30, None, 'reading the controls'):
        els, behind = (uia.controls([*popups(h), h]) and uia.elements([*popups(h), h]), 0) if '--all' in a else front(h)
    known = els if '--all' in a else useful(els); rows = [e for e in known if flt in (e['name'] + ' ' + (e['value'] or '')).casefold()]
    remember(a, h)
    for e in rows: e['at'] = [(e['rect'][0] + e['rect'][2]) // 2 - r.left, (e['rect'][1] + e['rect'][3]) // 2 - r.top]
    if '--json' in a: return print(json.dumps([{k: v for k, v in e.items() if k != 'rect'} for e in rows], ensure_ascii=False))
    for e in rows[:200]:
        print(line(e, r))
    if len(rows) > 200: print(f'... {len(rows) - 200} more; narrow it with --filter')
    if not known: print('no labelled controls (the app draws its own interface): use shot')
    elif not rows: print(f'nothing on screen contains {flt!r} ({len(known)} other controls are there). Closest: ' + (', '.join(map(repr, uia.similar(known, flt))) or 'none') + '. It may be scrolled away: scroll to "label"')
    if behind: print(f'({behind} controls behind the open dialog left out)')


def whats_new(h, old, wait=True, sure=False):
    """Waits until the app has reacted and its controls stand still, then tells what is new on the screen."""
    key = lambda e: (e['type'], e['name'], e['value'] if e['type'] != 'link' else None, e.get('checked'), e['enabled'])
    was = {key(e) for e in old}; t = time.time(); last = None
    while True:
        els = useful(everything(h)); now = {key(e) for e in els}
        if not wait or (now == last and (sure or now != was or time.time() - t > 2.5)) or time.time() - t > 6: break
        last = now; time.sleep(0.25)
    if not els and not old: return ['no labels in this app: check with --shot']
    new = [e for e in els if key(e) not in was]; r = rect(h); left = len(was - now)
    if not new: return [f'{left} controls disappeared, nothing new' if left else 'no control changed']
    return [f'new on screen ({left} others gone):'] + ['  ' + line(e, r) for e in new[:40]] + ([f'  ... {len(new) - 40} more: look'] if len(new) > 40 else [])


VALUE_OPTS = {'--hwnd', '--pid', '--proc', '--title', '--agent', '--task', '--scale', '--crop', '--into', '--on', '--at', '--shot'}
SIMPLE = ('click', 'dclick', 'rclick', 'hover', 'type', 'key', 'scroll', 'set', 'drag', 'wait')


def simple(a):
    """Plain commands, joined with the word `then`, and one report of what is new on the screen. Built on the steps of `do`."""
    parts = [[]]
    for w in a: parts.append([]) if w == 'then' else parts[-1].append(w)
    done = [plain_steps(p, a) for p in parts if p]; steps = sum((s for s, _ in done), []); opts = sum((o for _, o in done), [])
    if not run(['do', json.dumps(steps), *opts, '--look'], do=True, h=target(opts)): sys.exit(1)


def plain_steps(a, whole):
    if a[0] not in SIMPLE: sys.exit(f'{a[0]!r} cannot be used here; possible: {", ".join(SIMPLE)}')
    pos = []; opts = []; i = 1; cmd0 = a[0]
    while i < len(a):
        if a[i].startswith('--') and len(a[i]) > 2 and not (cmd0 == 'type' and i == 1 and a[i] not in VALUE_OPTS | {'--clear', '--enter'}):
            n = 2 if a[i] in VALUE_OPTS and i + 1 < len(a) and not (a[i] == '--shot' and a[i + 1].startswith('--')) else 1; opts += a[i:i + n]; i += n
        else: pos.append(a[i]); i += 1
    opt = lambda k: opts[opts.index(k) + 1] if k in opts else None; cmd = a[0]
    nums = lambda ts: [float(v) for v in re.split(r'[,\s]+', ' '.join(ts).strip())] if ts and re.fullmatch(r'[-\d.,\s]+', ' '.join(ts)) else None
    use = {'click': 'click "Label" [n] | click X Y', 'type': 'type "text" [--into "Label"] [--clear] [--enter]', 'key': 'key ctrl+s [more keys]',
           'scroll': 'scroll down|up|left|right [notches] [--on "Label" | --at X,Y] | scroll to "Label"', 'set': 'set "Label" on|off', 'drag': 'drag X1 Y1 X2 Y2', 'wait': 'wait "text" [seconds]'}
    def bad(): sys.exit('usage: ' + use.get(cmd, use['click'].replace('click', cmd)))
    def label(text, how='left', n=0): return ['clicktext', text, n, how]
    if not pos: bad()
    s = []
    if cmd in ('click', 'dclick', 'rclick', 'hover'):
        p = nums(pos)
        if p and len(p) == 2: s = [['move', *p]] if cmd == 'hover' else [[cmd, *p]]
        else: s = [label(pos[0], {'click': 'left', 'dclick': 'double', 'rclick': 'right', 'hover': 'hover'}[cmd], int(pos[1]) if len(pos) == 2 and pos[1].isdigit() else 0 if len(pos) == 1 else bad())]
    elif cmd == 'type':
        if opt('--into'): s = [label(opt('--into'))]
        if '--clear' in opts: s += [['key', 'ctrl+a'], ['key', 'del']]
        s += [['type', ' '.join(pos)]] + ([['key', 'enter']] if '--enter' in opts else [])
    elif cmd == 'key': s = [['key', k] for k in pos]
    elif cmd == 'set': s = [['set', *pos]] if len(pos) == 2 else bad()
    elif cmd == 'wait': s = [['waitfor', pos[0], float(pos[1]) * 1000 if len(pos) > 1 else 10000]]
    elif cmd == 'drag':
        p = nums(pos) or bad(); len(p) == 4 or bad(); s = [['move', *p[:2]], ['down'], ['move', *p[2:], 300], ['up']]
    elif cmd == 'scroll':
        r = rect(target([w for w in whole if w != 'then'])); s = [label(opt('--on'), 'hover')] if opt('--on') else [['move', *(nums([opt('--at')]) if opt('--at') else ((r.right - r.left) // 2, (r.bottom - r.top) // 2))]]
        n = int(pos[1]) if len(pos) > 1 and pos[1].isdigit() else 5
        if pos[0] == 'to' and len(pos) == 2: s += [['scrollto', pos[1]]]
        elif pos[0] in ('down', 'up', 'left', 'right'): s += [['hwheel' if pos[0] in ('left', 'right') else 'wheel', n if pos[0] in ('down', 'right') else -n]]
        else: bad()
    return s, opts


def run(a, do=False, h=None):
    """do=True: computer-use style single actions: no frames, and the fake cursor/hover stays until `release`."""
    sc = load_scenario(a[1]); h = h or target(a); agent = agent_name(a); steps = list(sc['steps'])
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    dur = float(opt('--dur', sc.get('dur', 1.5))); free_view = PW_MODE or '--allow-covered' in a
    if not on_mon(h): sys.exit(f'window is not fully inside the allowed area {MON}; run: mlabesss-computer-use.py place TARGET. If the user wants it operated where it is, set VUI_MON=x0,y0,x1,y1 around it.')
    if not alive(h, 3000): sys.exit('abort: the app does not respond right now. Nothing was touched.')
    if not u.IsWindowEnabled(h) and not (steps and steps[0][0] == 'file'):
        sys.exit('abort: a dialog blocks this window: ' + ', '.join(describe(w) for w in popups(h)) + '. Target the dialog, or use the "file" step.')
    if not do and not free_view and covered(h):
        sys.exit('abort: another window covers the target, frames would record it (maybe private). '
                 'Ask the user to move it, use --pw, or pass --allow-covered.')
    name = os.path.splitext(os.path.basename(a[1]))[0] if a[1].endswith('.json') else 'inline'
    out = opt('--out') or os.path.join(os.getcwd(), 'vui-out', name)
    r = rect(h); pid = pid_of(h)[0]; real0 = real_state()
    api = State(pid); api.claim(agent, opt('--task'), h)
    st = {'pos': None, 'btn': 0, 'cap': None, 'last': None, 'kt': None, 'mk': 0}; log = []; notes = []; failed = []
    if do: st.update({k: api.d.get(k) for k in ('pos', 'cap', 'last', 'kt')}, btn=api.d.get('btn', 0))   # carry on where the last `do` stopped
    halt = threading.Event()
    ptr = pointer(api.d['pointer']) if '--no-pointer' not in a else None
    if '--no-pointer' in a: pointer(api.d['pointer'], on=False, quiet=True)

    def nap(s):
        if halt.wait(s) or os.path.exists(PANIC): raise Stop('stopped')

    def lp(x, y): return ((int(y) & 0xFFFF) << 16) | (int(x) & 0xFFFF)

    def scr_pt():   # asks for the window position every time: it may have moved meanwhile
        q = rect(h); return int(q.left + st['pos'][0]), int(q.top + st['pos'][1])

    def under():  # deepest control at the fake point + client coords (button held -> keep "capture")
        sx, sy = scr_pt(); c = st['cap'] if st['btn'] and st['cap'] and u.IsWindow(st['cap']) else hit(h, sx, sy)
        o = wt.POINT(0, 0); u.ClientToScreen(c, ctypes.byref(o)); api.w(288, struct.pack('<Q', int(c))); st['last'] = int(c); return c, lp(sx - o.x, sy - o.y)

    def at(x, y):
        st['pos'] = (x, y); api.set(*scr_pt()); ptr and ptr.move(*scr_pt()); c, l = under()
        mark = api.focused() is not None and api.fetched()[2]   # current hooks, and the app passes its mouse messages through them
        if mark: api.w(300, b'\1')
        u.PostMessageW(c, WM['move'], st['btn'] | st['mk'] | (0x10000000 if mark else 0), l)
        if not mark and not st.get('primed') and not api.d.get('silent') and api.focused() is not None:   # first contact: let the app show how it reads the mouse
            st['primed'] = True; end = time.time() + 1.5
            while time.time() < end and not api.fetched()[2]: time.sleep(0.01)
            if api.fetched()[2]: at(x, y)

    def drain(c, what):
        """Wait until the app has handled the posted button-up (what=0), key-down (1) or button-down (4). Moving the fake mouse, letting go
        of a key or switching the hooks off earlier would make it judge the input with the wrong state. The hook reports what
        the app has fetched; round trips alone prove nothing (a busy app answers them before it fetches the click)."""
        t = time.time(); n = 0
        while time.time() - t < 10:
            seen = api.fetched()
            if seen[what]: alive(c, 300); return
            n += alive(c, 300); time.sleep(0.005)
            # shortcuts are often handled before the hook sees them; a few apps never report the mouse: do not wait for those
            if n >= 8 and time.time() - t > (0.15 if what == 1 else 10 if seen[2] else 0.1 if api.d.get('silent') else 1.5): break
        if what != 1 and n >= 8 and not seen[2]: api.d['silent'] = True

    def button(kind, down, msg=None):  # kind 'l', 'r' or 'm'
        vk, mk = {'l': (1, 1), 'r': (2, 2), 'm': (4, 16)}[kind]
        api.key(vk, down); ptr and ptr.press(down); c, l = under()
        st['btn'] = (st['btn'] | mk) if down else (st['btn'] & ~mk); st['cap'] = int(c) if st['btn'] else None
        if cls_of(c) == '#32768':   # native menu: its loop looks at the real cursor, so name the entry instead
            hm = ctypes.c_size_t(); u.SendMessageTimeoutW(c, 0x1E1, 0, None, 2, 500, ctypes.byref(hm))   # MN_GETHMENU
            u.MenuItemFromPoint.argtypes = [V, V, wt.POINT]; i = u.MenuItemFromPoint(None, hm.value, wt.POINT(*scr_pt()))
            if i >= 0: u.PostMessageW(c, 0x1ED if down else 0x1EF, i, 0)   # MN_BUTTONDOWN / MN_BUTTONUP
            return
        api.w(301 if down else 297, b'\0')
        u.PostMessageW(c, msg or WM[kind + ('down' if down else 'up')], st['btn'] | st['mk'], l)
        drain(c, 4 if down else 0)   # button state must not change while the app still handles the press

    @contextmanager
    def mods(text):   # hold ctrl/shift/alt during a click or wheel turn
        ms = [MODS[m] for m in text.lower().split('+')] if text else []
        for vk, left, flag in ms: api.key(vk, True); api.key(left, True); st['mk'] |= flag
        try:
            yield
            if ms: time.sleep(0.08)   # until the app has handled it
        finally:
            for vk, left, flag in ms: api.key(vk, False); api.key(left, False)
            st['mk'] = 0

    def click(x, y, kind='l', mod=None, double=False):
        with mods(mod):
            at(x, y); button(kind, True); time.sleep(0.03); button(kind, False)
            if double:
                time.sleep(0.05); c = under()[0]   # CS_DBLCLKS -> send WM_LBUTTONDBLCLK, else the app counts two downs itself
                button(kind, True, WM['ldbl'] if u.GetClassLongPtrW(c, -26) & 8 else None); time.sleep(0.03); button(kind, False)
        if kind == 'l' and 'edit' in cls_of(st['last']).lower(): st['kt'] = st['last']

    def refocus():
        """Keys go to the control that has the focus NOW: a click in the same `do` may have moved it."""
        alive(h, 500); f = api.focused()
        if f is None:   # hooks were off (or are from an older version): Windows knows the focus
            gti = (ctypes.c_uint32 * 18)(); gti[0] = ctypes.sizeof(gti)   # GUITHREADINFO: hwndFocus at byte 16 (x64)
            f = ctypes.c_size_t.from_buffer(gti, 16).value if u.GetGUIThreadInfo(pid_of(h)[1], ctypes.byref(gti)) else 0
        if f and (u.GetAncestor(f, 2) == h or popup_of(u.GetAncestor(f, 2), h)): st['kt'] = f
        if not st['kt'] or not u.IsWindow(st['kt']) or not u.IsWindowVisible(st['kt']): st['kt'] = int(h)
        api.focus(int(h), int(st['kt'])); return st['kt']

    def keys(combo):
        kt = refocus(); ks = parse_keys(combo)
        # left/right variants too: apps often ask GetKeyState(VK_LCONTROL) etc.
        side = {0x11: (0xA2,), 0x10: (0xA0,), 0x12: (0xA4,)}   # left keys only: a held right Alt reads as AltGr (= Ctrl+Alt)
        def state(k, down):
            api.key(k, down)
            for s in side.get(k, ()): api.key(s, down)
        # real scan codes in lParam (bits 16-23, extended bit 24): many apps map keys by scan code
        ext = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x5D}
        # with Alt held (and no Ctrl) Windows sends WM_SYSKEYDOWN/UP with the context bit (29) set, not WM_KEYDOWN
        sys_ = 0x12 in ks and 0x11 not in ks
        lk = lambda k: 1 | (u.MapVirtualKeyW(k, 0) << 16) | ((1 << 24) if k in ext else 0) | ((1 << 29) if sys_ else 0)
        down_msg, up_msg = (0x104, 0x105) if sys_ else (WM['kdown'], WM['kup'])
        api.w(298, b'\0')
        for k in ks: state(k, True); u.PostMessageW(kt, down_msg, k, lk(k))
        # Ctrl+letter: also the control character a real keyboard would give (Ctrl+B -> 0x02)
        if 0x11 in ks and 0x12 not in ks and ks[-1] in range(0x41, 0x5B): u.PostMessageW(kt, WM['char'], ks[-1] - 0x40, lk(ks[-1]))
        # keep the keys "held" until the app has processed the posted messages (it reads GetKeyState then)
        time.sleep(0.05); drain(kt, 1)
        for k in reversed(ks): state(k, False); u.PostMessageW(kt, up_msg, k, lk(k) | 0xC0000000)

    def read_field(kt):
        t = field_text(kt)
        if t is None and do:
            import uia
            t = uia.focused_value(h)
        return t

    def type_text(text):
        kt = refocus(); check = do and '--no-check' not in a; before = read_field(kt) if check else None
        raw = text.replace('\r\n', '\n').replace('\n', '\r').encode('utf-16-le')   # emoji = two units; Enter arrives as \r
        for i, c in enumerate(struct.unpack(f'<{len(raw) // 2}H', raw), 1):
            for _ in range(200):
                if u.PostMessageW(kt, WM['char'], c, 1): break
                nap(0.02)   # queue full
            else: raise Stop(f'the app takes no more text after {i - 1} characters')
            if not alive(kt, 3000): raise Stop(f'the app stopped responding after {i} characters')   # one round trip per character: never outrun the app
            nap(0.15 if i % 200 == 0 else 0.005) if i % 8 == 0 else None
        if before is None: 
            if check: notes.append('typed text cannot be read back here: check it in the picture')
            return
        flat = lambda t: re.sub(r'\s+', ' ', t or ''); end = time.time() + 5   # a busy app shows it late
        while time.time() < end:
            after = read_field(kt)
            if flat(text) in flat(after) and (after != before or flat(text) == flat(before)): st['sure'] = True; notes.append(f'text confirmed ({len(text)} characters)'); return
            time.sleep(0.1)
        raise Stop(f'text did not arrive completely: the field has {len(after or "")} characters, {len(text)} were typed. Look at the field before typing again')

    def settle(following=None):
        """After a click or key in `do`: a dialog or a busy app must not be kept stuck by the faked focus."""
        nap(0.05)
        if not alive(h, 500):
            api.release(); end = time.time() + 15
            while not alive(h, 500):
                if time.time() > end: raise Stop('the app does not respond; it was handed back to the user')
                nap(0.1)
            if u.IsWindow(h) and u.IsWindowEnabled(h): api.focus(int(h), int(st['kt'] or h)); st['pos'] and api.set(*scr_pt())
        if not u.IsWindow(h): return
        if not u.IsWindowEnabled(h):
            api.release()
            if following not in ('file', 'waitfor', 'wait'):
                nap(0.2); raise Stop('a dialog opened: ' + (', '.join(describe(w) for w in popups(h)) or 'not visible yet, see `windows`'))

    def wait_until(test, ms):
        end = time.time() + ms / 1000
        while True:
            v = test()
            if v or time.time() > end: return v
            nap(0.2)

    def still(ms):
        end = time.time() + ms / 1000; last = quick(h); since = time.time()
        while time.time() < end:
            nap(0.1); now = quick(h); d = changed(last, now)
            if d is None or d[0] > 0.0005: since = time.time()   # a blinking caret does not count
            elif time.time() - since >= 0.3: return True
            last = now
        return False

    def find_label(text, nth=None, switch=False, act='clicked'):
        nth = nth or None
        import uia
        seen = []
        def look(): free, seen[:] = reachable(h, text, (lambda e: e.get('checked') is not None) if switch else (lambda e: True)); return free
        els = wait_until(look, 6000 if log else 2500)   # later in a chain the app may still be opening something
        q = rect(h); mid = lambda e: ((e['rect'][0] + e['rect'][2]) // 2 - q.left, (e['rect'][1] + e['rect'][3]) // 2 - q.top)
        if not els:
            if uia.match(seen, text) and not switch: raise Stop(f'{text!r} lies behind the open dialog; nothing clicked. Close the dialog first (key esc) or use what is on top: `look`')
            seen = front(h)[0]; near = uia.similar(useful(seen), text); raise Stop(f'no visible {"switch" if switch else "control"} is labelled {text!r}' + (f'; closest: {", ".join(map(repr, near))}' if near else '; see `look`' if useful(seen) else '; the app shows no labels here, use shot') + '. If it is scrolled away: scroll to "label"')
        if nth is None and len(els) > 1:
            raise Stop(f'{len(els)} controls match {text!r}, add the number: ' + '; '.join(f'{i}: {e["type"]} {e["name"][:40]!r} at {mid(e)[0]},{mid(e)[1]}' for i, e in enumerate(els[:8], 1)))
        if not 1 <= (nth or 1) <= len(els): raise Stop(f'only {len(els)} controls match {text!r}')
        e = els[int(nth or 1) - 1]
        if not e['enabled']: raise Stop(f'{e["type"]} {e["name"]!r} is disabled')
        if switch: return mid(e), e['checked']
        notes.append(f'{act} {e["type"]} {e["name"][:40]!r} at {mid(e)[0]},{mid(e)[1]}'); return mid(e)

    def step(s, following):
        k = s[0]; arg = lambda i, d=None: s[i] if len(s) > i else d; st['sure'] = k in ('move', 'wheel', 'hwheel', 'set', 'waitfor', 'scrollto')   # nothing more to wait for
        if k == 'move':
            x, y, ms = s[1], s[2], arg(3, 0); x0, y0 = st['pos'] or (x, y); n = max(1, int(ms // 8))
            for i in range(1, n + 1):
                at(x0 + (x - x0) * i / n, y0 + (y - y0) * i / n)
                if ms: nap(ms / 1000 / n)
        elif k in ('click', 'rclick', 'mclick', 'dclick'): click(s[1], s[2], {'r': 'r', 'm': 'm'}.get(k[0], 'l'), arg(3), k == 'dclick')
        elif k == 'clicktext':
            how = arg(3, 'left'); p = find_label(s[1], arg(2), act={'hover': 'mouse on', 'right': 'right-clicked', 'double': 'double-clicked'}.get(how, 'clicked'))
            st['sure'] = how == 'hover' or notes[-1].startswith('clicked edit')
            at(*p) if how == 'hover' else click(*p, 'r' if how == 'right' else 'l', double=how == 'double')
        elif k == 'set':   # says what is wanted, so repeating it never switches back
            p, now = find_label(s[1], switch=True); want = s[2] == 'on'
            if now == want: notes.append(f'{s[1]!r} was already {s[2]}: nothing clicked'); return
            click(*p); settle('waitfor')
            if not wait_until(lambda: find_label(s[1], switch=True)[1] == want, 5000): raise Stop(f'{s[1]!r} was clicked but does not report {s[2]}')
            notes.append(f'{s[1]!r} is now {s[2]}')
        elif k == 'scrollto':
            import uia
            c = st['pos'] if st['pos'] and st['pos'][0] >= 0 else ((r.right - r.left) // 2, (r.bottom - r.top) // 2); at(*c); found = reachable(h, s[1])[0]
            for way in (1, -1):   # down to the end, then up to the beginning
                for _ in range(40):
                    if found: break
                    old = quick(h); step(['wheel', 5 * way], None); nap(0.2); now = changed(old, quick(h)); found = reachable(h, s[1])[0]
                    if found or now and now[0] < 0.005: break
            if not found: raise Stop(f'{s[1]!r} was not found by scrolling here (mouse at {[int(v) for v in c]}); put the mouse on the right list with --at x,y')
            notes.append(f'{s[1]!r} is visible now')
        elif k == 'clickuntil':
            end = time.time() + arg(4, 10000) / 1000
            while True:
                click(s[1], s[2]); settle('waitfor'); found = wait_until(lambda: appeared(h, s[3]), 1500)
                if found: notes.append(f'{s[3]!r} appeared ({found})'); return
                if time.time() > end: raise Stop(f'{s[3]!r} did not appear')
                at(5, 5); nap(0.2)   # leave and come back: a swallowed click often needs a fresh hover
        elif k == 'down': button('l', True)
        elif k == 'up': button('l', False)
        elif k == 'key': keys(s[1])
        elif k == 'type': type_text(s[1])
        elif k in ('wheel', 'hwheel'):
            with mods(arg(2)):
                c, _ = under(); d = 120 if (s[1] > 0) == (k == 'hwheel') else -120   # wheel: + scrolls down; hwheel: + scrolls right
                for _ in range(abs(int(s[1]))):   # WM_MOUSEWHEEL carries SCREEN coords
                    u.PostMessageW(c, WM[k], ((d & 0xFFFF) << 16) | st['btn'] | st['mk'], lp(*scr_pt())); nap(0.03)
        elif k == 'wait': nap(s[1] / 1000)
        elif k == 'leave':
            st['pos'] = (-60, -60); api.set(*scr_pt()); ptr and ptr.move(*scr_pt())
            if st['last']: u.PostMessageW(st['last'], WM['leave'], 0, 0)
        elif k == 'waitfor':
            found = wait_until(lambda: appeared(h, s[1]), arg(2, 10000))
            if not found: raise Stop(f'{s[1]!r} did not appear within {arg(2, 10000) / 1000:g}s')
            notes.append(f'{s[1]!r} appeared ({found})')
        elif k == 'waitidle':
            if not still(arg(1, 5000)): notes.append('picture was still moving when waitidle ran out')
        elif k == 'file': api.release(); fill_file_dialog(h, s[1]); notes.append(f'file dialog confirmed: {s[1]}')
        if do and k in ('click', 'dclick', 'rclick', 'mclick', 'clicktext', 'key', 'up'): settle(following)

    def play():
        for i, s in enumerate(steps):
            try: step(s, steps[i + 1][0] if i + 1 < len(steps) else None)
            except Exception as e:
                rest = len(steps) - i - 1; opened = str(e).startswith('a dialog opened') and not rest
                (notes if opened else failed).append(str(e) if opened else f'step {i + 1} {json.dumps(s, ensure_ascii=False)}: {e}' + (f' ({rest} later steps skipped)' if rest else ''))
                return
            log.append((time.perf_counter() - t0, s))

    planned = sum((s[1] if s[0] == 'wait' else s[3] if s[0] == 'move' and len(s) > 3 else 40 * len(s[1]) if s[0] == 'type' else
                   (s[-1] if isinstance(s[-1], (int, float)) else 10000) + 5000 if s[0] in ('waitfor', 'clickuntil', 'waitidle') else 75000 if s[0] == 'file' else 500) for s in steps) / 1000
    frames = []; got_covered = False; t0 = time.perf_counter()
    with watchdog(planned + dur + 60, api, 'the action'):
        try:
            if do: before, wins = quick(h) if '--no-check' not in a else None, set(popups(h)); look0 = useful(everything(h)) if '--look' in a else None; remember(a, h)
            if u.IsWindowEnabled(h):
                refocus(); u.PostMessageW(h, WM['activate'], 1, 0); u.PostMessageW(st['kt'], WM['setfocus'], 0, 0)  # draw as the active window
                if not do and steps and steps[0][0] == 'move': at(*steps[0][1:3]); steps = steps[1:]
                if st['pos'] is None: at((r.right - r.left) // 2, (r.bottom - r.top) // 2)
                elif do and st['pos'][0] >= 0 and st['pos'][1] >= 0: at(*st['pos'])
            t0 = time.perf_counter()
            if do: play()
            else:
                time.sleep(0.4)
                box = (r.left, r.top, r.right, r.bottom); pack = lambda im: (im.size, zlib.compress(im.tobytes(), 1))   # raw frames would eat ~250 MB/s
                with ThreadPoolExecutor(4) as pool:
                    frames.append((0.0, pool.submit(pack, grab_pw(h) if PW_MODE else grab_box(box))))   # the "before" picture, whatever the load
                    t0 = time.perf_counter(); th = threading.Thread(target=play, daemon=True); th.start()
                    while time.perf_counter() - t0 < dur or th.is_alive() or (log and time.perf_counter() - t0 < log[-1][0] + 0.3):   # show the effect of the last step too
                        # a window moving over the target mid-run would land in the frames (maybe private): stop and drop them
                        if len(frames) % 5 == 0 and not free_view and covered(h, False): got_covered = True; break
                        t = time.perf_counter() - t0; frames.append((t, pool.submit(pack, grab_pw(h) if PW_MODE else grab_box(box))))
                        if len(frames) > 32: frames[-32][1].result()   # keep the backlog short
                if not got_covered and not free_view and covered(h, False): got_covered = True
                if got_covered: frames.clear()
                halt.set(); th.join()   # nothing may click on after the recording has ended
        finally:
            halt.set()
            if do:   # keep the fake mouse (hover) and held buttons for the next `do`; refresh the lock
                with locked():
                    d = load_json(api.f) or {}
                    if d.get('agent') == agent: d.update({k: st[k] for k in ('pos', 'btn', 'cap', 'last', 'kt')}, ts=time.time(), silent=api.d.get('silent')); save_json(api.f, d)
            else:
                api.d.update(btn=st['btn'], last=st['last'])
                kt = st['kt'] or h; api.free()   # held button up, hooks idle: passthrough to the real cursor
                u.PostMessageW(kt, WM['killfocus'], 0, 0); u.PostMessageW(h, WM['activate'], 0, 0)
        if do:
            halt.clear(); gone = not u.IsWindow(h)
            if not gone: time.sleep(0.15)
            news = [] if gone or look0 is None else whats_new(h, look0, not failed, st.get('sure'))
            new = [] if gone else [w for w in popups(h) if w not in wins]
            if new: notes.append('new window: ' + ', '.join(describe(w) for w in new))
            if '--no-check' not in a and not gone:
                d = changed(before, quick(h))
                notes.append('change not measurable' if d is None else 'NOTHING VISIBLE CHANGED' if not d[1] else
                             f'changed {max(d[0] * 100, 0.01):.2g}% of the window, area {d[1][0]},{d[1][1]}-{d[1][2]},{d[1][3]}')
            if gone: notes.append('the window closed')
            print(f'{"FAILED" if failed else "done"} ({api.d["pointer"]} on --pid {pid}), mouse at {[int(v) for v in st["pos"]] if st["pos"] else None}')
            for n in failed + notes + news: print('  ' + n)
            if '--shot' in a and not gone:
                i = a.index('--shot') + 1; still(700) if not failed else None
                try: save_shot(a, h, a[i] if i < len(a) and not a[i].startswith('--') else os.path.join(os.getcwd(), 'vui-out', 'shot.png'))
                except OSError as e: print(f'  no picture: {e}')
            return not failed
    os.makedirs(out, exist_ok=True)
    for f in glob.glob(os.path.join(out, '*.png')):   # only our own old frames, never other pictures in that folder
        if FRAME.match(os.path.basename(f)): os.remove(f)
    for i, (t, p) in enumerate(frames):
        size, data = p.result(); Image.frombytes('RGB', size, zlib.decompress(data)).save(os.path.join(out, f'{i:03d}_{int(t * 1000):04d}ms.png'), compress_level=1)
    with open(os.path.join(out, 'steps.txt'), 'w', encoding='utf-8') as f:
        for t, s in log: f.write(f'{int(t * 1000)}ms {json.dumps(s, ensure_ascii=False)}\n')
    real1 = real_state(); fps = len(frames) / max(frames[-1][0], .001) if frames else 0
    if got_covered: print('abort: a window moved over the target during the run; all frames dropped (could be private).')
    for n in failed: print('FAILED ' + n)
    print(f'{len(frames)} frames (~{fps:.0f} fps), window {r.right - r.left}x{r.bottom - r.top} -> {out}')
    print('real cursor + focus unchanged' if real0 == real1 else
          f'NOTE real state changed {real0} -> {real1} (this tool never moves it: the user did, or the app grabbed focus)')
    return not failed and not got_covered


def main(a):
    if not a or a[0] in ('-h', '--help', 'help'): print(__doc__); return
    cmd = a[0]
    if cmd in ('do', 'run', 'claim', 'start', 'place', 'stop', *SIMPLE): check_panic()
    if cmd in (*SIMPLE, 'look', 'do', 'run', 'claim', 'release', 'shot', 'inspect', 'agents'): os.makedirs(STATE_DIR, exist_ok=True); reap()
    if cmd == 'check':
        import frida, uia
        uia.auto(); print(f'ready: frida {frida.__version__}, UI Automation, {"only the area" if MON_SET else "all monitors"} {MON}' + ('; EMERGENCY STOP is active' if os.path.exists(PANIC) else ''))
    elif cmd == 'panic': print(f'emergency stop: {panic()} app(s) handed back. Nothing runs again before: mlabesss-computer-use.py resume')
    elif cmd == 'resume':
        if os.path.exists(PANIC): os.remove(PANIC)
        print('resumed')
    elif cmd in SIMPLE: simple(a)
    elif cmd == 'look': inspect(['look', '--filter', a[1], *a[2:]] if len(a) > 1 and not a[1].startswith('--') else a)
    elif cmd == 'inspect': inspect(a)
    elif cmd == 'testdata': testdata(a[1] if len(a) > 1 else TESTDATA)
    elif cmd == 'start': start(a)
    elif cmd == 'place':
        h = target(a); owner(h, agent_name(a)); place(h, tuple(map(int, a[a.index('--size') + 1].split('x'))) if '--size' in a else None,
                             tuple(map(int, a[a.index('--at') + 1].split(','))) if '--at' in a else None)
    elif cmd == 'shot':   # one or several windows (--hwnd A,B / --pid N,M); a covered one is skipped, the rest still shot
        hs = targets(a); fails = 0
        p = a[1] if len(a) > 1 and not a[1].startswith('--') else os.path.join(os.getcwd(), 'vui-out', 'shot.png')
        for h in hs:
            touch(h, agent_name(a)); q = p if len(hs) == 1 else f'{os.path.splitext(p)[0]}_{h}.png'
            with watchdog(20, None, 'screenshot'):
                try: save_shot(a, h, q)
                except OSError as e: print(f'abort --hwnd {h}: {e}'); fails += 1
        if fails: sys.exit(1)
    elif cmd in ('run', 'do'):   # do: same steps on each given window in turn; run records exactly one
        hs = targets(a)
        if cmd == 'run' and len(hs) > 1: sys.exit('run records one window; give one target')
        if not all([run(a, do=cmd == 'do', h=h) for h in hs]): sys.exit(1)
    elif cmd == 'agents': board('--json' in a)
    elif cmd == 'windows': windows(a)
    elif cmd == 'claim':   # several targets at once: each gets its own lock, glow and pointer (NAME, NAME #2 ...)
        task = a[a.index('--task') + 1] if '--task' in a else None
        for h in targets(a):
            api = State(pid_of(h)[0]); api.claim(agent_name(a), task, h); pointer(api.d['pointer'])
            print(f'--hwnd {h} claimed by {agent_name(a)} as pointer "{api.d["pointer"]}"' + (f': {task}' if task else ''))
    elif cmd == 'release':
        for h in targets(a):
            owner(h, agent_name(a)); pid = pid_of(h)[0]
            if not (load_json(os.path.join(STATE_DIR, f'{pid}.json')) or {}).get('addr'): print(f'--hwnd {h}: was not in use'); continue
            State(pid).free(); u.PostMessageW(h, WM['killfocus'], 0, 0); u.PostMessageW(h, WM['activate'], 0, 0)
            print(f'released --hwnd {h}: the app sees the real mouse/keyboard again')
    elif cmd == 'border' and a[1:2] == ['serve']:
        serve_border(int(a[2]), int(a[3]), a[4])
    elif cmd == 'pointer':
        if a[1:2] == ['serve']: Pointer(name=a[2] if len(a) > 2 else 'claude').th.join()
        elif a[1:2] == ['off']: pointer('*' if '--all' in a else agent_name(a), on=False)
        else: p = pointer(agent_name(a)); p and print(f'pointer "{agent_name(a)}" on (until `pointer off` or 10 minutes without an app)')
    elif cmd == 'analyze': analyze(a[1], tuple(map(int, a[2:6])))
    elif cmd == 'stop': h = target(a); owner(h, agent_name(a)); u.PostMessageW(h, 0x10, 0, 0); print('WM_CLOSE sent')
    else: print(__doc__)


if __name__ == '__main__':
    code = 0
    # Frida's helper process lives ~30 s longer; if it inherits our output pipe, the caller waits that long. The venv
    # starter hands the pipes over twice, so clear the inherit flag on every handle, not just on stdout.
    ctypes.windll.kernel32.SetHandleInformation.argtypes = [V, wt.DWORD, wt.DWORD]
    for n in range(4, 0x2000, 4): ctypes.windll.kernel32.SetHandleInformation(n, 1, 0)
    try: main(sys.argv[1:])
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else int(bool(e.code))
        if isinstance(e.code, str): print(e.code, file=sys.stderr)
    except BaseException:
        import traceback
        traceback.print_exc(); code = 1
    for t in threading.enumerate():
        if t is not threading.current_thread() and not t.daemon: t.join(2)
    for s in (sys.stdout, sys.stderr): s and s.flush()
    os._exit(code)   # a normal exit waits 30 s in UI Automation's clean-up when a dialog it had seen is gone
