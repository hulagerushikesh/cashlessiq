from scripts.agent_test_slow_host import StartWatch, cpu_stat

SERVICE = "ciq-single-attempt-" + "b" * 32 + ".service"


def group(parent, role, used):
    path = parent / SERVICE / f"ciq-single-call-{'a' * 32}-{role}"
    path.mkdir(exist_ok=True, parents=True)
    (path / "cpu.stat").write_text(f"usage_usec {used}\nuser_usec 1\nthrottled_usec 250000\n")
    return path


def test_start_timings_come_from_the_order_in_which_role_groups_appear(tmp_path):
    now = [10.0]
    watch = StartWatch(tmp_path, clock=lambda: now[0])
    (tmp_path / "docker.service").mkdir()
    group(tmp_path, "receipt", 100_000)
    watch.sample()
    now[0] = 12.5
    group(tmp_path, "receipt", 900_000)
    group(tmp_path, "provider", 50_000)
    watch.sample()
    (tmp_path / SERVICE / f"ciq-single-call-{'a' * 32}-provider" / "cpu.stat").unlink()
    now[0] = 13.0
    watch.sample()

    assert list(watch.lines()) == [
        "Start timing: receipt next role after 2.50s, seen 3.00s, CPU 0.90s, held back 0.25s",
        "Start timing: provider next role after none, seen 0.00s, CPU 0.05s, held back 0.25s",
    ]


def test_cpu_stat_without_throttling_is_not_an_error():
    assert cpu_stat("usage_usec 1500000\n") == (1.5, 0.0)
