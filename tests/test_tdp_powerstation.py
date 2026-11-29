from tdp.powerstation import Detector, probe


def _runner(outputs, calls):
    def run(command):
        calls.append(command)
        return outputs.get(tuple(command), "")

    return run


def test_probe_reports_tdp_interface_from_active_powerstation():
    calls = []
    outputs = {
        ("systemctl", "is-active", "powerstation.service"): "active",
        (
            "busctl",
            "--system",
            "tree",
            "org.shadowblip.PowerStation",
        ): """
        /org/shadowblip/Performance/GPU/Card0
        /org/shadowblip/Performance/GPU/Card0/Connector0
        """,
        (
            "busctl",
            "--system",
            "introspect",
            "org.shadowblip.PowerStation",
            "/org/shadowblip/Performance/GPU/Card0",
            "org.shadowblip.GPU.Card.TDP",
        ): "TDP property readwrite u 15",
    }

    assert probe(_runner(outputs, calls)) is True


def test_probe_rejects_active_service_without_tdp_interface():
    calls = []
    outputs = {
        ("systemctl", "is-active", "powerstation.service"): "active",
        (
            "busctl",
            "--system",
            "tree",
            "org.shadowblip.PowerStation",
        ): "/org/shadowblip/Performance/GPU/Card0",
    }

    assert probe(_runner(outputs, calls)) is False


def test_probe_stops_when_powerstation_is_inactive():
    calls = []

    assert probe(_runner({}, calls)) is False
    assert calls == [["systemctl", "is-active", "powerstation.service"]]


def test_detector_caches_probe_for_bounded_polling_cost():
    calls = []
    now = [100.0]
    outputs = {
        ("systemctl", "is-active", "powerstation.service"): "active",
        (
            "busctl",
            "--system",
            "tree",
            "org.shadowblip.PowerStation",
        ): "/org/shadowblip/Performance/GPU/Card0",
        (
            "busctl",
            "--system",
            "introspect",
            "org.shadowblip.PowerStation",
            "/org/shadowblip/Performance/GPU/Card0",
            "org.shadowblip.GPU.Card.TDP",
        ): "TDP property readwrite u 15",
    }
    detector = Detector(
        run=_runner(outputs, calls),
        clock=lambda: now[0],
        cache_seconds=15,
    )

    assert detector.tdp_active() is True
    first_probe_calls = len(calls)
    now[0] = 110.0
    assert detector.tdp_active() is True
    assert len(calls) == first_probe_calls
    now[0] = 116.0
    assert detector.tdp_active() is True
    assert len(calls) > first_probe_calls


def test_capped_ownership_tracks_service_changes_and_requires_explicit_hhd_state(monkeypatch):
    import subprocess
    from types import SimpleNamespace

    from tdp import powerstation

    units = ""
    hhd = {}
    reads = []

    def list_units(argv, **kwargs):
        assert argv[-4:] == ["powerstation.service", "hhd.service", "hhd@*.service", "hhd_local@*.service"]
        assert kwargs["check"]
        if units is None:
            raise subprocess.CalledProcessError(1, argv)
        return SimpleNamespace(stdout=units)

    def read_hhd():
        reads.append(True)
        return hhd

    monkeypatch.setattr(powerstation.subprocess, "run", list_units)
    tree = ("busctl", "--system", "tree", "org.shadowblip.PowerStation")
    card = "/org/shadowblip/Performance/GPU/Card0"
    interfaces = ("busctl", "--system", "introspect", "org.shadowblip.PowerStation", card)
    answers = {}
    detector = Detector(run=_runner(answers, []))

    assert detector.capped_managers_clear(read_hhd)
    assert not reads
    units = "hhd@deck.service loaded activating start HHD"
    assert not detector.capped_managers_clear(read_hhd)
    units = "hhd@deck.service loaded active running HHD"
    for value in (None, {}, {"hhd": {"settings": {"tdp_enable": 0}}},
                  {"hhd": {"settings": {"tdp_enable": True}}}):
        hhd = value
        assert not detector.capped_managers_clear(read_hhd)
    hhd = {"hhd": {"settings": {"tdp_enable": False}}}
    assert detector.capped_managers_clear(read_hhd)
    units += "\npowerstation.service loaded active running PowerStation"
    assert not detector.capped_managers_clear(read_hhd)
    answers[tree] = card
    assert not detector.capped_managers_clear(read_hhd)
    answers[interfaces] = "org.shadowblip.GPU.Card interface - - -"
    assert detector.capped_managers_clear(read_hhd)
    answers[interfaces] += "\norg.shadowblip.GPU.Card.TDP interface - - -"
    assert not detector.capped_managers_clear(read_hhd)
    units = None
    assert not detector.capped_managers_clear(read_hhd)
