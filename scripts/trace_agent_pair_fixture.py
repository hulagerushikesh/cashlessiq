"""Public fixture diagnostics only. Outputs code coordinates, never exception text."""

import runpy
import sys

MODULES = {
    "source": "ciq_api.agent_installed_operator",
    "coordinator": "ciq_api.agent_single_call_installed",
}


def trace(frame, event, arg):
    module = frame.f_globals.get("__name__") or ""
    if event == "call":
        if module == "__main__" or module.startswith("ciq_api.agent_"):
            frame.f_trace_lines = False
            return trace
        return None
    if event == "exception" and arg[0] not in (GeneratorExit, StopIteration):
        name = frame.f_code.co_filename.rsplit("/", 1)[-1]
        print(f"{name}:{frame.f_lineno}:{arg[0].__name__}", file=sys.stderr, flush=True)
    if (
        event == "return"
        and frame.f_code.co_name == "run"
        and module == "ciq_api.agent_single_call_supervisor"
    ):
        supervisor = frame.f_locals["self"]
        print(
            f"supervisor site:{supervisor.failure_site!r}:roles:{supervisor._owned!r}",
            file=sys.stderr,
            flush=True,
        )
        for role, owner in supervisor._host._owners.items():
            collected = owner._collected
            print(
                f"role:{role}:exit:{None if collected is None else collected.exit_code}",
                file=sys.stderr,
                flush=True,
            )
    return trace


if __name__ == "__main__":
    selected = MODULES[sys.argv[1]]
    sys.argv = [selected]
    sys.settrace(trace)
    runpy.run_module(selected, run_name="__main__", alter_sys=True)
