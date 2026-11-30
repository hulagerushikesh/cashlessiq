"""Shared process checks with stdlib imports only; never allocate or activate.

Receipt/provider startup must not import the clinical claim, SQL driver or ledger
merely to check its process environment. Native role-specific guards remain in
addition to these unchanged common conditions.
"""

import os
import sys
from pathlib import Path


def require(value):
    if not value:
        raise ValueError("claim_denied")


def guard_process():
    require(sys.platform == "linux" and sys.flags.isolated and sys.dont_write_bytecode
            and len(sys.argv) == 1)
    uid, gid = os.getuid(), os.getgid()
    require(uid > 0 and gid > 0 and os.getresuid() == (uid,) * 3
            and os.getresgid() == (gid,) * 3 and set(os.getgroups()) <= {gid})
    # libpq/Python/cloud configuration cannot supply implicit alternate identities.
    # CPython can add LC_CTYPE itself while coercing the initial C locale.
    require(set(os.environ) <= {"PATH", "LANG", "LC_ALL", "LC_CTYPE"})
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines())
    require(status["NoNewPrivs"].strip() == "1" and all(
        int(status[key].strip(), 16) == 0 for key in ("CapInh", "CapPrm", "CapEff", "CapAmb")
    ))


def alarm(_signum, _frame):
    raise TimeoutError
