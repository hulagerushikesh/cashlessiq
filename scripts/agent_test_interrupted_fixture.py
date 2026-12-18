"""Inspect and archive a stopped, unadmitted synthetic test fixture.

The independent operator verifies the captured image with the pinned original
runtime and the prior READY receipt before approving its exact archive digest.
This helper never repairs or deletes a journal or opens an authority.
"""

import base64
import fcntl
import grp
import hashlib
import json
import os
import pwd
import re
import stat
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

RUNTIME = Path('/opt/cashlessiq-agent')
CONFIG = Path('/etc/cashlessiq-agent')
JOURNAL = Path('/var/lib/cashlessiq-agent')
VOLATILE = tuple(Path('/run') / name for name in (
    'ciq-full-live', 'cashlessiq-agent', 'ciq-agent-host', 'ciq-agent-custody',
    'ciq-agent-single-call', 'ciq-agent-provider',
))


def require(condition):
    if not condition:
        raise RuntimeError('interrupted synthetic fixture requires review')


def present(path):
    return path.exists() or path.is_symlink()


def directory(path, uid, mode, names):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == info.st_gid == uid
            and stat.S_IMODE(info.st_mode) == mode and set(os.listdir(path)) == set(names))
    require(not os.path.ismount(path))


@contextmanager
def opened(path, uid, maximum):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == info.st_gid == uid
                and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1
                and info.st_size <= maximum and os.path.samestat(info, path.lstat()))
        data = os.read(fd, maximum + 1)
        after = os.fstat(fd)
        require(len(data) == info.st_size and os.path.samestat(info, after)
                and (info.st_mode, info.st_uid, info.st_gid, info.st_nlink,
                     info.st_size, info.st_mtime_ns, info.st_ctime_ns)
                == (after.st_mode, after.st_uid, after.st_gid, after.st_nlink,
                    after.st_size, after.st_mtime_ns, after.st_ctime_ns))
        yield fd, data
    finally:
        os.close(fd)


def docker(*args):
    return subprocess.check_output(('docker', *args), timeout=15)


def stopped_container():
    ids = docker('ps', '-aq', '--no-trunc', '--filter', 'label=ciq.synthetic-session')
    ids = ids.decode().splitlines()
    require(len(ids) <= 1)
    if not ids:
        return None
    identifier = ids[0]
    require(re.fullmatch(r'[a-f0-9]{64}', identifier))
    row, = json.loads(docker('inspect', identifier))
    name = row['Name'].removeprefix('/')
    host = row['HostConfig']
    require(row['Id'] == identifier and re.fullmatch(r'ciq-full-clinical-[a-f0-9]{32}', name)
            and row['Config']['Labels'].get('ciq.synthetic-session') == name
            and row['State']['Running'] is False and row['State']['Restarting'] is False
            and row['Config']['Image'] == row['Image']
            and re.fullmatch(r'sha256:[a-f0-9]{64}', row['Image'])
            and host['NetworkMode'] == 'none' and host['ReadonlyRootfs'] is True
            and not host['Binds'] and not host['PortBindings'] and not host['Privileged']
            and host['RestartPolicy']['Name'] == 'no'
            and all(mount['Type'] == 'tmpfs' for mount in row['Mounts']))
    return identifier


def lookup(function, key):
    try:
        return function(key)
    except KeyError:
        return None


def fixture_identities():
    active_uids = set(map(int, subprocess.check_output(('ps', '-eo', 'uid='), timeout=5).split()))
    identities = []
    for name, uid in (('ciq-agent-custody', 53002), ('ciq-agent-receipt', 53003),
                      ('ciq-agent-provider', 53004)):
        user, group = lookup(pwd.getpwnam, name), lookup(grp.getgrnam, name)
        require(user == lookup(pwd.getpwuid, uid) and group == lookup(grp.getgrgid, uid)
                and uid not in active_uids)
        if user is not None:
            require(user.pw_uid == user.pw_gid == uid and user.pw_dir == '/nonexistent'
                    and user.pw_shell == '/usr/sbin/nologin' and group is not None)
            shadow = subprocess.check_output(('getent', 'shadow', name), timeout=5).split(b':', 2)
            require(shadow[:2] == [name.encode(), b'!'])
        if group is not None:
            require(group.gr_gid == uid and not group.gr_mem
                    and all(p.pw_name == name for p in pwd.getpwall() if p.pw_gid == uid))
        if user is not None or group is not None:
            identities.append({'name': name, 'user': user is not None, 'group': group is not None})
    return identities


@contextmanager
def capture():
    require(not any(present(path) for path in VOLATILE))
    require(not any(path.name.startswith('ciq-single-attempt-')
                    for path in Path('/run/systemd/system').iterdir()))
    require(present(CONFIG) == present(JOURNAL))
    runtime_present = present(RUNTIME)
    if runtime_present:
        directory(RUNTIME, 0, 0o755, ())
    receipt = {'runtime_empty': runtime_present, 'container': stopped_container(),
               'identities': fixture_identities(),
               'journal_image': None, 'runtime_sha256': None}
    if not present(JOURNAL):
        yield receipt
        return
    directory(CONFIG, 0, 0o700, ('runtime.json',))
    directory(JOURNAL, 0, 0o755, ('single-call',))
    parent = JOURNAL / 'single-call'
    directory(parent, 0, 0o755, ('retained',))
    leaf = parent / 'retained'
    directory(leaf, 53003, 0o700, ('single-call.lock', 'single-call.sqlite3'))
    with opened(CONFIG / 'runtime.json', 0, 2 * 1024 * 1024) as (_, record), opened(
        leaf / 'single-call.lock', 53003, 0
    ) as (lock, _):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with opened(leaf / 'single-call.sqlite3', 53003, 262144) as (_, image):
            require(100 <= len(image) <= 262144)
            receipt['journal_image'] = base64.b64encode(image).decode()
            receipt['runtime_sha256'] = hashlib.sha256(record).hexdigest()
            yield receipt


def canonical(receipt):
    return json.dumps(receipt, sort_keys=True, separators=(',', ':')).encode()


def archive(receipt, expected):
    digest = hashlib.sha256(canonical(receipt)).hexdigest()
    require(re.fullmatch(r'[0-9a-f]{64}', expected) and digest == expected)
    if receipt['journal_image'] is not None:
        # Preserve the exact original bytes and permissions in distinct root-only
        # directories on the same filesystems. Never adopt an earlier archive.
        roots = (JOURNAL, CONFIG)
        destinations = [p.with_name(p.name + '-interrupted-' + digest[:24]) for p in roots]
        require(not any(present(path) for path in destinations))
        for root, destination in zip(roots, destinations, strict=True):
            destination.mkdir(mode=0o700)
            root.rename(destination / root.name)
    if receipt['runtime_empty']:
        RUNTIME.rmdir()
    if receipt['container'] is not None:
        require(stopped_container() == receipt['container'])
        docker('rm', receipt['container'])
        require(stopped_container() is None)
    require(fixture_identities() == receipt['identities'])
    for identity in receipt['identities']:
        name = identity['name']
        if identity['user']:
            subprocess.check_call(('userdel', name), timeout=10)
        if lookup(grp.getgrnam, name) is not None:
            subprocess.check_call(('groupdel', name), timeout=10)
    require(not fixture_identities())
    require(not any(present(path) for path in (JOURNAL, CONFIG, RUNTIME)))


def main():
    require(sys.platform == 'linux' and os.geteuid() == 0)
    require(sys.argv[1:] in (['inspect'], ['archive']))
    with capture() as receipt:
        if sys.argv[1] == 'inspect':
            print(canonical(receipt).decode(), flush=True)
        else:
            expected = sys.stdin.read(66).strip()
            archive(receipt, expected)
            print('PASS: exact interrupted synthetic evidence archived '
                  'and empty mountpoint retired',
                  flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        raise SystemExit('FAIL: interrupted synthetic fixture requires review') from None
