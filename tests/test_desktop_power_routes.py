"""Desktops as users reported them: which route drives the CPU and the graphics card."""

import dataclasses
import os
import struct
import types

import pytest

from desktop.power import DesktopPowerCoordinator, handoff_cpu_ceiling_w
from device_profiles import DESKTOP_PC, GENERIC
from gpu.nvidia_power import NvidiaPowerCap
from gpu.power_cap import AmdGpuPowerCap
from tdp.backend import NullBackend
from tdp.desktop_ryzenadj import DesktopRyzenadjBackend
from tdp.factory import select_backend, select_desktop_cpu_backend
from tdp.laptop_firmware import LaptopFirmwareBackend
from tdp.ryzen_smu import RyzenSmuBackend

AMD_DESKTOP = dataclasses.replace(DESKTOP_PC, vendor="amd")
_LIMITS = """|        STAPM LIMIT        | {0:9.3f} | stapm-limit |
|      PPT LIMIT FAST       | {1:9.3f} | fast-limit  |
|      PPT LIMIT SLOW       | {2:9.3f} | slow-limit  |"""


def _w(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(value if isinstance(value, bytes) else str(value).encode())


def _ryzen(root, family, model, codename, version, watts, offset):
    _w(os.path.join(root, "proc/cpuinfo"), f"cpu family\t: {family}\nmodel\t\t: {model}\n")
    driver = os.path.join(root, "sys/kernel/ryzen_smu_drv")
    table = bytearray(64)
    struct.pack_into("<f", table, offset, watts)
    for leaf, value in (("codename", f"{codename:02d}\n"), ("pm_table_version", struct.pack("<I", version)),
                        ("pm_table", bytes(table)), ("smu_args", bytes(24)), ("rsmu_cmd", struct.pack("<I", 1))):
        _w(os.path.join(driver, leaf), value)
    return driver


class Chip:
    """The mailbox behind the driver files: obeys the one command this generation knows."""

    def __init__(self, backend, driver, command, offset, obeys=True):
        self.sent, self._driver, self._write = [], driver, backend._write
        self._command, self._offset, self._obeys = command, offset, obeys
        backend._write = self.write

    def write(self, leaf, data):
        if leaf != "rsmu_cmd":
            return self._write(leaf, data)
        with open(os.path.join(self._driver, "smu_args"), "rb") as handle:
            value = struct.unpack("<6I", handle.read())[0]
        self.sent.append((struct.unpack("<I", data)[0], value))
        if self._obeys and self.sent[-1][0] == self._command:
            with open(os.path.join(self._driver, "pm_table"), "r+b") as handle:
                handle.seek(self._offset)
                handle.write(struct.pack("<f", value / 1000))
        return self._write(leaf, struct.pack("<I", 1))


@pytest.mark.parametrize("family,model,codename,version,offset,command", [
    (0x17, 0x71, 4, 0x240903, 0x0, 0x53),    # 3700X
    (0x19, 0x21, 12, 0x380805, 0x0, 0x53),   # 5600X
    (0x19, 0x61, 20, 0x540104, 0x8, 0x56),   # 7800X3D
    (0x1A, 0x44, 23, 0x620105, 0x8, 0x56),   # 9700X
])
def test_each_desktop_ryzen_uses_its_own_command_and_is_given_back(
        tmp_path, family, model, codename, version, offset, command):
    driver = _ryzen(str(tmp_path), family, model, codename, version, 88.0, offset)
    backend = select_backend(AMD_DESKTOP, root=str(tmp_path), ryzenadj_resolve=lambda: None)
    chip = Chip(backend, driver, command, offset)
    assert backend.name == "ryzen-smu"
    assert (backend.get_limits().min_w, backend.get_limits().max_ac_w) == (30, 88)
    coordinator = DesktopPowerCoordinator(backend, AmdGpuPowerCap(root=str(tmp_path)), firmware_relative=True)

    assert coordinator.apply_custom(65, None)["cpu_w"] == 65
    assert coordinator.apply_custom(500, None)["cpu_w"] == 88
    coordinator.apply_custom(45, None)
    assert coordinator.restore()["ok"] is True

    assert chip.sent == [(command, watts) for watts in (65000, 88000, 45000, 88000)]


@pytest.mark.parametrize("change", [
    {"codename": 20},          # driver and CPU disagree
    {"version": 0x540208},     # Dragon Range laptop
    {"version": 0x999999},
    {"model": 0x50},           # 5600G
])
def test_nothing_is_written_to_a_chip_that_is_not_positively_identified(tmp_path, change):
    chip = {"family": 0x19, "model": 0x21, "codename": 12, "version": 0x380805, **change}
    _ryzen(str(tmp_path), watts=88.0, offset=0, **chip)

    assert RyzenSmuBackend(root=str(tmp_path)).supported is False


def test_a_command_the_chip_ignores_is_a_failure_even_when_the_driver_says_ok(tmp_path):
    driver = _ryzen(str(tmp_path), 0x19, 0x21, 12, 0x380805, 76.0, 0)
    backend = RyzenSmuBackend(root=str(tmp_path))
    Chip(backend, driver, 0x53, 0, obeys=False)
    backend._sleep = lambda _s: None

    result = backend.set_tdp(45, True)

    assert (result.ok, result.applied_w) == (False, 76)


def _ryzenadj(state):
    def run(argv, **_kwargs):
        for flag, rail in (("--stapm-limit", 0), ("--fast-limit", 1), ("--slow-limit", 2)):
            if flag in argv:
                state[rail] = int(argv[argv.index(flag) + 1]) / 1000
        return types.SimpleNamespace(returncode=0, stdout=_LIMITS.format(*state), stderr="")
    return run


def test_mini_pc_with_a_mobile_ryzen_is_controlled_and_gets_its_three_limits_back(tmp_path, monkeypatch):
    """Bosgame BeyondMax, Ryzen 7 8745HS: a desktop chassis around a laptop chip."""
    import tdp.desktop_ryzenadj as module
    _w(str(tmp_path / "proc/cpuinfo"), "cpu family\t: 25\nmodel\t\t: 117\n")
    live = [45.0, 65.0, 54.0]
    monkeypatch.setattr(module.subprocess, "run", _ryzenadj(live))
    backend = select_backend(AMD_DESKTOP, root=str(tmp_path), ryzenadj_resolve=lambda: "/bin/ryzenadj")
    assert backend.name == "ryzenadj-desktop" and backend.get_limits().max_ac_w == 54
    saved = []
    coordinator = DesktopPowerCoordinator(
        backend, AmdGpuPowerCap(root=str(tmp_path)), persist_state=saved.append,
        boot_id="b", device_key="desktop_pc", firmware_relative=True)

    assert coordinator.apply_custom(25, None)["ok"] is True
    assert live == [25.0, 25.0, 25.0]
    assert handoff_cpu_ceiling_w(saved[-1], boot_id="b") == 54
    assert coordinator.restore()["ok"] is True
    assert live == [45.0, 65.0, 54.0]


def _nvidia(root, status="active"):
    device = os.path.join(root, "sys/devices/pci0/0000:01:00.0")
    _w(os.path.join(device, "vendor"), "0x10de\n")
    _w(os.path.join(device, "power/runtime_status"), status)
    for link in ("sys/class/drm/card1/device", "sys/bus/pci/devices/0000:01:00.0"):
        os.makedirs(os.path.dirname(os.path.join(root, link)), exist_ok=True)
        os.symlink(device, os.path.join(root, link))
    return os.path.join(device, "power/runtime_status")


class Smi:
    def __init__(self, refuses=False):
        self.limit, self.refuses, self.calls = 170.0, refuses, []

    def __call__(self, args):
        self.calls.append(args)
        if "-pl" not in args:
            return 0, f"GPU-1, {self.limit:.2f}, 100.00, 212.50, 170.00"
        if self.refuses:
            return 0, "Changing power management limit is not supported for GPU: 00000000:01:00.0.\nAll done."
        self.limit = float(args[args.index("-pl") + 1])
        return 0, "Power limit for GPU was set"


def test_nvidia_desktop_card_uses_its_own_range_and_is_given_back(tmp_path):
    _nvidia(str(tmp_path))
    smi = Smi()
    card = NvidiaPowerCap(root=str(tmp_path), run=smi, resolve=lambda _name: "/bin/nvidia-smi")
    assert card.state() == {"supported": True, "current_w": 170, "min_w": 100, "max_w": 212, "default_w": 170}

    assert card.set_watts(999)["applied_w"] == 212
    assert card.set_watts(120)["applied_w"] == 120
    assert card.restore()["ok"] is True and smi.limit == 170


def test_nvidia_driver_that_refuses_with_exit_zero_is_not_reported_as_applied(tmp_path):
    _nvidia(str(tmp_path))
    card = NvidiaPowerCap(root=str(tmp_path), run=Smi(refuses=True), resolve=lambda _name: "/bin/nvidia-smi")

    assert card.set_watts(120)["ok"] is False
    assert card.state()["supported"] is False
    assert card.reason == "driver_refuses"


def test_nvidia_laptop_card_that_publishes_no_limit_says_why(tmp_path):
    _nvidia(str(tmp_path))
    card = NvidiaPowerCap(root=str(tmp_path), run=lambda _args: (0, "GPU-1, [N/A], 5.00, 175.00, 95.00"),
                          resolve=lambda _name: "/bin/nvidia-smi")

    assert card.state()["supported"] is False
    assert card.reason == "driver_refuses"


def test_reading_nvidia_neither_wakes_the_card_nor_asks_on_every_refresh(tmp_path):
    status, now, smi = _nvidia(str(tmp_path), status="suspended"), [0.0], Smi()
    card = NvidiaPowerCap(root=str(tmp_path), run=smi, resolve=lambda _name: "/bin/nvidia-smi", clock=lambda: now[0])
    assert card.state()["supported"] is False and smi.calls == []

    _w(status, "active")
    for _ in range(5):
        assert card.state()["supported"] is True
        now[0] += 1.5
    assert len(smi.calls) == 1


def _amd_card(root, index, cap_max, boot_vga, integrated=False):
    device = os.path.join(root, f"sys/devices/pci0/0000:0{index}:00.0")
    _w(os.path.join(device, "boot_vga"), boot_vga)
    hwmon = os.path.join(root, f"sys/class/hwmon/hwmon{index}")
    for leaf, value in (("name", "amdgpu"), ("power1_cap", cap_max), ("power1_cap_min", 20_000_000),
                        ("power1_cap_max", cap_max), ("power1_cap_default", cap_max)):
        _w(os.path.join(hwmon, leaf), value)
    if integrated:
        _w(os.path.join(hwmon, "in1_label"), "vddnb\n")
    os.symlink(device, os.path.join(hwmon, "device"))
    os.makedirs(os.path.join(root, f"sys/class/drm/card{index}"))
    os.symlink(device, os.path.join(root, f"sys/class/drm/card{index}/device"))


def test_the_graphics_card_is_chosen_over_the_integrated_one(tmp_path):
    _amd_card(str(tmp_path), 1, 65_000_000, 1, integrated=True)
    _amd_card(str(tmp_path), 2, 212_000_000, 0)

    assert AmdGpuPowerCap(root=str(tmp_path), device_key="desktop_pc").state()["max_w"] == 212


def test_an_integrated_gpu_alone_is_not_offered_as_a_separate_limit(tmp_path):
    _amd_card(str(tmp_path), 1, 65_000_000, 1, integrated=True)

    assert AmdGpuPowerCap(root=str(tmp_path), device_key="desktop_pc").supported is False


def _laptop_attrs(root, driver, rails, profile=None):
    for rail, (current, low, high) in rails.items():
        base = os.path.join(root, f"sys/class/firmware-attributes/{driver}/attributes", rail)
        for leaf, value in (("current_value", current), ("min_value", low), ("max_value", high)):
            _w(os.path.join(base, leaf), value)
    if profile:
        base = os.path.join(root, "sys/class/platform-profile/platform-profile-0")
        for leaf, value in (("name", profile[0]), ("choices", profile[1]), ("profile", profile[2])):
            _w(os.path.join(base, leaf), value)

    def read(path):
        with open(os.path.join(root, "sys/class", path)) as handle:
            return handle.read().strip()
    return read


def test_unrecognised_lenovo_laptop_uses_its_own_range_and_gets_its_profile_back(tmp_path):
    read = _laptop_attrs(
        str(tmp_path), "lenovo-wmi-other-0",
        {"ppt_pl1_spl": (54, 15, 80), "ppt_pl2_sppt": (65, 15, 100), "ppt_pl3_fppt": (80, 30, 120)},
        ("lenovo-wmi-gamezone", "low-power balanced performance custom", "balanced"))
    laptop = dataclasses.replace(GENERIC, vendor="amd")
    backend = select_desktop_cpu_backend(laptop, root=str(tmp_path), ryzenadj_resolve=lambda: None)
    assert (backend.name, backend.get_limits().max_ac_w) == ("laptop-firmware", 80)
    coordinator = DesktopPowerCoordinator(backend, AmdGpuPowerCap(root=str(tmp_path)), firmware_relative=True)
    rails = "firmware-attributes/lenovo-wmi-other-0/attributes/{}/current_value"
    profile = "platform-profile/platform-profile-0/profile"

    assert coordinator.apply_custom(20, None)["cpu_w"] == 20
    assert [read(rails.format(rail)) for rail in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt")] == ["20", "20", "30"]
    assert read(profile) == "custom"
    assert coordinator.restore()["ok"] is True
    assert [read(rails.format(rail)) for rail in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt")] == ["54", "65", "80"]
    assert read(profile) == "balanced"


def test_a_recognised_handheld_keeps_its_own_route():
    from device_profiles import DEVICE_TABLE
    for profile in DEVICE_TABLE:
        if profile.key != "steam_machine":
            assert select_desktop_cpu_backend(profile) is None, profile.key


def test_a_laptop_moved_between_charger_and_battery_keeps_the_limits_of_each(tmp_path):
    source = [True]
    read = _laptop_attrs(str(tmp_path), "asus-armoury",
                         {"ppt_pl1_spl": (65, 15, 80), "ppt_pl2_sppt": (65, 15, 80)})
    backend = LaptopFirmwareBackend(str(tmp_path), source=lambda: source[0])
    coordinator = DesktopPowerCoordinator(backend, AmdGpuPowerCap(root=str(tmp_path)), firmware_relative=True)
    rail = "firmware-attributes/asus-armoury/attributes/{}/current_value"
    coordinator.apply_custom(40, None)

    def firmware_writes(on_ac, watts, high):
        source[0] = on_ac
        _laptop_attrs(str(tmp_path), "asus-armoury",
                      {"ppt_pl1_spl": (watts, 15, high), "ppt_pl2_sppt": (watts, 15, high)})

    firmware_writes(False, 25, 35)
    assert coordinator.apply_custom(40, None)["cpu_w"] == 35
    assert coordinator.restore()["ok"] is True
    assert read(rail.format("ppt_pl1_spl")) == "25"

    coordinator.apply_custom(20, None)
    firmware_writes(True, 65, 80)
    assert coordinator.restore()["ok"] is True
    assert read(rail.format("ppt_pl1_spl")) == "65"


def test_an_amd_laptop_started_on_battery_is_not_stuck_with_the_battery_ceiling():
    live, source = [25.0, 30.0, 25.0], [False]
    backend = DesktopRyzenadjBackend(resolve=lambda: "/bin/ryzenadj", runner=_ryzenadj(live), source=lambda: source[0])
    assert backend.get_limits().max_ac_w == 25
    backend.set_tdp(20, True)
    source[0], live[:] = True, [54.0, 65.0, 54.0]

    assert backend.set_tdp(45, True).applied_w == 45
    assert backend.get_limits().max_ac_w == 54


def test_ryzenadj_does_not_call_a_near_miss_restored():
    live = [44.0, 64.0, 53.0]
    backend = DesktopRyzenadjBackend(
        resolve=lambda: "/bin/ryzenadj", source=lambda: True,
        runner=lambda *_a, **_k: types.SimpleNamespace(returncode=0, stdout=_LIMITS.format(*live)))

    assert backend.restore_limit_uw({"stapm": 45_000_000, "fast": 65_000_000, "slow": 54_000_000}) is False


def test_the_smu_table_is_given_time_to_catch_up(tmp_path):
    driver = _ryzen(str(tmp_path), 0x19, 0x21, 12, 0x380805, 88.0, 0)
    backend = RyzenSmuBackend(root=str(tmp_path))
    chip = Chip(backend, driver, 0x53, 0, obeys=False)

    def later(_seconds):
        with open(os.path.join(driver, "pm_table"), "r+b") as handle:
            handle.write(struct.pack("<f", chip.sent[-1][1] / 1000))

    backend._sleep = later
    assert backend.set_tdp(65, True).applied_w == 65
    assert backend.restore_limit_uw({"ppt": 88_000_000}) is True


def test_nvidia_that_stops_obeying_is_not_reported_as_given_back(tmp_path):
    _nvidia(str(tmp_path))
    smi = Smi()
    card = NvidiaPowerCap(root=str(tmp_path), run=smi, resolve=lambda _name: "/bin/nvidia-smi")
    card.set_watts(120)
    smi.refuses = True
    card.set_watts(150)

    assert card.restore()["ok"] is False
    smi.refuses = False
    assert card.restore()["ok"] is True and smi.limit == 170


def test_a_limit_left_on_a_card_that_is_gone_is_not_written_to_the_new_one(tmp_path):
    _amd_card(str(tmp_path), 1, 212_000_000, 1)
    saved = []

    def panel(state=None):
        return DesktopPowerCoordinator(NullBackend(""), AmdGpuPowerCap(root=str(tmp_path), device_key="desktop_pc"),
                                       persisted_state=state, persist_state=saved.append, boot_id="b", device_key="desktop_pc")

    panel().apply_custom(None, 100)
    state = saved[-1]
    state["baseline"]["gpu_id"] = "amdgpu:0000:09:00.0"

    assert panel(state).diagnostics()["owned"] == []
