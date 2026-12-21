"""Fixed installed coordinator entry; never an application route or plugin."""

import os
import sys

from pydantic import SecretStr

from ciq_api.agent_coordinator_diagnostic import capture_refusal, remember_refusal
from ciq_api.agent_history_live_backend import DelegatedHistoryCredentialBackend
from ciq_api.agent_installed_enrollment import InstalledEnrollment, require
from ciq_api.agent_installed_handoff import InstalledHandoff
from ciq_api.agent_single_call_coordinator import SingleCallCoordinator, SingleCallSelection
from ciq_api.agent_single_call_runner import SingleCallPlan


class InstalledLauncher:
    """Inert owner; select after boundary, private material after remote claim."""

    def __init__(self):
        self._pid, self._owners, self._closed = os.getpid(), [], False

    def select(self, attempt):
        require(os.getpid() == self._pid and not self._closed and not self._owners)
        enrollment = InstalledEnrollment()
        self._owners.append(enrollment)  # Retain BEFORE opening any configuration.
        enrollment.load(attempt)
        handoff = InstalledHandoff()
        self._owners.append(handoff)
        handoff.connect(attempt, enrollment.document["operator"])
        doc = enrollment.document
        backend = DelegatedHistoryCredentialBackend(
            attempt,
            history_profiles=enrollment.history_profiles,
            witness_profile=enrollment.witness,
            history_ca_pem=doc["history_ca_pem"].encode("ascii"),
            iam_profile=enrollment.iam,
            iam_ca_pem=doc["iam_ca_pem"].encode("ascii"),
            acquire_bootstrap=handoff.credentials,
        )
        self._owners.append(backend)

        def material(*, writer, recovery):
            require(enrollment.admit(enrollment.pin) == "fresh")
            # Only the protected session calls this AFTER its independent claim.
            raw = handoff.exchange("material", {"pin_sha256": enrollment.witness.pin_sha256})
            require(
                set(raw) == {"custody", "provider_token"} and type(raw["provider_token"]) is str
            )
            import json

            custody = SingleCallPlan.model_validate_json(json.dumps(raw["custody"]))
            require(custody.pin == enrollment.pin)
            # The source waits for EOF after the final validated handoff. Close
            # before the slower publication path, within its original unit bound.
            handoff.close()
            self._owners.remove(handoff)
            return {
                "custody": custody,
                "token": SecretStr(raw["provider_token"]),
                "record": enrollment.record,
                **doc["runtime"],
                "journal_directory_fd": enrollment.journal(),
                "ready_sha256": doc["ready_sha256"],
            }

        return SingleCallSelection(
            enrollment.pin,
            enrollment.history_profiles,
            enrollment.witness,
            doc["history_ca_pem"].encode("ascii"),
            doc["witness_ca_pem"].encode("ascii"),
            backend,
            material,
            enrollment,
        )

    def close(self):
        require(os.getpid() == self._pid)
        if self._closed:
            return False
        self._closed = True
        owners, self._owners = self._owners, []
        errors = []
        for owner in reversed(owners):
            try:
                owner.close()
            except BaseException as error:
                errors.append(error)
        if errors:
            raise next(
                (e for e in errors if not isinstance(e, Exception)),
                ValueError("installed_cleanup_unconfirmed"),
            )
        return False


def main():
    # The fixed installed shell wrapper execs this in-place under PID 1's bound.
    # No command, config pathname, module selector or credentials from argv/env.
    if len(sys.argv) != 1 or not sys.flags.isolated or not sys.flags.dont_write_bytecode:
        return 125
    with capture_refusal() as refusal:
        result = 125
        try:
            result = run_installed()
            return result
        except BaseException as error:
            remember_refusal(error)
            raise
        finally:
            if result != 0:
                refusal.report()


def run_installed():
    launcher = InstalledLauncher()
    try:
        result = SingleCallCoordinator(launcher.select, selection_owner=launcher).run()
        return 0 if result.outcome == "published" and result.cleanup_confirmed else 125
    except Exception as error:
        remember_refusal(error)
        return 125
    finally:
        interrupted = sys.exception()
        try:
            launcher.close()  # Also covers failure to acquire the original boundary.
        except BaseException:
            if interrupted is not None and not isinstance(interrupted, Exception):
                raise interrupted from None
            raise


if __name__ == "__main__":
    raise SystemExit(main())
