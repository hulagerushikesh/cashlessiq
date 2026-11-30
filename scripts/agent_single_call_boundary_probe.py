"""Test child only: original kernel owners plus deliberately blocked dummy work."""

import json
import os
import signal
import subprocess
import sys
from pathlib import Path
from time import monotonic, sleep

# Fixed public checkout, only this explicitly guarded CI harness selects this file.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'apps/api/src'))


def main():
    if (sys.platform != 'linux' or os.geteuid() != 0
        or os.environ.get('GITHUB_ACTIONS') != 'true'
        or os.environ.get('GITHUB_REPOSITORY') != 'hulagerushikesh/cashlessiq'
        or os.environ.get('CIQ_SINGLE_CALL_BOUNDARY_TEST') != '1'):
        raise SystemExit('Whole-attempt probe requires disposable CI')
    from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary
    from ciq_api.agent_single_call_cgroup import OwnedSingleCallCgroup
    from ciq_api.agent_single_call_launch import OwnedSingleCallLaunch

    destination, mode = Path(sys.argv[1]), sys.argv[2]
    try:
        boundary = OwnedSingleCallBoundary.acquire()  # FIRST: before test allocation.
    except BaseException as error:
        # Public synthetic fixture only: report source coordinates and fixed
        # manager properties, not arbitrary exception text/private application state.
        from ciq_api.agent_single_call_boundary import DYNAMIC, POLICY, membership
        context = error
        for _ in range(4):
            if context is None:
                break
            trace = context.__traceback__
            while trace is not None:
                print('BOUNDARY_COORD', Path(trace.tb_frame.f_code.co_filename).name,
                      trace.tb_lineno, flush=True)
                trace = trace.tb_next
            context = context.__context__
        unit = membership().rsplit('/', 1)[-1]
        result = subprocess.run(
            ('/usr/bin/systemctl', 'show', '--all', '--no-pager',
             '--property=' + ','.join(sorted(set(POLICY) | DYNAMIC)), unit),
            capture_output=True, timeout=2, check=False)
        print('BOUNDARY_PUBLIC_MANAGER', result.stdout[:16384].decode(), flush=True)
        raise
    if mode == 'authority':
        (destination / 'ready').write_text('authority\n')
        signal.pause()  # Dummy authority never returns; manager stop remains independent.
        raise AssertionError('Blocked authority returned')
    owners, children = [], []
    for role in ('receipt', 'provider', 'custody'):
        group, gate = OwnedSingleCallCgroup(role, attempt=boundary), OwnedSingleCallLaunch()
        owners.append((group, gate))
        group.prepare()
        gate.prepare()
        process = subprocess.Popen(
            (str(destination / 'native'), role, str(group.take_descriptor()),
             str(gate.take_descriptor())), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd='/',
            env={'LANG': 'C.UTF-8'}, pass_fds=(group._group, gate._child.fileno()),
            start_new_session=True)
        children.append(process)
        gate.release_descriptor()
        end = monotonic() + 1
        while not gate.receive():
            assert monotonic() < end
            sleep(.005)
        # Real reviewed native ROOT waiter, stopped BEFORE START. No application
        # or provider is activated. Its own timer cannot handle SIGSTOP.
        signal.pidfd_send_signal(gate._pidfd, signal.SIGSTOP)
        path = Path('/sys/fs/cgroup') / boundary._path.lstrip('/') / group.name
        (path / 'nested').mkdir()
        dummy = '''import os,signal,time
from pathlib import Path
path=Path(PATH)
(path/'cgroup.procs').write_text('0\\n')
if os.fork()==0:
    os.setsid()
    (path/'nested/cgroup.procs').write_text('0\\n')
    os.fork()
os.setgroups([])
os.setresgid(53002,53002,53002)
os.setresuid(53002,53002,53002)
signal.signal(signal.SIGTERM,signal.SIG_IGN)
os.write(1,b'READY\\n')
time.sleep(300)
'''.replace('PATH', repr(str(path)))
        child = subprocess.Popen(('/usr/bin/python3', '-I', '-B', '-c', dummy),
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, cwd='/', env={'LANG': 'C.UTF-8'},
                                 start_new_session=True)
        children.append(child)
        # Bounded by enclosing manager even if a broken dummy never writes.
        assert child.stdout.read(18) == b'READY\n' * 3
    assert boundary.check()
    (destination / 'ready').write_text(json.dumps({'native_waiters': 3, 'groups': 3}))
    if mode == 'runtime':
        # Popen is blocked waiting for its child to exec, while that allocator's
        # child is stuck before exec in the SAME coordinator leaf. No pidfd can
        # have been handed back by this allocation. PID 1 still owns both.
        def blocked_before_exec():
            (destination / 'preexec').write_text('blocked\n')
            signal.pause()
        subprocess.Popen(('/usr/bin/sleep', '300'), preexec_fn=blocked_before_exec,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, cwd='/', env={'LANG': 'C.UTF-8'})
        raise AssertionError('Blocked allocator returned')
    assert mode == 'coordinator-loss'
    signal.pause()
    raise AssertionError('Blocked coordinator returned')


if __name__ == '__main__':
    main()
