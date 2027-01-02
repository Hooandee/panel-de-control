import os
import signal
import time

import pytest

from cpu import power_regulator
from cpu.frequency import select_cpu_frequency
from cpu.power_regulator import CpuPowerRegulator
from desktop.power import DesktopPowerCoordinator
from gpu.power_cap import AmdGpuPowerCap

TOP = 4_650_000


class Guard:
    def __init__(self, code=None):
        self.stdin, self.code = self, code

    def poll(self):
        return self.code

    def kill(self):
        pass

    wait = close = kill


class Cpu:
    """5600X-like: power grows with the clock to the 2.5th and with the load."""

    def __init__(self, root, policies=6):
        self.root, self.load, self.blind = str(root), 1.0, False
        for index in range(policies):
            base = root / f"sys/devices/system/cpu/cpufreq/policy{index}"
            base.mkdir(parents=True)
            for leaf, value in (("scaling_max_freq", TOP), ("scaling_min_freq", 550_000),
                                ("cpuinfo_max_freq", TOP), ("cpuinfo_min_freq", 550_000),
                                ("scaling_driver", "amd-pstate-epp"),
                                ("related_cpus", index), ("affected_cpus", index)):
                (base / leaf).write_text(f"{value}\n")

    def caps(self):
        base = os.path.join(self.root, "sys/devices/system/cpu/cpufreq")
        return {int(open(os.path.join(base, name, "scaling_max_freq")).read()) for name in os.listdir(base)}

    def read(self):
        return None if self.blind else round(12 + 76 * self.load * (max(self.caps()) / TOP) ** 2.5, 1)


@pytest.fixture
def rig(tmp_path):
    cpu = Cpu(tmp_path)
    return cpu, CpuPowerRegulator(str(tmp_path), meter=cpu, watchdog=lambda _pairs: Guard(), threaded=False)


def _run(regulator, ticks=40):
    for _ in range(ticks):
        regulator.step()


def test_it_settles_on_the_requested_watts_and_stops_writing(rig):
    cpu, regulator = rig
    regulator.set_tdp(45, True)
    _run(regulator)
    assert 45 * 0.9 <= cpu.read() <= 45
    settled = cpu.caps()
    _run(regulator)
    assert cpu.caps() == settled


def test_a_light_load_gets_the_whole_clock_back_and_a_heavy_one_is_held_again(rig):
    cpu, regulator = rig
    regulator.set_tdp(45, True)
    _run(regulator)
    cpu.load = 0.2
    _run(regulator)
    assert cpu.caps() == {TOP}
    cpu.load = 1.0
    _run(regulator, 6)
    assert cpu.read() <= 47


def test_a_target_below_what_the_cpu_can_do_stops_at_the_floor_and_says_so(rig):
    cpu, regulator = rig
    cpu.load = 6
    regulator.set_tdp(15, True)
    _run(regulator)
    assert regulator.status == "floor"
    assert min(cpu.caps()) >= TOP * 0.24


def test_losing_the_measurement_gives_the_clocks_back(rig):
    cpu, regulator = rig
    regulator.set_tdp(45, True)
    _run(regulator)
    cpu.blind = True
    _run(regulator, 5)
    assert cpu.caps() == {TOP}
    assert (regulator.active, regulator.status) == (False, "measurement_lost")


def test_the_users_own_clock_range_survives_the_regulator(rig):
    cpu, regulator = rig
    frequency = select_cpu_frequency(cpu.root)
    frequency.regulator = regulator
    regulator.set_tdp(45, True)
    _run(regulator)

    assert frequency.set_window(550_000, 4_000_000).ok is True
    assert frequency.get_window() == (550_000, 4_000_000)
    _run(regulator)
    assert cpu.read() <= 45
    assert frequency.set_auto().ok is True
    captured = regulator.capture_limit_uw()
    assert regulator.restore_limit_uw(captured) is True
    assert cpu.caps() == {TOP}


def test_the_watchdog_restores_the_clock_when_panel_is_killed(tmp_path):
    node = tmp_path / "scaling_max_freq"
    node.write_text("2000000\n")
    guard = power_regulator._spawn_watchdog([(str(node), TOP)])
    time.sleep(0.2)
    os.kill(guard.pid, signal.SIGTERM)
    guard.stdin.close()
    assert guard.wait(timeout=5) == 0
    assert node.read_text() == f"{TOP}\n"

    node.write_text("2000000\n")
    guard = power_regulator._spawn_watchdog([(str(node), TOP)])
    guard.kill()
    guard.wait()
    guard.stdin.close()
    time.sleep(0.05)
    assert node.read_text() == "2000000\n"


def test_through_panel_it_starts_free_holds_and_gives_the_clocks_back(rig):
    cpu, regulator = rig
    coordinator = DesktopPowerCoordinator(regulator, AmdGpuPowerCap(root=cpu.root))
    assert coordinator.state()["cpu_w"] is None

    assert coordinator.apply_custom(45, None)["targets"] == {"cpu": 45, "gpu": None}
    _run(regulator)
    assert coordinator.state()["cpu_w"] == 45
    assert cpu.read() <= 45
    assert coordinator.restore()["ok"] is True
    assert cpu.caps() == {TOP}
    assert coordinator.state()["cpu_w"] is None


def test_a_kernel_that_applies_the_clock_late_is_waited_for(rig, monkeypatch):
    cpu, regulator = rig
    regulator.set_tdp(45, True)
    _run(regulator)
    queued = []
    monkeypatch.setattr(power_regulator, "write_str", lambda *write: queued.append(write))

    def land(_seconds):
        for path, value in queued:
            with open(path, "w") as node:
                node.write(value)

    regulator._sleep = land
    assert regulator.restore_limit_uw(regulator.capture_limit_uw()) is True
    assert (cpu.caps(), regulator.active) == ({TOP}, False)


def test_a_killed_panel_does_not_take_its_own_cap_for_the_machines_clock(rig):
    cpu, regulator = rig
    saved = []

    def panel(backend, state=None):
        return DesktopPowerCoordinator(backend, AmdGpuPowerCap(root=cpu.root), persisted_state=state,
                                       persist_state=saved.append, boot_id="b", device_key="steam_machine")

    panel(regulator).apply_custom(25, None)
    _run(regulator)
    assert max(cpu.caps()) < TOP * 0.8

    again = CpuPowerRegulator(cpu.root, meter=cpu, watchdog=lambda _pairs: Guard(), threaded=False)
    coordinator = panel(again, saved[-1])
    coordinator.apply_custom(80, None)
    _run(again)
    assert cpu.read() > 70
    assert coordinator.restore()["ok"] is True
    assert cpu.caps() == {TOP}


def test_without_its_watchdog_it_never_lowers_the_clock(rig):
    cpu, _regulator = rig
    regulator = CpuPowerRegulator(cpu.root, meter=cpu, watchdog=lambda _pairs: Guard(127),
                                  threaded=False, sleep=lambda _s: None)
    assert regulator.set_tdp(25, True).ok is False
    _run(regulator)
    assert cpu.caps() == {TOP}


def test_undoing_a_clock_change_does_not_take_the_cap_for_the_machines_clock(rig):
    cpu, regulator = rig
    frequency = select_cpu_frequency(cpu.root)
    frequency.regulator = regulator
    checkpoint = frequency.checkpoint()
    regulator.set_tdp(45, True)
    _run(regulator)
    frequency.set_window(550_000, 4_000_000)

    frequency.restore_checkpoint(checkpoint)

    _run(regulator, 3)
    assert {row["applied_max_khz"] for row in frequency.diagnostics()["policy_state"]} == {TOP}
    assert regulator.restore_limit_uw({}) is True
    assert cpu.caps() == {TOP}


def test_threads_switched_off_get_their_clock_back_when_they_return(rig, monkeypatch):
    """A policy whose threads are off can be opened, but every read says busy."""
    cpu, regulator = rig
    off = set()
    real = power_regulator.read_int
    monkeypatch.setattr(power_regulator, "read_int", lambda path: (
        None if any(f"/{name}/" in path for name in off) else real(path)))
    off.add("policy5")
    assert regulator.set_tdp(45, True).ok is True
    off.clear()
    _run(regulator)
    assert max(cpu.caps()) < TOP
    off.add("policy5")

    assert regulator.restore_limit_uw(regulator.capture_limit_uw()) is True
    assert regulator.settle() is False
    off.clear()
    assert regulator.settle() is True
    assert cpu.caps() == {TOP}


def test_a_clock_chosen_while_holding_is_the_one_given_back_after_a_crash(rig):
    cpu, regulator = rig
    saved = []

    def panel(backend, state=None):
        return DesktopPowerCoordinator(backend, AmdGpuPowerCap(root=cpu.root), persisted_state=state,
                                       persist_state=saved.append, boot_id="b", device_key="steam_machine")

    frequency = select_cpu_frequency(cpu.root)
    frequency.regulator = regulator
    panel(regulator).apply_custom(45, None)
    _run(regulator)
    frequency.set_window(550_000, 3_000_000)

    again = CpuPowerRegulator(cpu.root, meter=cpu, watchdog=lambda _pairs: Guard(), threaded=False)
    coordinator = panel(again, saved[-1])
    coordinator.apply_custom(80, None)
    _run(again)
    assert cpu.caps() == {3_000_000}
    cpu.blind = True
    _run(again, 5)
    assert again.status == "measurement_lost"
    assert coordinator.restore()["ok"] is True
    assert cpu.caps() == {3_000_000}


def test_it_can_be_held_again_right_after_letting_go(tmp_path):
    cpu = Cpu(tmp_path)
    regulator = CpuPowerRegulator(str(tmp_path), meter=cpu, watchdog=lambda _pairs: Guard())
    for _ in range(20):
        regulator.set_tdp(45, True)
        assert regulator._thread is not None
        regulator.restore_limit_uw({})
    regulator._thread and regulator._thread.join(timeout=3)
    assert regulator._thread is None
