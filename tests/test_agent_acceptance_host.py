from scripts import check_agent_acceptance_host as host


def test_readiness_reports_all_failed_and_subsequent_gates():
    messages = []

    def unavailable():
        raise OSError("private host detail")

    assert not host.report({
        "one": lambda: False,
        "two": unavailable,
        "three": lambda: True,
    }, emit=messages.append)
    assert messages == [
        "FAIL: readiness gate one",
        "FAIL: readiness gate two",
        "PASS: readiness gate three",
    ]


def test_preflight_has_no_git_dependency_and_defers_memory_until_preview_stops():
    assert "git" not in host.checks("execution", False)
    assert "available-memory" not in host.checks("execution", False)
    assert "available-memory" in host.checks("execution", True)
    assert "clock-synchronized" in host.checks("history", False)
