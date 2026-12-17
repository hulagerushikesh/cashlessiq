"""Launch one already-approved private test controller independently of chat I/O."""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path


def write_new(path, value):
    with path.open('x') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')


def launch(base):
    if not (base / 'approval.json').is_file() or any((base / name).exists() for name in (
        'iam-intent', 'start-intent', 'detached-intent.json', 'detached-result.json',
    )):
        raise RuntimeError('fresh explicit approval required')
    write_new(base / 'detached-intent.json', {'utc': datetime.now(UTC).isoformat()})
    with (base / 'test-window.log').open('xb') as log:
        child = subprocess.Popen(
            [sys.executable, '-B', str(Path(__file__).resolve()), '--supervise', str(base)],
            cwd=base, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    write_new(base / 'detached-pid.json', {'pid': child.pid})
    print('PASS: approved controller started in a detached process session', flush=True)


def supervise(base):
    if not (base / 'detached-intent.json').is_file():
        raise RuntimeError('fresh detached launch required')
    write_new(base / 'detached-supervisor.json', {'pid': os.getpid()})
    # The original controller verifies the approved window and sealed hashes,
    # enforces one start per VM, owns cleanup and has a separate watchdog.
    result = subprocess.run([sys.executable, '-B', str(base / 'cloud.py'), 'test'],
                            stdin=subprocess.DEVNULL, check=False)
    write_new(base / 'detached-result.json', {'exit_code': result.returncode,
                                             'utc': datetime.now(UTC).isoformat()})


def main():
    os.umask(0o077)
    if len(sys.argv) != 3 or sys.argv[1] not in ('--launch', '--supervise'):
        raise SystemExit(125)
    base = Path(sys.argv[2]).resolve(strict=True)
    if sys.argv[1] == '--launch':
        launch(base)
    else:
        supervise(base)


if __name__ == '__main__':
    main()
