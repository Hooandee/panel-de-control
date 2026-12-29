from display.hdr import HdrBackend


def test_feedback_finds_gamescope_beyond_the_desktop_display(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr("os.listdir", lambda _: ["X2", "X0", "X1.lock"])
    monkeypatch.setattr("display.hdr.find_session", lambda: (1000, "/run/user/1000", "deck"))
    monkeypatch.setattr("display.hdr.session_command", lambda session, args: (args, {}, {}))

    def xprop(args, **kwargs):
        output = "GAMESCOPE_PID(CARDINAL) = 192615\nGAMESCOPE_HDR_OUTPUT_FEEDBACK(CARDINAL) = 1\n"
        return SimpleNamespace(returncode=0, stdout=output if args[2] == ":2" else "")

    monkeypatch.setattr("display.hdr.subprocess.run", xprop)
    assert HdrBackend.feedback() == (192615, True)


class _Runner:
    def __init__(self, ok=True):
        self.ok = ok
        self.calls = []

    def __call__(self, args):
        self.calls.append(args)
        return (0 if self.ok else 1, "")


def test_backend_toggles_hdr():
    r = _Runner()
    b = HdrBackend(r)
    assert b.set_enabled(True) is True
    assert r.calls[-1] == ["hdr_enabled", "1"]
    b.set_enabled(False)
    assert r.calls[-1] == ["hdr_enabled", "0"]


def test_backend_reports_failure():
    assert HdrBackend(_Runner(ok=False)).set_enabled(True) is False


def test_missing_feedback_after_write_rechecked_on_exit(monkeypatch):
    monkeypatch.setattr("display.hdr.time.sleep", lambda _: None)
    for pid, observed in ((123, True), (123, False), (456, True)):
        runner = _Runner()
        backend = HdrBackend(runner)
        samples = iter([(123, False), *([None] * 5), (pid, observed), (pid, False)])
        monkeypatch.setattr(backend, "feedback", lambda: next(samples))
        assert backend.reconcile(True, temporary=True) is False
        backend.reconcile(False)
        assert (["hdr_enabled", "0"] in runner.calls) == (pid == 123)


def test_temporary_hdr_requires_baseline_and_same_session(monkeypatch):
    runner = _Runner()
    backend = HdrBackend(runner)
    samples = iter([None, (123, False), (123, True), (456, True)])
    monkeypatch.setattr(backend, "feedback", lambda: next(samples))
    assert backend.reconcile(True, temporary=True) is False
    assert not runner.calls
    assert backend.reconcile(True, temporary=True)
    backend.reconcile(False)
    assert ["hdr_enabled", "0"] not in runner.calls


def test_transient_feedback_loss_during_activation_still_restores_sdr(monkeypatch):
    runner = _Runner()
    backend = HdrBackend(runner)
    samples = iter([(123, False), None, (123, True), (123, True), (123, False)])
    monkeypatch.setattr("display.hdr.time.sleep", lambda _: None)
    monkeypatch.setattr(backend, "feedback", lambda: next(samples))
    assert backend.reconcile(True, temporary=True)
    assert backend.reconcile(False)
    assert ["hdr_enabled", "0"] in runner.calls


def test_failed_rollback_retains_the_pending_session(monkeypatch):
    runner = _Runner()
    backend = HdrBackend(runner)
    monkeypatch.setattr("display.hdr.time.sleep", lambda _: None)

    def delayed():
        runner.ok = not runner.calls
        return 123, False

    monkeypatch.setattr(backend, "feedback", delayed)
    assert backend.reconcile(True, temporary=True) is False
    assert runner.calls[-1] == ["hdr_enabled", "0"]
    runner.ok = True
    samples = iter([(123, True), (123, False)])
    monkeypatch.setattr(backend, "feedback", lambda: next(samples))
    assert backend.reconcile(False)
    assert not backend.restore_pending


def test_unconfirmed_enable_does_not_claim_steam_hdr(monkeypatch):
    runner = _Runner()
    backend = HdrBackend(runner)
    monkeypatch.setattr("display.hdr.time.sleep", lambda _: None)
    monkeypatch.setattr(backend, "feedback", lambda: (123, False))
    assert backend.reconcile(True, temporary=True) is False
    assert runner.calls[-1] == ["hdr_enabled", "0"]
    runner.calls.clear()
    monkeypatch.setattr(backend, "feedback", lambda: (123, True))
    backend.reconcile(False)
    assert not runner.calls
