"""`update`: bring this folder to the newest release. Only published releases count, never half-finished work, and the
old version comes back when the new one does not pass its own check. Installing always needs the command; on its own the
tool only looks once a day whether there is something new (`update off` stops that)."""
import os, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
VERSION = '1.1.0'
PAGE = 'https://github.com/aywalh/mlabesss-computer-use/releases/latest'
OFF, SEEN = os.path.join(HERE, 'update-off.txt'), os.path.join(HERE, 'update-seen.txt')   # SEEN: newest release at the last look
HIDDEN = 0x08000000   # CREATE_NO_WINDOW


def number(tag):
    m = re.fullmatch(r'v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})', tag.strip()); return tuple(map(int, m.groups())) if m else None


def latest():
    """Tag of the newest release. GitHub answers this address by naming it; nothing about this PC is sent."""
    import urllib.request
    with urllib.request.urlopen(urllib.request.Request(PAGE, method='HEAD', headers={'User-Agent': 'mlabesss-computer-use'}), timeout=15) as r: tag = r.url.rsplit('/', 1)[-1]
    if not number(tag): raise OSError('no release found')
    return tag


def look():
    """The daily look, in a process of its own."""
    open(SEEN, 'a').close(); os.utime(SEEN)   # also when offline: try again tomorrow, not at every command
    tag = latest()
    with open(SEEN, 'w') as f: f.write(tag)


def hint():
    """One line about a newer release, or None. Never waits for the network."""
    if os.path.exists(OFF) or os.environ.get('VUI_NO_UPDATE'): return None
    try: age = time.time() - os.path.getmtime(SEEN); tag = open(SEEN).read(40)
    except OSError: age, tag = 1e9, ''
    if age > 86400:
        subprocess.Popen([sys.executable, os.path.join(HERE, 'mlabesss-computer-use.py'), 'update', 'look'], creationflags=HIDDEN | 0x200, close_fds=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if (number(tag) or (0,)) > number(VERSION): return f'Version {tag.lstrip("v")} is out (this is {VERSION}). Tell the user; if they agree, run: mlabesss-computer-use.py update'


def git(*a):
    r = subprocess.run(['git', '-C', HERE, *a], capture_output=True, text=True, encoding='utf-8', errors='replace', creationflags=HIDDEN, env=dict(os.environ, GIT_TERMINAL_PROMPT='0'))
    if r.returncode: raise OSError(f'git {a[0]}: {(r.stderr or r.stdout).strip()[-400:]}')
    return r.stdout.strip()


def swap(*a):
    """A git command that exchanges files. Python recognises its compiled copies by size and second, so drop them too."""
    git(*a); shutil.rmtree(os.path.join(HERE, '__pycache__'), ignore_errors=True)


def packages():
    with open(os.path.join(HERE, 'requirements.txt'), 'rb') as f: return f.read().replace(b'\r\n', b'\n')


def ready(install):
    """Install changed packages (pip refuses anything without the listed hash) and let the version on disk check itself."""
    pip = [sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check', '--quiet', '--only-binary', ':all:', '--require-hashes', '-r', os.path.join(HERE, 'requirements.txt')]
    for cmd in [pip] * install + [[sys.executable, os.path.join(HERE, 'mlabesss-computer-use.py'), 'check']]:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', creationflags=HIDDEN)
        if r.returncode: raise OSError((r.stderr or r.stdout).strip()[-400:])


def update():
    tag = latest()
    if number(tag) <= number(VERSION): return f'{VERSION} is the newest version'
    try: top = git('rev-parse', '--show-toplevel')
    except (OSError, FileNotFoundError): top = ''
    if not top or not os.path.samefile(top, HERE): raise OSError(f'this folder was not installed with git clone, so it cannot update itself. Get {tag} from {PAGE}')
    if git('status', '--porcelain', '--untracked-files=no'): raise OSError('files in this folder were changed by hand; nothing was updated. See: git status')
    old, before = git('rev-parse', 'HEAD'), packages()
    git('fetch', '--quiet', 'origin', f'refs/tags/{tag}:refs/tags/{tag}'); swap('merge', '--quiet', '--ff-only', f'refs/tags/{tag}')
    install = packages() != before
    try: ready(install)
    except OSError as e:
        swap('reset', '--quiet', '--keep', old)
        if install: ready(True)
        raise OSError(f'{tag} did not pass its check on this PC, {VERSION} is back in place. Reason: {e}')
    return f'updated from {VERSION} to {tag.lstrip("v")}. What is new: {os.path.join(HERE, "CHANGELOG.md")}'


def main(a, busy):
    if a == ['off']: open(OFF, 'w').close(); print('no more daily look for new versions; `update` still works'); return
    if a == ['on']: os.path.exists(OFF) and os.remove(OFF); print('looks once a day for a new version'); return
    if a == ['look']: return look()
    if a == ['check']: t = latest(); print(f'newest: {t.lstrip("v")}, installed: {VERSION}'); return
    if a: sys.exit('usage: update [check | off | on]')
    if busy: sys.exit('an agent is using an app right now; run `release` first, then update')
    print(update())
