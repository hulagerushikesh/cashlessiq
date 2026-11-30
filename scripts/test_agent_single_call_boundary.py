"""Actual external systemd retirement; guarded disposable root CI, never installer.

All paths/units and native payload are fresh invocation-owned test resources.
Only public source/generated process trees are used. No runtime, credentials,
SQL, provider work, Docker, network configuration or production entry is selected.
"""

import json
import os
import select
import shutil
import signal
import subprocess
import traceback
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

from scripts.test_agent_single_call_cgroup import guard
from scripts.test_agent_single_call_launch import reviewed_binary

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'deploy/agent-controller/systemd/ciq-single-attempt.service.example'
PROBE = ROOT / 'scripts/agent_single_call_boundary_probe.py'


def run(*argv, check=True):
    result = subprocess.run(argv, capture_output=True, timeout=8, check=False)
    if check and result.returncode:
        raise RuntimeError('Whole-attempt disposable command failed')
    return result


def properties(unit):
    raw = run('/usr/bin/systemctl', 'show', '--no-pager', '--all',
              '--property=ActiveState,SubState,MainPID,ControlGroup,InvocationID,Result,NRestarts',
              unit).stdout
    assert len(raw) <= 4096
    return dict(line.split('=', 1) for line in raw.decode().splitlines())


def wait(predicate, seconds):
    end = monotonic() + seconds
    while not predicate():
        if monotonic() >= end:
            raise RuntimeError('Whole-attempt disposable evidence timed out')
        sleep(.02)


def members(path):
    # Only the original fresh fixture subtree, not process-name discovery or
    # product cleanup. Snapshot pidfds are observation evidence only.
    paths = [path, *[p for p in path.rglob('*') if p.is_dir()]]
    return {int(value) for p in paths for value in (p / 'cgroup.procs').read_text().split()}


def scenario(mode, payload):
    nonce = uuid4().hex
    unit = 'ciq-single-attempt-' + nonce + '.service'
    target = Path('/run/systemd/system') / unit
    directory = Path('/run/ciq-attempt-test-' + nonce)
    path = Path('/sys/fs/cgroup/system.slice') / unit
    handles, identifier, mainfd, began = [], None, None, None
    success = False
    try:
        directory.mkdir(mode=0o700)
        binary = directory / 'native'
        with binary.open('xb') as stream:
            stream.write(payload)
        binary.chmod(0o500)
        command = f'/usr/bin/python3 -I -B {PROBE} {directory} {mode}'
        unit_text = SOURCE.read_text().replace(
            'ExecStart=/opt/cashlessiq-agent/approved-coordinator', 'ExecStart=' + command)
        unit_text += ('\nEnvironment=GITHUB_ACTIONS=true '
                      'GITHUB_REPOSITORY=hulagerushikesh/cashlessiq '
                      'CIQ_SINGLE_CALL_BOUNDARY_TEST=1\nStandardError=journal\nStandardOutput=journal\n')
        if mode == 'startup':
            # Injection exercises the manager's startup timeout before main exec.
            # This pre-step is deliberately forbidden by production admission.
            unit_text += 'ExecStartPre=/usr/bin/sleep 300\n'
        with target.open('x') as stream:
            stream.write(unit_text)
        run('/usr/bin/systemctl', 'daemon-reload')
        run('/usr/bin/systemd-analyze', 'verify', '--man=no', str(target))
        began = monotonic()
        run('/usr/bin/systemctl', 'start', '--no-block', unit)
        if mode == 'startup':
            wait(lambda: properties(unit)['ActiveState'] == 'activating' and path.exists(), 3)
        else:
            wait(lambda: (directory / 'ready').is_file()
                 or properties(unit)['ActiveState'] == 'failed', 6)
            if not (directory / 'ready').is_file():
                # Only this public dummy probe's log; never a real plan or service.
                log = run('/usr/bin/journalctl', '--unit=' + unit, '--no-pager',
                          '--lines=90', '--output=cat').stdout.decode()
                raise RuntimeError('Dummy boundary probe failed: ' + log[:12000])
            if mode != 'authority':
                assert json.loads((directory / 'ready').read_text()) == {
                    'native_waiters': 3, 'groups': 3}
                assert len([p for p in path.iterdir() if p.is_dir()]) == 4
            if mode == 'runtime':
                wait(lambda: (directory / 'preexec').is_file(), 2)
        active = properties(unit)
        identifier = active['InvocationID']
        assert len(identifier) == 32 and active['ControlGroup'] == '/system.slice/' + unit
        population = members(path)
        assert population
        if mode in ('runtime', 'coordinator-loss'):
            assert len(population) >= (14 if mode == 'runtime' else 13)
        for pid in population:
            handles.append(os.pidfd_open(pid))
        if mode != 'startup':
            mainfd = os.pidfd_open(int(active['MainPID']))
        if mode == 'coordinator-loss':
            signal.pidfd_send_signal(mainfd, signal.SIGKILL)
        elif mode == 'authority':
            run('/usr/bin/systemctl', 'stop', '--no-block', unit)
        wait(lambda: properties(unit)['ActiveState'] in ('inactive', 'failed'),
             43 if mode == 'runtime' else 8)
        final = properties(unit)
        assert final['InvocationID'] in (identifier, '') and final['NRestarts'] == '0'
        assert final['MainPID'] == '0' and final['ControlGroup'] == ''
        assert final['Result'] == {'runtime': 'timeout', 'startup': 'timeout',
                                   'coordinator-loss': 'signal', 'authority': 'signal'}[mode], final
        assert monotonic() - began < (43 if mode == 'runtime' else 11)
        poll = select.poll()
        for fd in handles:
            poll.register(fd, select.POLLIN)
        wait(lambda: len(poll.poll(0)) == len(handles), 2)
        # Manager removal of this original cgroup requires empty population.
        # No replacement unit/name/PID is used as cleanup authority.
        wait(lambda: not path.exists(), 2)
        success = True
        print('PASS: whole-attempt ' + mode + '; original descendants dead, no restart', flush=True)
    finally:
        for fd in handles:
            os.close(fd)
        if mainfd is not None:
            os.close(mainfd)
        # Fixture emergency stop is NOT counted as accepted product cleanup.
        if target.exists():
            run('/usr/bin/systemctl', 'stop', unit, check=False)
            wait(lambda: properties(unit)['ActiveState'] in ('inactive', 'failed')
                 and not path.exists(), 4)
            target.unlink()
            run('/usr/bin/systemctl', 'reset-failed', unit, check=False)
            run('/usr/bin/systemctl', 'daemon-reload')
        if directory.exists():
            shutil.rmtree(directory)
    assert success and not target.exists() and not directory.exists() and not path.exists()


def main():
    guard()  # BEFORE binary verification, service commands or any host mutation.
    if os.environ.get('CIQ_SINGLE_CALL_BOUNDARY_TEST') != '1':
        raise SystemExit('Whole-attempt acceptance requires explicit disposable CI')
    payload = reviewed_binary()
    def interrupted(_signum, _frame):
        raise SystemExit('Interrupted; retiring original whole-attempt fixture')
    signal.signal(signal.SIGTERM, interrupted)
    failures = []
    for mode in ('startup', 'authority', 'coordinator-loss', 'runtime'):
        try:
            scenario(mode, payload)
        except Exception:
            # Each scenario has independent original ownership and finally cleanup.
            # Finish the other checks so one fixture assertion does not hide them.
            failures.append(mode)
            print('FAIL: whole-attempt ' + mode, flush=True)
            traceback.print_exc(limit=8)
    if failures:
        raise SystemExit('Whole-attempt acceptance incomplete: ' + ', '.join(failures))
    print('PASS: all original whole-attempt units, process trees and fixture paths retired')


if __name__ == '__main__':
    main()
