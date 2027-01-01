"""Checks `update` against a made-up release server: a local git repository. Needs no network and touches no real install.
   python selftest/updatetest.py"""
import os, re, shutil, stat, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); TMP = tempfile.mkdtemp(prefix='mlabesss-update-'); SRC, USER = os.path.join(TMP, 'server'), os.path.join(TMP, 'user ü')
ENV = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@t', GIT_CONFIG_GLOBAL=os.devnull); ENV.pop('PYTHONDONTWRITEBYTECODE', None)   # with compiled copies, like on a user's PC


def run(*a, cwd=None): return subprocess.run(a, cwd=cwd, env=ENV, capture_output=True, text=True, encoding='utf-8', errors='replace')
def git(*a, cwd=SRC): r = run('git', *a, cwd=cwd); assert not r.returncode, r.stderr; return r.stdout.strip()
def read(d, f): return open(os.path.join(d, f), encoding='utf-8').read()
def write(d, f, t): open(os.path.join(d, f), 'w', encoding='utf-8', newline='\n').write(t)
def release(v, **files):
    write(SRC, 'update.py', re.sub(r"VERSION = '.*'", f"VERSION = '{v}'", read(SRC, 'update.py'), count=1))
    for f, t in files.items(): write(SRC, f + '.py', t)
    git('add', '-A'); git('commit', '-qm', v); git('tag', 'v' + v)
def update(tag, *a):
    r = run(sys.executable, '-c', 'import sys;sys.path.insert(0,sys.argv[1]);import update as u;u.latest=lambda:sys.argv[2]\ntry:u.main(sys.argv[3:],False)\nexcept OSError as e:print("NO",e)', USER, tag, *a); return r.stdout + r.stderr
def version(): return re.search(r"VERSION = '(.*)'", read(USER, 'update.py'))[1]


try:
    now = re.search(r"VERSION = '(.*)'", read(ROOT, 'update.py'))[1]
    assert re.search(r'^## (\S+)', read(ROOT, 'CHANGELOG.md'), re.M)[1] == now, 'CHANGELOG.md and VERSION in update.py must name the same version'
    os.makedirs(SRC); git('init', '-qb', 'main'); [shutil.copy(os.path.join(ROOT, f), SRC) for f in ('mlabesss-computer-use.py', 'tool.py', 'uia.py', 'overlay.py', 'update.py', 'requirements.txt', 'CHANGELOG.md', '.gitignore')]
    good = read(SRC, 'tool.py'); release('1.0.5'); git('clone', '-q', SRC, USER, cwd=TMP)
    assert 'is the newest version' in update('v1.0.5'), 'same version'; assert 'is the newest version' in update('v0.9.0'), 'older version'
    release('1.0.6'); write(SRC, 'tool.py', 'half-finished work('); git('commit', '-qam', 'work in progress')
    out = update('v1.0.6'); assert 'updated from 1.0.5 to 1.0.6' in out and version() == '1.0.6' and read(USER, 'tool.py') == good, out
    assert not [f for f in os.listdir(os.path.join(USER, '__pycache__')) if f.startswith('update.')], 'the compiled copy of the old version is still there'
    release('1.0.7'); out = update('v1.0.7'); assert '1.0.6 is back in place' in out and version() == '1.0.6' and read(USER, 'tool.py') == good, out   # tool.py is broken there
    release('1.0.8', tool=good); write(USER, 'uia.py', '# my own change\n'); out = update('v1.0.8'); assert 'changed by hand' in out and version() == '1.0.6' and read(USER, 'uia.py') == '# my own change\n', out
    git('checkout', '-q', '--', 'uia.py', cwd=USER); out = update('v1.0.8'); assert version() == '1.0.8', out
    out = update('v1.0.9'); assert out.startswith('NO git fetch') and version() == '1.0.8', out   # announced but not there
    for f in ('off', 'on'): update('', f)
    shutil.copytree(USER, USER + '2', ignore=shutil.ignore_patterns('.git')); USER += '2'; out = update('v1.0.9'); assert 'not installed with git clone' in out, out
    print('ALL OK')
finally: shutil.rmtree(TMP, onexc=lambda f, p, e: (os.chmod(p, stat.S_IWRITE), f(p)))
