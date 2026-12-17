"""Fixed root-custodied enrollment, outside product backup and application input.

The independent administrator accepts provenance, consent, OS/root custody and
exclusion of snapshots/remounters. These observable checks do not attest a kernel
or make a restored/live-cloned host safe. A new boot requires new acceptance.
"""

import hashlib
import json
import os
import re
import resource
import stat
import sys
from pathlib import Path
from uuid import UUID

from ciq_api.agent_history_connection import HistoryConnectionProfile
from ciq_api.agent_history_credentials import enrollment_digest
from ciq_api.agent_history_gcs_witness import GCSWitnessProfile
from ciq_api.agent_history_live_backend import IAMWitnessTokenProfile
from ciq_api.agent_private_file import unique
from ciq_api.agent_single_call_journal import ReviewedCallPin

ERROR = "single_call_installed_enrollment_unavailable"
CONFIG = Path("/etc/cashlessiq-agent/single-call.json")
RECORD = Path("/etc/cashlessiq-agent/runtime.json")
JOURNAL = Path("/var/lib/cashlessiq-agent/single-call/retained")
RECEIPT_UID = 53003


def require(value):
    if not value:
        raise ValueError(ERROR)


def identity(info, *, mutable_directory=False):
    if mutable_directory:
        require(stat.S_ISDIR(info.st_mode) and info.st_nlink > 0)
        # Receipt transactions create/remove SQLite's transient journal under
        # this directory. Retain its original inode, mode and ownership while
        # the history bridge separately validates locked file contents.
        return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid
    return tuple(
        getattr(info, name)
        for name in (
            "st_dev",
            "st_ino",
            "st_mode",
            "st_uid",
            "st_gid",
            "st_nlink",
            "st_size",
            "st_mtime_ns",
            "st_ctime_ns",
        )
    )


class InstalledEnrollment:
    """Retain original parents and files; no replacement, discovery or repair."""

    def __init__(self):
        self._pid, self._handles, self._closed = os.getpid(), [], False
        self.document = self.pin = None

    def _open(self, parent, name, *, directory, maximum=None, receipt_directory=False):
        require(not receipt_directory or directory)
        fd = os.open(
            name,
            os.O_RDONLY
            | os.O_NOFOLLOW
            | os.O_CLOEXEC
            | os.O_NONBLOCK
            | (os.O_DIRECTORY if directory else 0),
            dir_fd=parent,
        )
        self._handles.append((parent, name, fd, None, None, receipt_directory))
        info = os.fstat(fd)
        owner = RECEIPT_UID if receipt_directory else 0
        require(
            info.st_uid == info.st_gid == owner
            and not info.st_mode & 0o022
            and (
                stat.S_ISDIR(info.st_mode)
                if directory
                else stat.S_ISREG(info.st_mode)
                and info.st_nlink == 1
                and stat.S_IMODE(info.st_mode) == 0o600
                and 0 < info.st_size <= maximum
            )
        )
        raw = None if directory else os.pread(fd, maximum + 1, 0)
        require(directory or len(raw) == info.st_size)
        if receipt_directory:
            require(stat.S_IMODE(info.st_mode) == 0o700)
        self._handles[-1] = (parent, name, fd,
                             identity(info, mutable_directory=receipt_directory),
                             raw, receipt_directory)
        return fd, raw

    def load(self, attempt):
        require(
            sys.platform == "linux"
            and os.getresuid() == (0, 0, 0)
            and os.getresgid() == (0, 0, 0)
            and not self._handles
            and attempt.check()
        )
        self.attempt = attempt
        root, _ = self._open(None, "/", directory=True)
        etc, _ = self._open(root, "etc", directory=True)
        parent, _ = self._open(etc, "cashlessiq-agent", directory=True)
        _, raw = self._open(parent, CONFIG.name, directory=False, maximum=65536)
        _, self.record = self._open(parent, RECORD.name, directory=False, maximum=8_000_000)
        doc = json.loads(raw, object_pairs_hook=unique)
        require(
            type(doc) is dict
            and set(doc)
            == {
                "schema",
                "boot_id",
                "os_release_sha256",
                "pin",
                "history_profiles",
                "witness_profile",
                "iam_profile",
                "history_ca_pem",
                "witness_ca_pem",
                "iam_ca_pem",
                "runtime",
                "ready_sha256",
                "operator",
            }
        )
        require(doc["schema"] == "ciq-installed-enrollment-v1")
        self.pin = ReviewedCallPin.model_validate_json(json.dumps(doc["pin"]))
        require(self.pin.protocol == "prepared-single-provider-call-v2")
        require(type(doc["history_profiles"]) is list and len(doc["history_profiles"]) == 3)
        profiles = []
        for item in doc["history_profiles"]:
            require(
                type(item) is dict
                and set(item) == set(HistoryConnectionProfile.__dataclass_fields__)
            )
            profiles.append(
                HistoryConnectionProfile(**{**item, "store_id": UUID(item["store_id"])})
            )
        self.history_profiles = tuple(profiles)
        self.witness = GCSWitnessProfile(
            **{**doc["witness_profile"], "store_id": UUID(doc["witness_profile"]["store_id"])}
        )
        enrollment_digest(self.history_profiles, self.witness)
        require(
            self.witness.pin_sha256 == hashlib.sha256(self.pin.canonical().encode()).hexdigest()
        )
        self.iam = IAMWitnessTokenProfile(**doc["iam_profile"])
        self.iam.validate()
        for field, maximum, digests in (
            ("history_ca_pem", 65536, [p.ca_sha256 for p in self.history_profiles]),
            ("witness_ca_pem", 262144, [self.witness.ca_sha256]),
            ("iam_ca_pem", 262144, [self.iam.ca_sha256]),
        ):
            require(type(doc[field]) is str)
            raw = doc[field].encode("ascii")
            require(
                0 < len(raw) <= maximum
                and all(hashlib.sha256(raw).hexdigest() == d for d in digests)
            )
        require(
            type(doc["runtime"]) is dict
            and set(doc["runtime"])
            == {"revision", "record_sha256", "wheel_manifest_sha256", "native_manifest_sha256"}
        )
        for key, value in doc["runtime"].items():
            require(
                type(value) is str
                and re.fullmatch("[a-f0-9]{" + ("40" if key == "revision" else "64") + "}", value)
            )
        require(hashlib.sha256(self.record).hexdigest() == doc["runtime"]["record_sha256"])
        require(
            type(doc["ready_sha256"]) is str and re.fullmatch("[a-f0-9]{64}", doc["ready_sha256"])
        )
        require(
            type(doc["operator"]) is dict
            and set(doc["operator"]) == {"unit", "invocation_id"}
            and type(doc["operator"]["unit"]) is str
            and re.fullmatch(r"ciq-single-attempt-[a-f0-9]{32}\.service", doc["operator"]["unit"])
            and type(doc["operator"]["invocation_id"]) is str
            and re.fullmatch("[a-f0-9]{32}", doc["operator"]["invocation_id"])
            and doc["operator"]["invocation_id"] != "0" * 32
        )
        require(
            type(doc["boot_id"]) is str
            and str(UUID(doc["boot_id"])) == doc["boot_id"]
            and type(doc["os_release_sha256"]) is str
            and re.fullmatch("[a-f0-9]{64}", doc["os_release_sha256"])
        )
        self.document = doc
        require(self.admit(self.pin) == "fresh")
        return self

    def admit(self, pin):
        require(
            os.getpid() == self._pid
            and not self._closed
            and self.document is not None
            and type(pin) is ReviewedCallPin
            and pin == self.pin
            and self.attempt.check()
        )
        for parent, name, fd, original, raw, receipt_directory in self._handles:
            require(
                original
                == identity(os.fstat(fd), mutable_directory=receipt_directory)
                == identity(os.stat(name, dir_fd=parent, follow_symlinks=False),
                            mutable_directory=receipt_directory)
            )
            if raw is not None:
                require(os.pread(fd, len(raw) + 1, 0) == raw)
        require(
            Path("/proc/sys/kernel/random/boot_id").read_text().strip() == self.document["boot_id"]
            and hashlib.sha256(Path("/usr/lib/os-release").read_bytes()).hexdigest()
            == self.document["os_release_sha256"]
            and Path("/proc/swaps").read_text().splitlines()[1:] == []
            and resource.getrlimit(resource.RLIMIT_CORE) == (0, 0)
            and Path("/proc/sys/fs/suid_dumpable").read_text().strip() == "0"
        )
        # 'fresh' is conditional on the separate administrator's current
        # acceptance of OS provenance/root exclusion. It is not attestation.
        return "fresh"

    def journal(self):
        require(self.admit(self.pin) == "fresh")
        parent = None
        for name in JOURNAL.parts[:-1]:
            parent, _ = self._open(parent, name, directory=True)
        # Root owns the parent and excludes other writers; the fixed receipt
        # UID must be able to traverse it to its own private retained leaf.
        require(stat.S_IMODE(os.fstat(parent).st_mode) == 0o755)
        retained, _ = self._open(parent, JOURNAL.name, directory=True, receipt_directory=True)
        require(self.admit(self.pin) == "fresh")
        return retained

    def close(self):
        require(os.getpid() == self._pid)
        if self._closed:
            return False
        self._closed = True
        handles, self._handles = self._handles, []
        interrupted = None
        failed = False
        for _, _, fd, _, _, _ in reversed(handles):
            try:
                os.close(fd)
            except BaseException as error:
                failed = True
                if interrupted is None and not isinstance(error, Exception):
                    interrupted = error
        self.document = self.pin = self.record = None
        if interrupted is not None:
            raise interrupted
        require(not failed)
        return False
