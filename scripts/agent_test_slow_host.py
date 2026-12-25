"""Disposable-runner stand-in for a small shared-CPU VM, with start timings.

Only the full bundle rehearsal uses this. It caps every process of the runner's
system slice together, as a small VM does, and never touches a role's own fixed
limits. A "starts-" cap begins when the first role appears, so the slowdown lands
on the role starts and not on the history broker that runs before them. Role
timings are read from the kernel's accounting, so they also cover older pinned
releases that cannot report their own start time.
"""

import os
import re
import subprocess
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Thread
from time import monotonic

SLICE = Path("/sys/fs/cgroup/system.slice")
PERCENT = ("unlimited", "150", "100", "75", "50", "35", "25",
           "starts-50", "starts-35", "starts-25", "starts-15")
ROLE = re.compile(r"ciq-single-call-[0-9a-f]{32}-(receipt|provider|custody)")


def cpu_stat(raw):
    """Return (used, throttled) seconds from one cgroup v2 cpu.stat file."""
    values = dict(line.split() for line in raw.splitlines())
    return int(values["usage_usec"]) / 1e6, int(values.get("throttled_usec", 0)) / 1e6


class StartWatch:
    def __init__(self, directory=SLICE, clock=monotonic):
        self.directory, self.clock, self.roles = directory, clock, {}

    def sample(self):
        now = self.clock()
        # Each role group is owned by its attempt's own service group.
        for path in self.directory.glob("ciq-single-attempt-*.service/ciq-single-call-*"):
            matched = ROLE.fullmatch(path.name)
            if matched is None:
                continue
            try:
                used, throttled = cpu_stat((path / "cpu.stat").read_text())
            except (OSError, KeyError, ValueError):
                continue
            first = self.roles.get(path.name, (matched.group(1), now))[1]
            self.roles[path.name] = (matched.group(1), first, now, used, throttled)

    def lines(self):
        ordered = sorted(self.roles.values(), key=lambda value: value[1])
        for index, (role, first, last, used, throttled) in enumerate(ordered):
            following = ordered[index + 1][1] if index + 1 < len(ordered) else None
            gap = "none" if following is None else f"{following - first:.2f}s"
            yield (f"Start timing: {role} next role after {gap}, seen {last - first:.2f}s, "
                   f"CPU {used:.2f}s, held back {throttled:.2f}s")


def quota(value):
    subprocess.run(("/usr/bin/systemctl", "set-property", "--runtime", "system.slice",
                    "CPUQuota=" + value), check=True, timeout=30)


@contextmanager
def slow_host(percent):
    # The caller passed the disposable-runner guard before it created the
    # rehearsal's own database and storage, which that guard refuses later on.
    assert os.environ.get("GITHUB_ACTIONS") == "true" and os.geteuid() == 0
    assert os.environ.get("CIQ_GCP_BUNDLE_TEST") == "1" and percent in PERCENT
    watch, stop, failures = StartWatch(), Event(), []
    late, number = percent.startswith("starts-"), percent.removeprefix("starts-")
    waiting = late

    def cap():
        quota(number + "%")
        assert (SLICE / "cpu.max").read_text().split()[0] == str(int(number) * 1000)

    def poll():
        nonlocal waiting
        while not stop.wait(0.05):
            watch.sample()
            if waiting and watch.roles:
                waiting = False
                try:
                    cap()
                except Exception as error:
                    failures.append(type(error).__name__)

    thread = Thread(target=poll, daemon=True)
    try:
        if percent != "unlimited" and not late:
            cap()
        thread.start()
        yield watch
    finally:
        stop.set()
        if thread.ident is not None:
            thread.join(timeout=35)
        if percent != "unlimited":
            quota("")
        print(f"Synthetic whole-host CPU limit: {percent}", flush=True)
        for line in watch.lines():
            print(line, flush=True)
        if waiting or failures:
            print("FAIL: the start-only CPU limit was not applied", flush=True)
            raise RuntimeError("start-only CPU limit")
