"""Checks the whole tool against its own test app (64 and 32 bit, three windows each, behind all other windows).
   python selftest/selftest.py [64|32] [name filter]     own state folder: running agents are not affected"""
import ctypes, glob, json, os, subprocess, sys, tempfile, threading, time
from PIL import Image
sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); TOOL = os.path.join(ROOT, 'mlabesss-computer-use.py')
TMP = os.path.join(os.path.realpath(tempfile.gettempdir()), 'mlabesss-selftest'); os.makedirs(TMP, exist_ok=True)
MON = os.environ.get('VUI_MON')
if not MON:
    try: MON = open(os.path.join(HERE, '..', 'monitor.txt'), encoding='utf-8').read()
    except OSError: MON = '0,0'   # main monitor; needs 1920x1080
X, Y = map(int, MON.split(',')[:2])
NET = os.path.join(os.environ['WINDIR'], 'Microsoft.NET')
bits = [a for a in sys.argv[1:] if a in ('64', '32')] or ['64', '32']; flt = [a for a in sys.argv[1:] if a not in ('64', '32')]
bad = []


class Rig:
    def __init__(self, bit, i):
        self.dir = os.path.join(TMP, f'{bit}-{i}'); os.makedirs(self.dir, exist_ok=True); self.log = os.path.join(self.dir, 'log.txt'); open(self.log, 'w').close()
        self.bit, self.env = bit, dict(os.environ, VUI_STATE_DIR=tempfile.mkdtemp(prefix='state', dir=self.dir), VUI_AGENT=f"test{bit}-{i}", VUI_NO_UPDATE="1")
        exe = os.path.join(self.dir, f'mlabesss_testapp{bit}.exe')
        subprocess.run([os.path.join(NET, 'Framework64', 'v4.0.30319', 'csc.exe'), '/nologo', '/codepage:65001', '/target:winexe', f'/platform:x{"64" if bit == "64" else "86"}',
                        f'/out:{exe}', os.path.join(HERE, 'testapp.cs')], check=True, stdout=subprocess.DEVNULL)
        self.p = subprocess.Popen([exe, self.log, str(X + 60 + i % 3 * 560), str(Y + 60 + i // 3 * 460), f'mlabesss self-test ū {bit}'])
        for _ in range(100):
            if 'ready' in self.read(): break
            time.sleep(0.1)
        self.h = self.read().split()[2]

    def read(self): return open(self.log, encoding='utf-8').read()

    def tool(self, *a, code=0, env=None):
        r = subprocess.run([sys.executable, TOOL, *a], capture_output=True, text=True, encoding='utf-8', env=env or self.env, cwd=self.dir, timeout=60)
        assert code is None or r.returncode == code, f'exit {r.returncode}, expected {code}: {(r.stdout + r.stderr)[-600:]}'
        return r.stdout + r.stderr

    def do(self, *steps, code=0, extra=()):
        n = len(self.read()); out = self.tool('do', json.dumps(steps), '--hwnd', self.h, '--no-pointer', *extra, code=code); time.sleep(0.15)
        return self.read()[n:], out

    def seen(self, text, s=5):
        for _ in range(s * 10):
            if text in self.read(): return True
            time.sleep(0.1)

    def hooks(self):
        """Is the fake input switched on in the app?"""
        src = ("import sys,ctypes,os;sys.path.insert(0,sys.argv[1]);import tool as n;k=n.k32;"
               "k.ReadProcessMemory.argtypes=[n.V,n.V,n.V,ctypes.c_size_t,n.V];d=n.load_json(os.path.join(n.STATE_DIR,sys.argv[2]+'.json'));b=ctypes.create_string_buffer(2);"
               "k.ReadProcessMemory(k.OpenProcess(0x10,False,int(sys.argv[2])),int(d['addr'],16),b,2,None);print(b.raw[0])")
        return int(subprocess.run([sys.executable, '-c', src, ROOT, str(self.p.pid)], capture_output=True, text=True, env=self.env).stdout)


def t_click_covered(r):
    t = time.time(); log, out = r.do(['click', 300, 55]); assert time.time() - t < 20, 'the first call keeps its output open'
    assert 'click Speichern' in log, (log, out)
    assert 'changed' in out, out
def t_foreground_stays(r):
    """First click into every field: the app must not take the keyboard away from the user."""
    seen, stop = set(), []; u = ctypes.windll.user32; u.GetForegroundWindow.restype = ctypes.c_void_p
    th = threading.Thread(target=lambda: [(seen.add(u.GetForegroundWindow() or 0), time.sleep(0.01)) for _ in iter(lambda: bool(stop), True)]); th.start()
    try: log, out = r.do(['click', 300, 55], ['click', 60, 52], ['click', 60, 82], ['clicktext', 'Innen'])
    finally: stop.append(1); th.join()
    assert int(r.h) not in seen, 'the test app took the foreground'; assert 'click Speichern' in log and 'click Innen' in log, (log, out)
def t_groupbox_child(r): log, out = r.do(['click', 300, 165]); assert 'click Innen' in log, (log, out)
def t_nothing_changed(r): r.do(['click', 420, 330]); _, out = r.do(['wait', 50]); assert 'NOTHING VISIBLE' in out, out
def t_second_field(r):
    _, out = r.do(['click', 60, 52], ['type', 'eins'], ['click', 60, 82], ['type', 'zwei 😀 äß']); assert out.count('text confirmed') == 2, out
    got = r.tool('inspect', '--hwnd', r.h, '--filter', 'weites'); assert 'zwei 😀 äß' in got, got
def t_long_text(r): _, out = r.do(['click', 60, 140], ['type', 'Zeile mit Umlauten äöü.\n' * 70]); assert 'text confirmed (1680' in out, out
def t_text_not_arrived(r): _, out = r.do(['clicktext', 'Notiz'], ['key', 'ctrl+a'], ['type', 'x'], code=None); assert 'confirmed' in out or 'FAILED' in out, out
def t_punctuation(r):
    log, _ = r.do(['click', 60, 52], ['key', 'ctrl+.'], ['key', 'ctrl+-'], ['key', 'ctrl++'], ['key', 'ctrl+shift+t'])
    for k in ('OemPeriod, Control', 'OemMinus, Control', 'Oemplus, Control', 'T, Shift, Control'): assert k in log, (k, log)
    assert 'Delete' not in log and 'Insert' not in log, log
def t_bad_steps(r):
    for s in (['key', 'ctrl+quatsch'], ['click', 1], ['klick', 1, 1], ['click', 1, 1, 'strg'], ['file', 'a.txt']):
        log, _ = r.do(['click', 300, 55], s, code=1); assert 'Speichern' not in log, 'steps ran although one was wrong'
def t_mouse(r):
    log, _ = r.do(['click', 100, 300, 'ctrl'], ['mclick', 110, 300], ['dclick', 120, 300], ['hwheel', 1], ['wheel', 1], ['leave'])
    for k in ('down Left Control', 'down Middle None', 'double', 'hwheel 120', 'leave'): assert k in log, (k, log)
    log, _ = r.do(['click', 100, 300]); assert 'down Left None' in log, log
def t_real_mouse_ignored(r):
    """The user's own mouse moves reach the app during a fake press: the click must survive. (Posted here like Windows does.)"""
    u = ctypes.windll.user32; u.FindWindowExW.restype = ctypes.c_void_p; u.FindWindowExW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
    b = u.FindWindowExW(int(r.h), None, None, 'Speichern'); u.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]; assert b
    r.do(['move', 300, 55], ['down']); u.PostMessageW(b, 0x200, 1, (-79 & 0xFFFF) << 16 | 65365); time.sleep(0.2); log, out = r.do(['up']); assert 'click Speichern' in log, (log, out)
    log, _ = r.do(['move', 60, 300], ['down'], ['move', 200, 320, 200], ['up']); assert 'down Left' in log and 'up Left' in log, log
def t_drag_over_calls(r):
    r.do(['move', 100, 300], ['down']); log, _ = r.do(['move', 100, 60]); log, _ = r.do(['up']); assert 'up Left' in log, log
def t_context_menu(r): log, out = r.do(['rclick', 200, 300], ['wait', 250]); assert '#32768' in out, out; log, out = r.do(['clicktext', 'Löschen']); assert 'menu Löschen' in log, (log, out)
def t_dropdown(r): log, out = r.do(['click', 440, 52], ['wait', 250], ['click', 440, 95]); assert 'combo ' in log, (log, out)
def t_clicktext(r):
    log, out = r.do(['clicktext', 'Verankert']); assert 'check True' in log, (log, out); assert '[on]' in r.tool('inspect', '--hwnd', r.h, '--filter', 'veranker')
    _, out = r.do(['clicktext', 'Gibtsnicht'], ['click', 300, 55], code=1); assert '1 later steps skipped' in out, out
def t_plain_commands(r):
    n = len(r.read()); out = r.tool('type', 'Größe 5', '--into', 'Erstes', 'then', 'set', 'Verankert', 'on', 'then', 'click', 'Speichern', '--hwnd', r.h, '--no-pointer')
    assert 'text confirmed' in out and "'Verankert' is now on" in out and 'click Speichern' in r.read()[n:], out
    out = r.tool('set', 'Verankert', 'on', '--no-pointer'); assert 'already on' in out, out   # no target: the last window; no second click
    assert '[on]' in r.tool('look', 'veranker'); r.tool('set', 'Verankert', 'off', '--no-pointer')
    out = r.tool('click', 'Speichern bitte', '--no-pointer', code=1); assert "closest: 'Speichern'" in out, out
    assert 'nothing on screen contains' in r.tool('look', 'gibtsnicht'); assert 'usage' in r.tool('click', code=1)
def t_clickuntil(r): _, out = r.do(['clickuntil', 440, 170, 'Endlich da', 8000]); assert 'appeared' in out, out
def t_file_dialogs(r):
    src, dst = os.path.join(r.dir, 'Ünï datei.txt'), os.path.join(r.dir, 'gespeichert.txt'); open(src, 'w').close()
    log, out = r.do(['clicktext', 'Öffnen…'], ['file', src]); assert r.seen('open ' + src), (log, out)
    log, out = r.do(['clicktext', 'Sichern…'], ['file', dst]); assert r.seen('save ' + dst), (log, out)
def t_dialog_frees_app(r):
    _, out = r.do(['clicktext', 'Öffnen…']); assert 'a dialog opened' in out, out; assert r.hooks() == 0, 'hooks stayed on'
    _, out = r.do(['click', 300, 55], code=1); assert 'a dialog blocks' in out, out
    f = os.path.join(r.dir, 'da.txt'); open(f, 'w').close(); r.do(['file', f]); assert r.seen('open ' + f)
def t_hang(r): log, out = r.do(['click', 440, 140], ['click', 300, 55]); assert 'hang' in log and 'click Speichern' in log, (log, out)
def t_shot(r):
    out = r.tool('shot', 'a.png', '--hwnd', r.h, '--scale', '0.5'); assert Image.open(os.path.join(r.dir, 'a.png')).size == (260, 210), out
    out = r.do(['click', 300, 55], extra=('--shot', 'b.png', '--crop', '0,0,100,80'))[1]; assert Image.open(os.path.join(r.dir, 'b.png')).size == (100, 80), out
def t_run_keeps_pictures(r):
    d = os.path.join(r.dir, 'out'); os.makedirs(d, exist_ok=True); Image.new('RGB', (5, 5)).save(os.path.join(d, 'urlaub.png')); Image.new('RGB', (5, 5)).save(os.path.join(d, '900_0001ms.png'))
    out = r.tool('run', '[["move",300,300],["click",300,55]]', '--hwnd', r.h, '--pw', '--dur', '0.6', '--out', d, '--no-pointer'); names = os.listdir(d)
    assert 'urlaub.png' in names and '900_0001ms.png' not in names and '003' in ' '.join(names), (names[:5], out); got = r.tool('analyze', d, '0', '0', '520', '420'); assert 'changed' in got, (got, out, r.read()[-200:]); assert r.hooks() == 0, 'hooks stayed on'
def t_busy_and_expiry(r):
    r.do(['click', 300, 55]); other = dict(r.env, VUI_AGENT='fremd'); assert r.hooks() == 1
    for c in (['do', '[["wait",1]]'], ['stop'], ['place', '--at', '1,1'], ['release']): assert 'busy' in r.tool(*c, '--hwnd', r.h, code=1, env=other)
    f = os.path.join(r.env['VUI_STATE_DIR'], f'{r.p.pid}.json'); d = json.load(open(f)); d['ts'] -= 100; json.dump(d, open(f, 'w'))
    for _ in range(30):   # the glow process notices without any further command
        time.sleep(0.1)
        if not r.hooks(): break
    else: raise AssertionError('app stayed deaf after its agent vanished')
    r.tool('release', '--hwnd', r.h, env=other)
def t_race(r):
    r.tool('release', '--hwnd', r.h); ps = [subprocess.Popen([sys.executable, TOOL, 'claim', '--hwnd', r.h, '--agent', f'a{i}'], env=r.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for i in range(4)]
    for p in ps: p.communicate(timeout=60)
    assert sorted(p.returncode for p in ps) == [0, 1, 1, 1], [p.returncode for p in ps]
    win = next(i for i, p in enumerate(ps) if not p.returncode); r.tool('release', '--hwnd', r.h, '--agent', f'a{win}')


def t_panic(r):
    r.do(['move', 100, 300]); out = r.tool('panic'); assert '1 app(s) handed back' in out, out
    assert r.hooks() == 0; assert 'emergency stop' in r.tool('do', '[["wait",1]]', '--hwnd', r.h, code=1); r.tool('resume'); r.do(['wait', 1])


def t_handed_back_or_said(r):
    """An app that does not confirm its release must be reported and stay marked, never counted as free."""
    r.do(['move', 100, 300]); src = ("import sys,os;sys.path.insert(0,sys.argv[1]);import tool as n;p=int(sys.argv[2]);f=os.path.join(n.STATE_DIR,f'{p}.json');d=n.load_json(f);"
                                     "good=d['addr'];d['addr']='0x10';a=n.hands_off(p,d);b=d.get('idle');d['addr']=good;print(a,b,n.hands_off(p,d),d['idle'])")
    out = subprocess.run([sys.executable, '-c', src, ROOT, str(r.p.pid)], capture_output=True, text=True, env=r.env); assert out.stdout.split() == ['False', 'False', 'True', 'True'], out.stdout + out.stderr
    assert r.hooks() == 0
def overlays(r):
    """Overlay processes of this test's own state folder."""
    src = "import sys;sys.path.insert(0,sys.argv[1]);import tool as n;m=n.k32.OpenMutexW;m.restype=n.V;m.argtypes=[n.wt.DWORD,n.wt.BOOL,n.wt.LPCWSTR];print(int(bool(m(0x100000,False,n.overlay_name()))))"
    return int(subprocess.run([sys.executable, '-c', src, ROOT], capture_output=True, text=True, env=r.env).stdout)
def windows_named(*titles):
    u = ctypes.windll.user32; u.FindWindowW.restype = ctypes.c_void_p; return [t for t in titles if u.FindWindowW(None, t) and u.IsWindowVisible(ctypes.c_void_p(u.FindWindowW(None, t)))]
def t_overlay_comes_and_goes(r):
    """Pointer and glow show while the app is used; after `release` nothing of this tool keeps running."""
    names = f'vui border: {r.p.pid}', f'vui pulse: {r.p.pid}', 'vui pointer: ' + r.env['VUI_AGENT']; r.tool('click', '100', '300', '--hwnd', r.h)
    for _ in range(50):
        if len(windows_named(*names)) == 3: break
        time.sleep(0.1)
    else: raise AssertionError(f'only {windows_named(*names)}')
    r.tool('click', '100', '300', '--no-pointer'); time.sleep(0.5); assert windows_named(*names) == [*names[:2]], windows_named(*names)
    r.tool('release'); time.sleep(3); assert not windows_named(*names) and not overlays(r), 'the overlay stayed'


def play(bit, i):
    try: r = Rig(bit, i)
    except Exception as e: bad.append(bit); return print(f'{bit}: test app did not start: {e}')
    try:
        tests = [(k, v) for k, v in list(globals().items()) if k.startswith('t_') and (not flt or any(x in k for x in flt))]
        for name, f in tests[i % 3::3]:   # each window takes a third
            t = time.time()
            try: f(r); print(f'ok    {bit} {name[2:]} ({time.time() - t:.1f}s)', flush=True)
            except Exception as e: bad.append(name); print(f'FAIL  {bit} {name[2:]}: {type(e).__name__} {str(e)[:900]}', flush=True)
    finally:
        r.tool('release', '--hwnd', r.h, code=None); r.p.kill()


ts = [threading.Thread(target=play, args=(b, 3 * j + k)) for j, b in enumerate(bits) for k in range(3)]
for t in ts: t.start()
for t in ts: t.join()
print('ALL OK' if not bad else f'{len(bad)} FAILED'); sys.exit(bool(bad))
