import dataclasses
import os

import armada_os

from device_quirks import (
    asus_tdp_authoritative_reassert_s,
    is_gpd_win_mini_2025_tdp_recovery,
    is_legion_go_s_83n6,
    is_msi_claw_8_ai_plus_a2vm,
    legion_go_2_83n0_firmware_attr_quirks,
    legion_go_s_83l3_firmware_attr_quirks,
    legion_go_s_83n6_firmware_attr_quirks,
    legion_go_s_83n6_boost_floors_menu_only,
    legion_go_s_83n6_low_boost_unproven,
    legion_go_s_83n6_rail_floors,
    lenovo_legion_firmware_attr_quirks,
    xbox_ally_x_20_legacy_rail_floors,
    asus_legacy_overshoot_guard,
)
from device_profiles import DESKTOP_PC
from lifecycle import read_mains_state
from cpu.power_regulator import CpuPowerRegulator
from tdp.amdgpu_ppt import AmdgpuPptBackend
from tdp.desktop_ryzenadj import DesktopRyzenadjBackend
from tdp.laptop_firmware import LaptopFirmwareBackend
from tdp.ryzen_smu import RyzenSmuBackend
from tdp.alib import AlibBackend
from tdp.amd_dptc import AmdDptcBackend
from tdp.arm_levels import ArmPerformanceLevels
from tdp.asus_nb_wmi import AsusNbWmiBackend
from tdp.backend import NullBackend, TDPBackend
from tdp.firmware_attr import FirmwareAttrBackend
from tdp.intel_rapl import IntelRaplBackend, firmware_pl1_ceiling_w
from tdp.msi_claw_intel import MsiClawIntelBackend
from tdp.msi_claw_a8 import MsiClawA8FirmwareBackend
from tdp.ryzenadj import RyzenadjBackend
from tdp.steamdeck_hwmon import SteamDeckHwmonBackend
from tdp.types import TdpLimits
from tdp.write_ceilings import charger_cooler_max, charger_write_max, cooler_write_max


_RYZENADJ_ONLY_KEYS = frozenset({
    "onexplayer_superx",
    "zotac_gaming_zone",
    "rog_flow_z13",
    "onexplayer_f1",
    "gpd_win_mini_2025",
    "ayaneo_3",
})

_STRICT_RYZENADJ_KEYS = _RYZENADJ_ONLY_KEYS - {"gpd_win_mini_2025"}

# Newer kernels block the /dev/mem PM-table read of `ryzenadj -i` (no ryzen_smu).
# Zotac keeps its own unconfirmed-write fallback.
_UNREADABLE_RYZENADJ_YIELDS = (
    _STRICT_RYZENADJ_KEYS - {"zotac_gaming_zone"}
) | {"onexplayer_apex", "onexplayer_f1pro"}


def _runtime_lock_path(root, name):
    return os.path.join(root, "run/panel-de-control", name)


def _not_honored_path(root, device_key, backend_name):
    safe = backend_name.replace(":", "-").replace("/", "-")
    return _runtime_lock_path(root, f"route-{safe}-{device_key}.not-honored")


def mark_route_not_honored(device, backend_name, detail, root="/") -> bool:
    path = _not_honored_path(root, device.key, backend_name)
    try:
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(str(detail)[:512])
        return True
    except OSError:
        return False


def _candidates(device, fallback, root, ryzenadj, os_id=None, desktop_cpu=False,
                desktop_hint_w=None, ryzenadj_resolve=None,
                ryzenadj_unverified=None):
    """Ordered probe chain of backend factories (constructed lazily by the caller,
    so an early match costs no extra sysfs work). The detected family puts its
    known-good backend first, then falls through to every other known path by
    capability — so a known device stays robust if a kernel update moves its
    interface, and an unrecognised handheld still lands on whatever it actually
    exposes. The generic AMD write paths (ryzenadj, then ALIB via acpi_call) sit
    strictly last, after every device-specific interface, so a recognised device
    never changes selection. Both are AMD-only and excluded on Intel."""
    generic = device.is_generic

    def asus():
        return FirmwareAttrBackend(
            "asus-armoury",
            fallback,
            root=root,
            is_generic=generic,
            authoritative_reassert_s=asus_tdp_authoritative_reassert_s(
                device,
                root,
            ),
            trust_live_bounds=device.key == "rog_flow_z13",
            low_rails_via_legacy=device.key == "rog_flow_z13",
            safety_lock_path=_runtime_lock_path(
                root,
                "firmware-asus-armoury.lock",
            ),
            reselection_safe_after_use=os_id == "anatase",
            write_max_ac=charger_write_max(device),
        )

    def lenovo():
        go_s_83l3 = legion_go_s_83l3_firmware_attr_quirks(device, root)
        boost_floors = legion_go_s_83n6_rail_floors(device, root)
        floors_menu_only = legion_go_s_83n6_boost_floors_menu_only(device, root)
        go_2_83n0 = legion_go_2_83n0_firmware_attr_quirks(device, root)
        backend = FirmwareAttrBackend(
            "lenovo-wmi-other",
            fallback,
            root=root,
            profile_name="lenovo-wmi-gamezone",
            is_generic=generic,
            rail_floors=None if floors_menu_only else boost_floors,
            menu_rail_floors=boost_floors if floors_menu_only else None,
            restore_floors_on_refusal=legion_go_s_83n6_low_boost_unproven(device, root),
            safety_lock_path=_runtime_lock_path(
                root,
                "firmware-lenovo-wmi-other.lock",
            ),
            reselection_safe_after_use="firmware_handoff_profile" not in go_2_83n0,
            write_max_ac=charger_write_max(device),
            **lenovo_legion_firmware_attr_quirks(device, root),
            **go_2_83n0,
            **go_s_83l3,
            **legion_go_s_83n6_firmware_attr_quirks(device, root),
        )
        if go_s_83l3:
            backend.low_battery_hold_strategy = None
        return backend

    def msi():
        manual = FirmwareAttrBackend(
            "msi-wmi-platform",
            fallback,
            root=root,
            is_generic=generic,
            safety_lock_path=_runtime_lock_path(
                root,
                "firmware-msi-wmi-platform.lock",
            ),
            write_max_ac=charger_write_max(device),
            keeps_watts_across_boots=is_msi_claw_8_ai_plus_a2vm(device, root),
        )
        if not is_msi_claw_8_ai_plus_a2vm(device, root) or not manual.supported:
            return manual
        auto_firmware = FirmwareAttrBackend(
            "msi-wmi-platform",
            fallback,
            root=root,
            is_generic=generic,
            optional_rails=("pl3",),
            safety_lock_path=_runtime_lock_path(
                root,
                "firmware-msi-wmi-platform-auto.lock",
            ),
        )
        return MsiClawIntelBackend(manual, auto_firmware, intel())

    def amdgpu_ppt():
        return AmdgpuPptBackend(
            fallback,
            root=root,
            write_max_ac=charger_write_max(device),
            overshoot_guard=True,
        )

    def intel():
        return IntelRaplBackend(
            fallback,
            root=root,
            safety_lock_path=_runtime_lock_path(
                root,
                "intel-rapl-transaction.lock",
            ),
            ownership_lock_path=_runtime_lock_path(
                root,
                "ownership-intel-rapl.lock",
            ),
            auto_tdp_allowed=is_msi_claw_8_ai_plus_a2vm(device, root),
            write_max_ac=device.experimental_tdp_max_ac,
            sync_surfaces=True,
            battery_ceiling=device.key.startswith("msi_claw"),
            # The desktop power coordinator captures and restores its own baseline.
            baseline_path=(
                None
                if device.key == "desktop_pc"
                else _runtime_lock_path(root, "intel-rapl-baseline.lock")
            ),
        )

    def deck():
        return SteamDeckHwmonBackend(fallback, device.key, root=root)

    def asus_nb_wmi():
        return AsusNbWmiBackend(
            fallback,
            root=root,
            write_max_ac=charger_write_max(device),
            rail_floors=xbox_ally_x_20_legacy_rail_floors(device, root),
            overshoot_guard=asus_legacy_overshoot_guard(device, root),
        )

    def dptc():
        return AmdDptcBackend(
            fallback,
            root=root,
            write_max=cooler_write_max(device),
            write_max_ac=charger_write_max(device),
            rail_max_ac=charger_cooler_max(device),
            safety_lock_path=_runtime_lock_path(root, "firmware-amd-dptc.lock"),
        )

    def msi_a8():
        return MsiClawA8FirmwareBackend(
            fallback,
            root=root,
            safety_lock_path=_runtime_lock_path(root, "firmware-msi-claw-a8.lock"),
            write_max_ac=charger_write_max(device),
        )

    def ryzen_smu():
        return RyzenSmuBackend(root=root, ceiling_hint_w=desktop_hint_w)

    def desktop_ryzenadj():
        kwargs = {"resolve": ryzenadj_resolve} if ryzenadj_resolve is not None else {}
        return DesktopRyzenadjBackend(ceiling_hint_w=desktop_hint_w, root=root, **kwargs)

    def laptop_firmware():
        return LaptopFirmwareBackend(root=root)

    def cpu_regulator():
        return CpuPowerRegulator(root=root)

    def arm_levels():
        on_release = armada_os.reload_powerd if armada_os.powerd_present(root) else None
        return ArmPerformanceLevels(root=root, on_release=on_release)

    def alib():
        return AlibBackend(fallback, root=root,
                           write_max=cooler_write_max(device),
                           write_max_ac=charger_write_max(device))

    # Generic-AMD fallbacks, appended after every device-specific path: ryzenadj
    # first, then the acpi_call ALIB path when ryzenadj is absent.
    key = device.key
    # Unconfirmed ryzenadj writes were measured to hold the limit; ALIB let an Apex overshoot.
    unreadable_tail = (
        [ryzenadj_unverified, alib]
        if key in _UNREADABLE_RYZENADJ_YIELDS and ryzenadj_unverified is not None
        else []
    )
    amd_tail = [ryzenadj, *(unreadable_tail or [alib])]
    if getattr(device, "arch", "x86") == "arm":
        return [arm_levels]
    if key == "desktop_pc":
        # AMD RAPL can confirm a write it ignores, so it is never one of these.
        if device.vendor == "intel":
            return [laptop_firmware, *([intel] if desktop_cpu else []), cpu_regulator]
        return [laptop_firmware, ryzen_smu, desktop_ryzenadj, cpu_regulator]
    if key == "msi_claw_8_ex_ai_plus":
        # msi-wmi-platform echoes PL1/PL2 writes on this board while RAPL keeps the
        # firmware limits, so RAPL leads and firmware stays the fallback.
        return [intel, msi]
    if device.vendor == "intel":
        return [msi, intel]
    if key == "steam_machine":
        # Fremont's AMD Custom CPU 1772 is not a Ryzen Mobile model: physical
        # validation returns "unsupported model 124" from ryzenadj. A bundled
        # binary is therefore not a capability. Keep future firmware-attribute
        # paths discoverable, but never fall into write-only generic AMD methods.
        return [asus, lenovo, msi]
    if key == "playstation_5":
        # ryzenadj answers "unsupported model 72" on the PS5 APU and the console has no
        # firmware power attributes: the APU power budget belongs to its firmware.
        return []
    if key.startswith("steam_deck"):
        return [deck]
    if key == "rog_xbox_ally":
        return [amdgpu_ppt, asus, asus_nb_wmi, *amd_tail]
    if os_id != "anatase":
        if key == "msi_claw_a8":
            if os_id == "steamos":
                # Under SteamOS the APU ignores the firmware rails (they read back any request at ~20 W); ryzenadj holds.
                return [ryzenadj, msi_a8]
            # The SPPT/FPPT rails live in msi-wmi-platform; ryzenadj cannot read them back.
            return [msi_a8, ryzenadj]
        if key == "onexplayer_apex":
            # ALIB cannot read back; on Strix Halo it let a 30 W limit draw 70 W.
            return [ryzenadj, *unreadable_tail]
        if key in _RYZENADJ_ONLY_KEYS:
            return [asus, lenovo, msi, ryzenadj, *unreadable_tail]
        if key.startswith("rog_"):
            return [asus, asus_nb_wmi, lenovo, msi, *amd_tail]
        if key.startswith("legion_"):
            return [lenovo, asus, msi, *amd_tail]
        return [asus, lenovo, msi, *amd_tail]

    if key == "msi_claw_a8":
        return [msi_a8, ryzenadj]
    if key == "onexplayer_apex":
        return [dptc, ryzenadj, *unreadable_tail]
    if key in _RYZENADJ_ONLY_KEYS:
        return [dptc, asus, lenovo, msi, ryzenadj, *unreadable_tail]
    if key.startswith("rog_"):
        return [asus, asus_nb_wmi, *amd_tail]
    if key.startswith("legion_"):
        return [lenovo, asus, msi, *amd_tail]
    # generic / other AMD. intel-rapl excluded (AMD RAPL can confirm a write without
    # changing real TDP); deck excluded (steamdeck-hwmon matches any power*_cap chip,
    # incl. amdgpu's GPU cap — wrong rail).
    return [dptc, asus, lenovo, msi, *amd_tail]


_DESKTOP_MIN_W = 15


def _desktop_limits(device, root, hint_w=None, portable=False) -> TdpLimits | None:
    if device.key != "desktop_pc" or device.vendor != "intel":
        return None
    ceiling = firmware_pl1_ceiling_w(root, hint_w, portable)
    if ceiling is None:
        return None
    return TdpLimits(min(_DESKTOP_MIN_W, ceiling), ceiling, ceiling, ceiling)


def select_backend(device, root="/", ryzenadj_resolve=None, os_id=None,
                   desktop_ceiling_hint_w=None, portable=False) -> TDPBackend:
    """Pick the first supported TDP strategy for the detected device; else NullBackend.
    A desktop CPU is only driven when its firmware PL1 ceiling is readable."""
    capped_max = getattr(device, "capped_ryzenadj_max_w", None)
    if capped_max is not None:
        kwargs = {"resolve": ryzenadj_resolve} if ryzenadj_resolve is not None else {}
        return RyzenadjBackend(
            TdpLimits.from_profile(device),
            require_readback=True,
            write_temp_limit=False,
            hard_write_max_mw=capped_max * 1000,
            read_power_source=lambda: read_mains_state(root),
            safety_lock_path=_runtime_lock_path(root, f"ryzenadj-{device.key}.lock"),
            **kwargs,
        )
    if getattr(device, "monitor_only_power_fans", False):
        return NullBackend(f"monitor-only power support for {device.key}")
    desktop_limits = _desktop_limits(device, root, desktop_ceiling_hint_w, portable)
    fallback = desktop_limits or TdpLimits.from_profile(device)

    def ryzenadj():
        kwargs = {"resolve": ryzenadj_resolve} if ryzenadj_resolve is not None else {}
        gpd_recovery = is_gpd_win_mini_2025_tdp_recovery(device, root)
        strict_readback = device.key in _STRICT_RYZENADJ_KEYS or (
            device.key == "gpd_win_mini_2025" and not gpd_recovery
        )
        return RyzenadjBackend(
            fallback,
            write_max=cooler_write_max(device),
            write_max_ac=(
                None if gpd_recovery else charger_write_max(device)
            ),
            power_only_retry=gpd_recovery,
            require_readback=strict_readback,
            readback_fallback=device.key == "zotac_gaming_zone",
            lock_experimental=bool(getattr(device, "experimental_tdp_max_ac", None)),
            safety_lock_path=_runtime_lock_path(
                root,
                f"ryzenadj-{device.key}.lock",
            ),
            unreadable_marker_path=(
                _runtime_lock_path(root, f"ryzenadj-{device.key}.unreadable")
                if device.key in _UNREADABLE_RYZENADJ_YIELDS
                else None
            ),
            **kwargs,
        )

    def ryzenadj_unverified():
        kwargs = {"resolve": ryzenadj_resolve} if ryzenadj_resolve is not None else {}
        # F1 Pro already accepts manual charger requests on this write path.
        # Only the verification source changes; Auto stays within the profile.
        f1pro = device.key == "onexplayer_f1pro"
        backend = RyzenadjBackend(
            fallback,
            write_max=fallback.max_w,
            write_max_ac=charger_write_max(device) if f1pro else fallback.max_ac_w,
            write_temp_limit=f1pro,
            safety_lock_path=_runtime_lock_path(
                root,
                f"ryzenadj-unverified-{device.key}.lock",
            ),
            **kwargs,
        )
        backend.name = "ryzenadj-unverified"
        backend.measured_verification = True
        backend.readback = False
        backend.auto_tdp_supported = False
        backend.auto_tdp_safe = False
        return backend

    trace = []
    not_honored_fallback = None
    for make in _candidates(device, fallback, root, ryzenadj, os_id,
                            desktop_cpu=desktop_limits is not None,
                            desktop_hint_w=desktop_ceiling_hint_w,
                            ryzenadj_resolve=ryzenadj_resolve,
                            ryzenadj_unverified=ryzenadj_unverified):
        candidate = make.__name__
        try:
            backend = make()
        except Exception as exc:  # noqa: BLE001
            trace.append({
                "candidate": candidate,
                "backend": None,
                "supported": False,
                "error": type(exc).__name__,
            })
            continue
        trace_item = {
            "candidate": candidate,
            "backend": backend.name,
            "supported": bool(backend.supported),
        }
        if backend.supported and os.path.exists(
            _not_honored_path(root, device.key, backend.name)
        ):
            trace_item["ready"] = False
            trace_item["not_honored_this_boot"] = True
            trace.append(trace_item)
            if not_honored_fallback is None:
                not_honored_fallback = backend
            continue
        safety_locked = bool(getattr(backend, "safety_locked", False))
        ready = bool(backend.supported)
        if ready and not safety_locked:
            try:
                ready = bool(backend.selection_ready())
            except Exception as exc:  # noqa: BLE001
                ready = False
                trace_item["error"] = type(exc).__name__
        if backend.supported and not ready:
            trace_item["ready"] = False
            try:
                details = backend.selection_diagnostics()
            except Exception as exc:  # noqa: BLE001
                details = {}
                trace_item["diagnostics_error"] = type(exc).__name__
            if isinstance(details, dict):
                trace_item.update(details)
        trace.append(trace_item)
        blocks_fallback = bool(getattr(backend, "blocks_fallback", False))
        if ready or safety_locked or (backend.supported and blocks_fallback):
            backend.probe_trace = tuple(trace)
            return backend
    if not_honored_fallback is not None:
        not_honored_fallback.measured_not_honored = True
        not_honored_fallback.probe_trace = tuple(trace)
        return not_honored_fallback
    backend = NullBackend(f"no supported TDP interface for {device.key}")
    backend.probe_trace = tuple(trace)
    return backend


def select_desktop_cpu_backend(device, root="/", os_id=None, ceiling_hint_w=None, **kwargs):
    """The CPU limit of a machine in desktop mode whose handheld route is not the one to use:
    the Steam Machine and any unrecognised computer switched to that mode. None keeps it."""
    if device.key == "steam_machine":
        backend = CpuPowerRegulator(root=root)
    elif device.is_generic and getattr(device, "arch", "x86") != "arm":
        desktop = dataclasses.replace(DESKTOP_PC, vendor=device.vendor, chip=device.chip)
        backend = select_backend(desktop, root=root, os_id=os_id, desktop_ceiling_hint_w=ceiling_hint_w,
                                 portable=True, **kwargs)
    else:
        return None
    return backend if backend.supported else None


def select_low_battery_hold_backend(
    device,
    root="/",
    ryzenadj_resolve=None,
) -> RyzenadjBackend | None:
    if not is_legion_go_s_83n6(device, root):
        return None
    fallback = TdpLimits.from_profile(device)
    kwargs = {"resolve": ryzenadj_resolve} if ryzenadj_resolve is not None else {}
    backend = RyzenadjBackend(
        fallback,
        allow_unverified_hold=True,
        unverified_hold_restore={"pl1": 15, "pl2": 15, "pl3": 20},
        hold_rail_floors=legion_go_s_83n6_rail_floors(device, root),
        safety_lock_path=_runtime_lock_path(
            root,
            "low-battery-hold-legion-go-s-83n6.lock",
        ),
        **kwargs,
    )
    backend.name = "ryzenadj-low-battery-hold"
    backend.low_battery_hold_strategy = "legion-go-s-83n6"
    return backend
