import os
import time

import pytest

from cpu import power_regulator
from cpu.frequency import select_cpu_frequency
from cpu.power_regulator import CpuPowerRegulator

TOP = 4_650_000


class Guard:
    def __init__(self):
        self.stdin = self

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
