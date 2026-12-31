"""Tiny UI Automation client (raw COM through ctypes, no extra package): read the labelled controls of a window."""
import ctypes, ctypes.wintypes as wt, time

V = ctypes.c_void_p
ole, oa = ctypes.windll.ole32, ctypes.windll.oleaut32
oa.SysStringLen.argtypes = [V]; oa.SysFreeString.argtypes = [V]; oa.VariantClear.argtypes = [V]
oa.SysAllocString.argtypes = [wt.LPCWSTR]; oa.SysAllocString.restype = ctypes.c_ssize_t
ole.CoCreateInstance.argtypes = [V, V, wt.DWORD, V, V]

TYPES = dict(enumerate(('button calendar checkbox combobox edit link image listitem list menu menubar menuitem progress radio '
                        'scrollbar slider spinner statusbar tab tabitem text toolbar tooltip tree treeitem custom group thumb '
                        'datagrid dataitem document splitbutton window pane header headeritem table titlebar separator '
                        'semanticzoom appbar').split(), 50000))
CLICKABLE = {'button', 'checkbox', 'combobox', 'edit', 'link', 'listitem', 'menuitem', 'radio', 'tabitem', 'treeitem',
             'splitbutton', 'dataitem', 'headeritem', 'slider', 'spinner', 'document'}
P_TYPE, P_NAME, P_RECT, P_FOCUS, P_ENABLED, P_PASSWORD, P_OFF, P_VALUE, P_TOGGLE = 30003, 30005, 30001, 30008, 30010, 30019, 30022, 30045, 30086
P_HAS_TOGGLE, P_HAS_SELECT, P_SELECTED = 30041, 30036, 30079


class GUID(ctypes.Structure):
    _fields_ = [('a', wt.DWORD), ('b', wt.WORD), ('c', wt.WORD), ('d', ctypes.c_ubyte * 8)]


class VARIANT(ctypes.Structure):
    _fields_ = [('vt', wt.WORD), ('r', wt.WORD * 3), ('val', ctypes.c_longlong), ('pad', ctypes.c_longlong)]


def guid(s):
    g = GUID(); ole.CLSIDFromString('{' + s + '}', ctypes.byref(g)); return g


def call(obj, idx, types, *args):
    """Call COM method number idx of obj; HRESULT errors raise."""
    fn = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(V))).contents[idx]
    hr = ctypes.WINFUNCTYPE(ctypes.c_long, V, *types)(fn)(obj, *args)
    if hr < 0: raise OSError(f'UI Automation error 0x{hr & 0xFFFFFFFF:08X}')


def get(obj, idx, types=(), *args, out=V):
    o = out(); call(obj, idx, (*types, V), *args, ctypes.byref(o)); return o


def drop(obj):
    if obj: ctypes.WINFUNCTYPE(ctypes.c_ulong, V)(ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(V))).contents[2])(obj)


def bstr(p):
    s = ctypes.wstring_at(p, oa.SysStringLen(p)) if p else ''
    oa.SysFreeString(p); return s


_auto = None


def auto():
    global _auto
    if _auto is None:
        ole.CoInitializeEx(None, 0); p = V()
        hr = ole.CoCreateInstance(ctypes.byref(guid('ff48dba4-60ef-4201-aa87-54103eef594e')), None, 1,
                                  ctypes.byref(guid('30cbe57d-d9d0-452a-ab13-7ac5ac4825ee')), ctypes.byref(p))
        if hr < 0: raise OSError(f'UI Automation not available (0x{hr & 0xFFFFFFFF:08X})')
        _auto = p
    return _auto


def _cache():
    c = get(auto(), 20)
    for p in (P_TYPE, P_NAME, P_RECT, P_FOCUS, P_ENABLED, P_PASSWORD, P_OFF, P_VALUE, P_TOGGLE, P_HAS_TOGGLE, P_HAS_SELECT, P_SELECTED): call(c, 3, (ctypes.c_int,), p)
    return c


def _prop(e, pid):
    v = VARIANT(); call(e, 12, (ctypes.c_int, V), pid, ctypes.byref(v))
    r = {3: lambda: ctypes.c_int(v.val & 0xFFFFFFFF).value, 11: lambda: bool(v.val & 0xFFFF),
         8: lambda: ctypes.wstring_at(v.val) if v.val else ''}.get(v.vt, lambda: None)()
    oa.VariantClear(ctypes.byref(v)); return r


def _read(e):
    r = get(e, 75, out=wt.RECT); t = TYPES.get(get(e, 53, out=ctypes.c_int).value, '?')
    d = dict(type=t, name=bstr(get(e, 55).value).strip(), rect=(r.left, r.top, r.right, r.bottom), enabled=_prop(e, P_ENABLED),
             offscreen=_prop(e, P_OFF), focus=_prop(e, P_FOCUS), value=None if _prop(e, P_PASSWORD) else _prop(e, P_VALUE))
    if t in ('checkbox', 'button') and _prop(e, P_HAS_TOGGLE): d['checked'] = _prop(e, P_TOGGLE) == 1   # web switches are buttons
    elif t == 'radio' and _prop(e, P_HAS_SELECT): d['checked'] = bool(_prop(e, P_SELECTED))
    return d


def elements(hwnds, offscreen=True):
    """Every control below the given windows with name, type, screen rect, state and value (passwords are never read)."""
    out = []; cache = _cache(); cond = get(auto(), 18)   # control view: no pure layout nodes
    if not offscreen:   # let the app itself leave out what is scrolled away: a chat list has hundreds of those
        v = VARIANT(); v.vt = 11; v.val = 0; off = get(auto(), 23, (ctypes.c_int, VARIANT), P_OFF, v)
        both = get(auto(), 25, (V, V), cond, off); drop(cond); drop(off); cond = both
    try:
        for h in hwnds:
            root = arr = None
            try:
                root = get(auto(), 6, (V,), h)
                arr = get(root, 8, (ctypes.c_int, V, V), 7, cond, cache)   # FindAllBuildCache, whole subtree in one call
                for i in range(get(arr, 3, out=ctypes.c_int).value if arr else 0):
                    e = get(arr, 4, (ctypes.c_int,), i)
                    try: out.append(_read(e) | {'hwnd': h})
                    except OSError: pass   # control vanished meanwhile
                    finally: drop(e)
            except OSError: pass
            finally: drop(arr); drop(root)
    finally: drop(cond); drop(cache)
    return out


def focused_value(h):
    """Text of the control that has the keyboard focus inside window h; None when the app does not tell."""
    cache = _cache(); cond = root = e = None
    try:
        v = VARIANT(); v.vt = 11; v.val = 0xFFFF
        cond = get(auto(), 23, (ctypes.c_int, VARIANT), P_FOCUS, v); root = get(auto(), 6, (V,), h)
        e = get(root, 7, (ctypes.c_int, V, V), 7, cond, cache)
        d = _read(e) if e else None
        return d['value'] if d and d['type'] in ('edit', 'document', 'combobox') else None
    except OSError: return None
    finally:
        for x in (e, root, cond, cache): drop(x)


def reveal(hwnds, text):
    """Ask the control labelled text to scroll itself into view. False when there is none or it cannot do that."""
    for flags in (1, 3):   # ignore case; then also part of the label
        for h in hwnds:
            cond = root = arr = None; v = VARIANT(); v.vt = 8; v.val = oa.SysAllocString(text.strip())
            try:
                cond = get(auto(), 24, (ctypes.c_int, VARIANT, ctypes.c_int), P_NAME, v, flags); root = get(auto(), 6, (V,), h)
                arr = get(root, 6, (ctypes.c_int, V), 7, cond)   # FindAll in the whole window
                for i in range(min(5, get(arr, 3, out=ctypes.c_int).value) if arr else 0):
                    e = get(arr, 4, (ctypes.c_int,), i); p = None
                    try:
                        p = get(e, 16, (ctypes.c_int,), 10017)   # ScrollItemPattern
                        if p: call(p, 3, ()); return True
                    except OSError: pass
                    finally: drop(p); drop(e)
            except OSError: pass
            finally: [drop(x) for x in (arr, root, cond)]; oa.VariantClear(ctypes.byref(v))
    return False


def plain(s): return s.replace('&', '').replace('…', '').replace('...', '').strip().casefold()


def match(els, text):
    """Visible controls whose label fits text: exact first, then beginning, then contained; clickable ones win."""
    t = plain(text); vis = [e for e in els if e['name'] and not e['offscreen'] and e['rect'][2] > e['rect'][0] and e['rect'][3] > e['rect'][1]]
    for fit in (lambda n: n == t, lambda n: n.startswith(t), lambda n: t in n):
        hit = [e for e in vis if fit(plain(e['name']))]
        hit = [e for e in hit if e['name'].casefold() == text.strip().casefold()] or hit   # 'Open…' is not 'Open'
        hit = [e for e in hit if e['type'] in CLICKABLE] or [e for e in hit if e['type'] not in ('window', 'pane', 'titlebar')]
        if hit:   # same label at the same place twice (button + its text): keep one
            seen = {}
            for e in hit: seen.setdefault(((e['rect'][0] + e['rect'][2]) // 8, (e['rect'][1] + e['rect'][3]) // 8), e)
            return list(seen.values())
    return []


def controls(hwnds):
    """Visible controls. Browsers and Electron build their tree only after the first question: ask until the page is in it."""
    c = ctypes.create_unicode_buffer(64); ctypes.windll.user32.GetClassNameW(V(hwnds[-1]), c, 64); web = c.value.startswith('Chrome_WidgetWin'); end = time.time() + 3
    while True:
        els = elements(hwnds, False); docs = [i for i, e in enumerate(els) if e['type'] == 'document']
        if (els and not docs and not web) or any(i + 1 < len(els) for i in docs) or time.time() > end: return els
        time.sleep(0.15)


def similar(els, text, n=5):
    """Labels that come closest to text, for the message after a miss."""
    import difflib
    words = {w[:6] for w in plain(text).split() if len(w) > 2}; seen = {}
    for e in els:
        p = plain(e['name'])
        if p and len(p) < 80: seen[e['name']] = 2 * len(words & {w[:6] for w in p.split()}) + difflib.SequenceMatcher(None, plain(text), p).ratio()
    return [k for k, v in sorted(seen.items(), key=lambda kv: -kv[1])[:n] if v > 0.5]


class Page:
    """Asks a Chromium/Electron window what is really on top at a point. The control list alone also contains what
    lies behind an open settings window or dialog, and a click there would hit the wrong thing."""
    IA = '618736e0-3c3d-11cf-810c-00aa00389b71'

    def __init__(self, h):
        u = ctypes.windll.user32; f = u.FindWindowExW; f.restype = V; f.argtypes = [V, V, wt.LPCWSTR, wt.LPCWSTR]
        self.acc = V(); w = f(h, None, 'Chrome_RenderWidgetHostHWND', None)
        if w: ctypes.windll.oleacc.AccessibleObjectFromWindow(V(w), wt.DWORD(0xFFFFFFFC), ctypes.byref(guid(self.IA)), ctypes.byref(self.acc))
        self.box = wt.RECT(); u.GetWindowRect(V(w or h), ctypes.byref(self.box))

    def _hit(self, x, y):
        v = VARIANT(); call(self.acc, 24, (ctypes.c_long, ctypes.c_long, V), x, y, ctypes.byref(v)); a, child = self.acc, 0
        if v.vt == 9: a = V(); call(V(v.val), 0, (V, V), ctypes.byref(guid(self.IA)), ctypes.byref(a))
        elif v.vt == 3: child = v.val & 0xFFFFFFFF
        else: return None
        return get(auto(), 56, (V, ctypes.c_int), a, child)

    def cover(self, e, patience=0.06):
        """The control lying over e's centre as (label, rect); None when e itself is on top or nobody can tell."""
        l, t, r, b = e['rect']; x, y = (l + r) // 2, (t + b) // 2; q = self.box
        if not self.acc or not (q.left <= x < q.right and q.top <= y < q.bottom): return None
        try:
            drop(self._hit(x, y)); time.sleep(patience); o = self._hit(x, y)   # the first answer is a guess; the exact one takes 20-60 ms, rarely 200
            if not o: return None
            name = bstr(get(o, 23).value).strip(); s = get(o, 43, out=wt.RECT); s = (s.left, s.top, s.right, s.bottom)
            if name == e['name'] or (l - 2 <= s[0] and t - 2 <= s[1] and s[2] <= r + 2 and s[3] <= b + 2): return None
            v = VARIANT(); v.vt = 8; v.val = oa.SysAllocString(e['name']); c = f = None
            try:   # a card around its own text is no cover
                c = get(auto(), 23, (ctypes.c_int, VARIANT), P_NAME, v); f = get(o, 5, (ctypes.c_int, V), 7, c)
                if f:
                    z = get(f, 43, out=wt.RECT)
                    if abs(z.left - l) < 9 and abs(z.top - t) < 9: return None
            finally: drop(f); drop(c); oa.VariantClear(ctypes.byref(v)); drop(o)
            return name, s
        except OSError: return None

    def on_top(self, els):
        """els without what lies behind an open dialog, and how many were left out."""
        if not self.acc: return els, 0
        vis = [e for e in els if e['name'] and e['type'] not in ('window', 'pane', 'document', 'group', 'titlebar')
               and self.box.top <= e['rect'][1] and e['rect'][3] <= self.box.bottom]
        pick = vis[::max(1, len(vis) // 6)][:7]; hits = [(e, self.cover(e)) for e in pick]; got = [(e, c) for e, c in hits if c]
        if not got: return els, 0
        l, t, r, b = max((c[1] for _, c in got), key=lambda s: (s[2] - s[0]) * (s[3] - s[1]))
        inside = lambda e: l <= (e['rect'][0] + e['rect'][2]) // 2 < r and t <= (e['rect'][1] + e['rect'][3]) // 2 < b
        # the dialog's own controls come after those of the page behind it: find the first one that is really on top
        idx = {id(e): i for i, e in enumerate(els)}; ins = [e for e in vis if inside(e)]; lo, hi = 0, len(ins)
        while lo < hi:
            m = (lo + hi) // 2
            if self.cover(ins[m]): lo = m + 1
            else: hi = m
        if lo == len(ins): return els, 0   # nothing in there is on top: no usable answer, hide nothing
        start = idx[id(ins[lo])]
        rest = [e for e in vis if not inside(e) and idx[id(e)] < start]   # around it: gone too if the dialog dims the whole page
        dim = rest and all(self.cover(e) for e in rest[::max(1, len(rest) // 4)][:5])
        keep = [e for i, e in enumerate(els) if i >= start or not (inside(e) or dim) or e['type'] in ('window', 'document')]
        return keep, len(els) - len(keep)
