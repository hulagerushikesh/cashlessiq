"""Bounded private fixture stdin/receipt stream; never print payload contents."""

import json
import os
import re
import select
from time import monotonic

MAX_RECEIPT = 400_000
MAX_CONTROL = 24_000


class PairStream:
    def __init__(self, process, emit=print):
        self.process, self.emit = process, emit
        self.pending = bytearray()

    def send(self, document):
        raw = json.dumps(document, separators=(",", ":")).encode() + b"\n"
        if not 0 < len(raw) <= MAX_CONTROL:
            raise ValueError("Synthetic fixture control refused")
        self.process.stdin.write(raw)
        self.process.stdin.flush()

    def _line(self, deadline):
        while b"\n" not in self.pending:
            remaining = deadline - monotonic()
            if remaining <= 0 or not select.select([self.process.stdout], [], [], remaining)[0]:
                raise TimeoutError("Synthetic fixture receipt deadline")
            raw = os.read(self.process.stdout.fileno(), 16384)
            if not raw:
                raise RuntimeError("Synthetic fixture exited before expected receipt")
            self.pending.extend(raw)
            if len(self.pending) > MAX_RECEIPT:
                raise ValueError("Synthetic fixture receipt too large")
        line, _, remainder = self.pending.partition(b"\n")
        self.pending = remainder
        return line.decode("utf-8", errors="replace")

    def receive(self, kind, *, seconds):
        deadline = monotonic() + seconds
        prefix = "CIQ_" + kind + " "
        while True:
            line = self._line(deadline)
            if line.startswith(prefix):
                value = json.loads(line[len(prefix) :])
                if type(value) is not dict:
                    raise ValueError("Synthetic fixture receipt refused")
                return value
            if line.startswith("CIQ_"):
                raise ValueError("Unexpected synthetic fixture receipt order")
            if re.fullmatch(r"(PASS|FAIL): [A-Za-z0-9 .,:/;()_-]{1,220}", line):
                self.emit(line)
