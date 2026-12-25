"""In-memory conditional-object service for offline and disposable SQL tests.

This is NOT off-host custody, a cloud emulator or production authentication.
"""

from threading import Lock

from ciq_api.agent_history_witness import VersionedWitnessHead


class ConditionalWitness:
    def __init__(self, head):
        self.current = VersionedWitnessHead(1, head)
        self.events, self.lock = [], Lock()
        self.fault = None

    def read(self):
        self.events.append("read")
        if self.fault in {"read", "unavailable"} or (
                self.fault == "confirm" and self.current.head.status == "pending"):
            raise OSError("PRIVATE witness unavailable")
        return self.current

    def replace(self, before, head):
        with self.lock:
            self.events.append(head.status)
            if self.fault in {"before-"+head.status, "unavailable"}:
                raise OSError("PRIVATE pre-CAS failure")
            if before != self.current:
                raise OSError("PRIVATE conditional conflict")
            self.current = VersionedWitnessHead(before.generation+1, head)
            if self.fault == "after-"+head.status:
                raise OSError("PRIVATE post-CAS ACK loss")
            return self.current
