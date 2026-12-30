"""Everything needed to explain a failing upscaler install from the support bundle alone."""

import copy
import math
import os
import platform
import re
import shlex
import time
from pathlib import Path

from steam_cleaner import vdf

from . import catalog, games, helixsr, helixsr_fg, ini, logread, pe, proton_runtime
from .assets import sha256

INI_KEYS = (
    "Upscalers.Dx11Upscaler", "Upscalers.Dx12Upscaler", "Upscalers.VulkanUpscaler",
    "FSR.Fsr4GpuSupport", "FSR.Fsr4Model", "FSR.Fsr4Update", "FSR.Fsr4ForceEnableInt8", "FSR.Fsr4ForceModel", "FSR.UpscalerIndex",
    "FrameGen.Enabled", "FrameGen.FGInput", "FrameGen.FGOutput", "FrameGen.FGNvngxReplacement", "FrameGen.DisableHudless", "OptiFG.HUDFix",
    "XeFG.InterpolationCount", "XeFG.OverrideInterpolationCount",
    *(f"QualityOverrides.QualityRatio{mode}" for mode in ("DLAA", "UltraQuality", "Quality", "Balanced", "Performance", "UltraPerformance")),
    "QualityOverrides.QualityRatioOverrideEnabled", "Sharpness.OverrideSharpness", "Sharpness.Sharpness", "CAS.Enabled", "CAS.MotionSharpnessEnabled", "HelixSR.Int8",
    "Plugins.LoadAsiPlugins", "Plugins.LoadCustomAmdxc64OnRdna2", "Spoofing.Dxgi", "Log.LogLevel",
)
_NOTEWORTHY = re.compile(r"\[(?:W|E|C)\]|Creating new|FSR4|Fsr4|FrameGen|FG |XeFG|Nukem|OptiFG|working as|Adapter Desc|custom|dlssg", re.I)
_SKIP = re.compile(r"VulkanSpoofing|freely downloadable|GitHub :|Nexus  :|paid for these|MULTIPLAYER|-{10}")
LOG_LINES = 60
LINE_CHARS = 220


REQUEST_KEYS = ("build", "optiscaler_release", "model", "quality", "fg", "fg_route", "fg_multiplier", "vulkan_native", "proxy", "sharpness", "hud_fix", "confirm_anti_cheat", "key", "value", "key_action", "value_omitted", "multiplier", "flow", "flow_scale", "performance", "enabled", "mode", "target_fps", "max_multiplier", "int8", "scaling_enabled", "scaling_factor", "scaling_sharpness", "engine", "fg_mode", "blocker", "source", "http_status", "rate_remaining", "rate_reset_s")


def fields(value, keys, limit=160):
    if not isinstance(value, dict):
        return {}
    return {key: (item[:limit] if isinstance(item, str) else item)
            for key in keys if isinstance((item := value.get(key)), (str, bool, int, float))}


def with_job_reference(value: dict, key: str) -> dict:
    result = {name: item for name, item in value.items() if name != key}
    identifier = value.get(key)
    if isinstance(identifier, str) and re.fullmatch(r"[0-9a-f]{12}", identifier):
        result[key] = "job-" + "-".join(identifier[index:index + 4] for index in range(0, 12, 4))
    return result


# Opening a page refreshes the wiki and checks the log; in a report those only bury what the user did.
_ROUTINE_ACTIONS = frozenset({"refresh_wiki", "verify"})
_CHANGING_ACTIONS = frozenset({"install", "configure", "uninstall", "image_settings", "image_restore", "set_ini"})


def report_actions(actions) -> list[dict]:
    """The last actions that changed something; the full install snapshot only where it changed."""
    kept = [action for action in (actions or []) if isinstance(action, dict) and action.get("action") not in _ROUTINE_ACTIONS][-20:]
    result, last = [], None
    for action in kept:
        event = {key: value for key, value in action.items() if key != "snapshot"}
        snapshot = action.get("snapshot")
        if snapshot and snapshot != last and action.get("action") in _CHANGING_ACTIONS:
            event["snapshot"] = snapshot
            last = snapshot
        result.append(with_job_reference(event, "job_id"))
    return result


def _selector_snapshot(value: dict) -> dict:
    result = {key: value[key] for key in ("steam_rows", "shortcut_rows", "filtered", "unchecked_shortcuts", "no_metadata", "not_game",
                                          "unreadable", "recovered")
              if type(value.get(key)) is int and 0 <= value[key] <= 1_000_000}
    if type(value.get("compat_ms")) is int and 0 <= value["compat_ms"] <= 86_400_000:
        result["compat_ms"] = value["compat_ms"]
    unavailable = value.get("unavailable")
    if isinstance(unavailable, dict):
        result["unavailable"] = {key: unavailable[key] for key in ("unifideck_not_installed", "unifideck_no_exe", "unifideck_missing")
                                 if type(unavailable.get(key)) is int and 0 <= unavailable[key] <= 1_000_000}
    if type(value.get("observed_at")) is int and 0 <= value["observed_at"] <= 4_294_967_295:
        result["observed_at"] = value["observed_at"]
    if "complete" in value and (value["complete"] is None or type(value["complete"]) is bool):
        result["complete"] = value["complete"]
    if value.get("compatibility") in ("pending", "ready", "partial"):
        result["compatibility"] = value["compatibility"]
    rejected = value.get("manifest_rejected")
    if isinstance(rejected, dict):
        result["manifest_rejected"] = {key: rejected[key] for key in ("not_installed", "no_folder", "invalid", "unreadable")
                                       if type(rejected.get(key)) is int and 0 <= rejected[key] <= 1_000_000}
    result["samples"] = []
    samples = value.get("samples")
    for sample in samples[:12] if isinstance(samples, list) else ():
        if (isinstance(sample, dict) and type(sample.get("appid")) is int and 0 < sample["appid"] < 2**31
                and type(sample.get("collection")) is bool and type(sample.get("manifest")) is bool
                and sample.get("local") in ("true", "false", "missing", "unreadable") and sample.get("row") in ("visible", "unavailable")):
            result["samples"].append({key: sample[key] for key in ("appid", "collection", "manifest", "local", "row")})
    omissions = value.get("omissions")
    if isinstance(omissions, list):
        result["omissions"] = [{"appid": item["appid"], "reason": item["reason"]} for item in omissions[:12]
                               if isinstance(item, dict) and type(item.get("appid")) is int and 0 < item["appid"] < 2**31
                               and item.get("reason") in ("no_metadata", "unreadable")]
    return result


def _frame_gen_row(value: dict) -> dict:
    def text(key, pattern):
        item = value.get(key)
        return item if isinstance(item, str) and re.fullmatch(pattern, item) else None
    result = {
        "engine": text("engine", r"[a-z0-9_-]{1,20}"),
        "label": text("label", r"[\w .\-]{1,40}"),
        "installed": text("installed", r"[\w.\-]{1,24}"),
        "available": text("available", r"[\w.\-]{1,24}"),
        "phase": value.get("phase") if value.get("phase") in ("checking", "updating") else None,
        "message": text("message", r"up\.[A-Za-z0-9_.]{1,60}"),
        "foreign_notice": value.get("foreign_notice") is True,
    }
    if type(value.get("observed_at")) is int and 0 <= value["observed_at"] <= 4_294_967_295:
        result["observed_at"] = value["observed_at"]
    if type(value.get("appid")) is int and 0 < value["appid"] < 2**32:
        result["appid"] = value["appid"]
    if type(value.get("anr_offered")) is bool:
        result["anr_offered"] = value["anr_offered"]
    return result


def frontend_context(value) -> dict:
    value = value if isinstance(value, dict) else {}
    running = value.get("running")
    result = {key: value[key][:40] for key in ("collected_at", "status") if isinstance(value.get(key), str)}
    result["status"] = result.get("status") if result.get("status") in ("available", "unavailable") else "unavailable"
    if value.get("selector_status") in ("unopened", "failed", "observed"):
        result["selector_status"] = value["selector_status"]
        if value["selector_status"] == "observed" and isinstance(value.get("selector"), dict):
            result["selector"] = _selector_snapshot(value["selector"])
    if isinstance(value.get("frame_gen_row"), dict):
        result["frame_gen_row"] = _frame_gen_row(value["frame_gen_row"])
    badges = value.get("badges") if isinstance(value.get("badges"), dict) else {}
    result["badges"] = {
        "covers": badges.get("covers") if isinstance(badges.get("covers"), bool) else None,
        "in_game": badges.get("in_game") if badges.get("in_game") in ("off", "start", "always") else None,
    }
    scan = badges.get("cover_scan")
    if isinstance(scan, dict):
        counts = {key: scan[key] for key in ("labelled", "images", "placed") if type(scan.get(key)) is int and 0 <= scan[key] < 10**6}
        skipped = scan.get("skipped") if isinstance(scan.get("skipped"), dict) else {}
        counts["skipped"] = {key: value for key, value in skipped.items()
                             if key in ("size", "no_tile", "collapsed", "icon", "collection", "hidden") and type(value) is int and 0 <= value < 10**6}
        result["badges"]["cover_scan"] = counts
    result["reported"] = bool(value)
    result["running"] = None
    if isinstance(running, dict):
        result["running"] = {key: running[key][:256] for key in ("stable_appid", "name") if isinstance(running.get(key), str)}
        live = running.get("live_appid")
        if isinstance(live, (str, int)) and not isinstance(live, bool):
            if re.fullmatch(r"[0-9]{1,20}", str(live)) and int(live) > 0:
                result["running"]["live_appid"] = str(live)
        result["running"]["is_non_steam"] = running.get("is_non_steam") if isinstance(running.get("is_non_steam"), bool) else None
    result["games"] = {}
    games_value = value.get("games")
    if isinstance(games_value, dict):
        for appid, facts in list(games_value.items())[:12]:
            if isinstance(facts, dict) and re.fullmatch(r"[0-9]{1,20}", str(appid)):
                result["games"][str(appid)] = steam_facts(facts)
    return result


# Steam's EAppOwnershipFlags, named so a report reads as a licence, not a number.
_OWNERSHIP = ((1, "subscribed"), (2, "free_license"), (4, "region_restricted"), (32, "shared_license"),
              (64, "free_weekend"), (128, "retail_license"), (256, "license_locked"), (512, "license_pending"),
              (1024, "license_expired"), (2048, "license_permanent"), (4096, "license_recurring"),
              (8192, "license_canceled"), (16384, "auto_grant"), (131072, "rental"), (262144, "site_license"),
              (2097152, "timed_trial"))


def steam_facts(facts: dict) -> dict:
    """What Steam said live about one game; launch options keep only their technical parts."""
    flags = facts.get("ownership_flags")
    priority = facts.get("compat_priority")
    result = {
        **({"compat_priority": priority} if type(priority) is int and 0 <= priority <= 255 else {}),
        "ownership": [name for bit, name in _OWNERSHIP if isinstance(flags, int) and not isinstance(flags, bool) and flags & bit],
        "owned_by_user": facts.get("owned_by_user") if isinstance(facts.get("owned_by_user"), bool) else None,
        "free": facts.get("free") if isinstance(facts.get("free"), bool) else None,
        "beta": facts["beta"][:64] if isinstance(facts.get("beta"), str) and re.fullmatch(r"[\w.\- ]{0,64}", facts["beta"]) else None,
        "build_id": facts.get("build_id") if isinstance(facts.get("build_id"), int) and not isinstance(facts.get("build_id"), bool) else None,
        "compat_tool": facts["compat_tool"][:80] if isinstance(facts.get("compat_tool"), str) and re.fullmatch(r"[\w.\- ]{0,80}", facts["compat_tool"]) else None,
    }
    if isinstance(facts.get("launch_options"), str):
        result["launch_live"] = launch_diagnostics(facts["launch_options"][:16384])
    return result


def ini_request(path: Path, key: str, value: str) -> dict:
    requested = {"key": str(key)[:120], "value_omitted": True}
    try:
        sections = ini.schema(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return requested
    matches = [(f"{section['name']}.{item['key']}", item) for section in sections for item in section["keys"]
               if key in (item["key"], f"{section['name']}.{item['key']}")]
    if len(matches) != 1:
        return requested
    dotted, item = matches[0]
    value = str(value).strip()
    scalar = re.fullmatch(r"(?:auto|true|false|[-+]?[0-9]+(?:\.[0-9]+)?)", value, re.I)
    choice = value in (ini._choices(item.get("help", [])) or []) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,39}", value)
    if scalar or choice:
        return {"key": dotted[:120], "value": value[:80]}
    return requested


def components(value) -> list[dict]:
    if not isinstance(value, list):
        return []
    result = []
    for item in value[:32]:
        if not isinstance(item, dict):
            continue
        identifier, digest = item.get("id"), item.get("sha256")
        if (isinstance(identifier, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", identifier)
                and isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest)):
            entry = {"id": identifier, "sha256": digest}
            for key in ("source", "version", "fallback"):
                value = item.get(key)
                if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,63}", value):
                    entry[key] = value
            result.append(entry)
    return result


_DETAIL = re.compile(r"\b[A-Z][A-Za-z]*(?:Error|Exception|Timeout)\b|\bHTTP Error \d{3}\b|\bE[A-Z]{3,15}\b"
                     r"|timed out|Name or service not known|Temporary failure in name resolution"
                     r"|certificate verify failed|Connection (?:refused|reset by peer)|No space left on device"
                     r"|bridge missing")


def error_detail(text) -> str | None:
    """Only the recognisable parts of a failure (exception type, HTTP status, errno, network cause): enough to tell
    a server or network problem from ours, never free text that could carry a URL token or a path."""
    text = str(text or "")
    if re.fullmatch(r"\d{1,15}", text):
        return text
    found = list(dict.fromkeys(_DETAIL.findall(text)))
    return "; ".join(found)[:160] or None


def verification_since(install: dict) -> float | None:
    stamps = [value for key in ("installed_at", "verification_since")
              if type(value := install.get(key)) in (int, float) and math.isfinite(value)]
    return max(stamps) if stamps else None


def solution(plan) -> dict | None:
    if not isinstance(plan, dict):
        return None
    def enum(value, allowed):
        return value if isinstance(value, str) and value in allowed else None
    quality = plan.get("quality") if isinstance(plan.get("quality"), dict) else {}
    result = {
        "effective_api": enum(plan.get("effective_api"), {"d3d11", "d3d12", "vulkan"}),
        "api_source": enum(plan.get("api_source"), {"recipe", "detected", "unknown"}),
        "quality": {"owner": enum(quality.get("owner"), {"panel", "game"}),
                    "reason": enum(quality.get("reason"), {"recipe_quality_game"})},
        "blocked_reason": enum(plan.get("blocked_reason"), {"recipe_api_conflict", "recipe_unresolved", "recipe_unsupported", "fg_unsupported"}),
        "recipe_revision": plan.get("recipe_revision") if type(plan.get("recipe_revision")) is int and 0 <= plan["recipe_revision"] <= 1000000 else None,
        "input_reconciled": plan.get("input_reconciled") is True,
        "recommended_input": enum(plan.get("recommended_input"), {"dlss", "fsr", "fsr2", "fsr3", "fsr31", "xess", "DLSS"}),
        "dependencies": [], "fg_plan": None, "offered_fg_plan": None,
        "warning_reason": enum(plan.get("warning_reason"), {"recipe_api_conflict"}),
    }
    dependencies = plan.get("dependencies")
    if isinstance(dependencies, (list, tuple)):
        result["dependencies"] = [value for value in dependencies[:16]
                                  if isinstance(value, str) and re.fullmatch(r"[a-z0-9-]{1,80}", value)]
    def fg_route(value):
        if not isinstance(value, dict):
            return None
        return {"input": enum(value.get("input"), {"upscaler", "dlssg", "nukems", "fsrfg", "xefg", "nvngxfg"}),
                "output": enum(value.get("output"), {"fsrfg", "xefg", "nukems", "auto"}),
                "source": enum(value.get("source"), {"game", "optiscaler", *catalog.FG_ADDONS}),
                "follows_game": value.get("follows_game") is True,
                "experimental": value.get("experimental") is True}
    for key in ("fg_plan", "offered_fg_plan"):
        fg = plan.get(key)
        if isinstance(fg, dict):
            routes = fg.get("routes") if isinstance(fg.get("routes"), dict) else {}
            result[key] = {**fg_route(fg), "route": enum(fg.get("route"), {"game", "optiscaler", *catalog.FG_ADDONS}),
                           "routes": {name: fg_route(routes[name]) for name in ("game", "optiscaler", *catalog.FG_ADDONS)
                                      if isinstance(routes.get(name), dict)}}
    return result


def snapshot(install, excerpt: bool = False) -> dict:
    """`excerpt` keeps the log lines too, for an install about to go: its log goes with it."""
    try:
        return _snapshot(install, excerpt)
    except Exception as error:
        return {"at": time.time(), "observed": {"result": "unknown", "error": type(error).__name__}}


def _snapshot(install, excerpt: bool = False) -> dict:
    result = {"at": time.time(), "applied": None, "observed": {"result": "not_installed"}}
    if not isinstance(install, dict):
        return result
    applied = fields(install, ("build", "engine", "archive", "proxy", "installed_at", "verification_since", "recipe", "recipe_revision", "game_build", "helix_release"))
    applied["options"] = fields(install.get("options"), REQUEST_KEYS)
    if "game_config_profile" in install:
        applied["game_config_profile"] = copy.deepcopy(fields(install["game_config_profile"], ("state", "before", "managed")))
    applied["solution"] = solution(install.get("solution"))
    applied["fg_plan"] = solution({"fg_plan": install.get("fg_plan")})["fg_plan"]
    applied["components"] = [{**item, "sha256": "-".join(item["sha256"][index:index + 4] for index in range(0, 64, 4))}
                             for item in components(install.get("components"))]
    if install.get("target") and install.get("engine", "optiscaler") == "optiscaler":
        path = Path(install["target"]) / "OptiScaler.ini"
        applied["ini"] = ini_values(path)
        applied["ini_drift"] = ini_drift(install, path)
        applied["advanced"] = [ini_request(path, key, value) for key, value in list(install.get("edited", {}).items())[:40]]
    applied["recipe_dependencies"] = [value for value in install.get("recipe_dependencies", [])[:16]
                                      if isinstance(value, str) and re.fullmatch(r"[a-z0-9-]{1,80}", value)]
    if "mhw-fsr" in applied["recipe_dependencies"] and install.get("target"):
        graphics = Path(install["target"]) / "graphics_option.ini"
        keys = ("GraphicsOption.DirectX12Enable", "GraphicsOption.NVIDIA DLSS",
                "GraphicsOption.ResolutionScaling", "GraphicsOption.FidelityFX CAS")
        try:
            if not graphics.is_symlink() and graphics.is_file() and graphics.stat().st_size <= 1024 * 1024:
                applied["mhw_graphics"] = fields(ini_values(graphics, keys), keys)
        except OSError:
            applied["mhw_graphics"] = None
    applied["native_dlls"] = [str(value)[:80] for value in install.get("native_dlls", [])[:16]]
    engine = install.get("engine", "optiscaler")
    if engine == "helixsr":
        facts = helixsr.read_install_log(install)
        verdict = helixsr.verdict(facts)
    elif engine in ("dll", "proton"):
        facts, verdict = {"unverifiable": True}, "unverifiable"
    else:
        facts = logread.read(Path(install.get("target", "")), since=verification_since(install))
        verdict = logread.verdict(facts)
        if excerpt and install.get("target"):
            result["log_excerpt"] = _log_excerpt(Path(install["target"]))
    observed = fields(facts, ("present", "stale", "modified", "upscaler", "input", "fg", "errors", "unverifiable",
                              "fsr4_model", "dx11_texture_failed", "dx11_motion_vectors_missing",
                              "xefg_max_interpolations", "xefg_selected_interpolations"))
    if facts.get("error_sources"):
        observed["error_sources"] = facts["error_sources"]
    observed.update(result=verdict, source="game_log" if engine not in ("dll", "proton") else "unavailable",
                    injector_version=facts.get("version"),
                    **logread.provider_observation(facts if engine == "optiscaler" else {}))
    observed["resolution_source"] = facts.get("resolution_source", "unavailable")
    if engine == "optiscaler" and (fallen := logread.fallback(install, facts)):
        observed["fallback"] = fallen
    for name in ("resolution", "initial_resolution"):
        resolution = facts.get(name)
        if isinstance(resolution, dict):
            observed[name] = {key: value for key, value in resolution.items() if key in ("render", "output")
                              and isinstance(value, list) and len(value) == 2 and all(type(n) is int for n in value)}
    result.update(applied=applied, observed=observed)
    return result


def ini_values(path: Path, extra=None) -> dict:
    """Panel's reported OptiScaler.ini keys (plus the user's own edited ones) as they stand in the file."""
    keys = {*INI_KEYS, *(k for k in (extra or {}) if isinstance(k, str))}
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return {"missing": True}
    values, section = {}, ""
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1]
        elif "=" in stripped and not stripped.startswith(";"):
            key, value = stripped.split("=", 1)
            dotted = f"{section}.{key.strip()}"
            if dotted in keys:
                values[dotted] = value.strip()[:160]
    return values


def ini_drift(install: dict, path: Path) -> dict:
    """Keys changed in OptiScaler.ini since Panel last wrote it: who changed them is not ours to know, only that
    Panel's write did land and something else rewrote it afterwards."""
    written = install.get("ini_written")
    if not isinstance(written, dict) or not isinstance(written.get("values"), dict):
        return {"status": "unrecorded"}
    now = ini_values(path, install.get("edited"))
    if now.get("missing"):
        return {"status": "missing", "written_at": written.get("at")}
    try:
        modified = path.stat().st_mtime
    except OSError:
        modified = None
    changed = {key: {"panel": value, "now": now.get(key)} for key, value in written["values"].items()
               if now.get(key) != value}
    return {"status": "changed" if changed else "as_written", "written_at": written.get("at"),
            "modified_at": modified, "keys": dict(list(changed.items())[:24])}


def _manifest_check(target: Path, deadline: float | None = None) -> dict:
    """Skip hashes past the deadline so slow storage can still report file presence."""
    try:
        import json
        manifest = json.loads((target / games.MANIFEST_DIR / "manifest.json").read_text())
    except (OSError, ValueError):
        return {"present": False}
    missing, changed, unverified = [], [], []
    for relative, digest in manifest.get("files", {}).items():
        path = target / relative
        if not path.is_file():
            missing.append(relative)
        elif digest and deadline is not None and time.monotonic() > deadline:
            unverified.append(relative)
        elif digest and sha256(path) != digest:
            changed.append(relative)
    result = {"present": True, "files": len(manifest.get("files", {})), "missing": missing, "changed": changed,
              "backups": manifest.get("backups", [])}
    if unverified:
        result["unverified"] = unverified
    return result


def _chunk(path: Path, size: int, head: bool = False) -> list[str]:
    try:
        with open(path, "rb") as handle:
            if not head:
                handle.seek(0, os.SEEK_END)
                handle.seek(max(0, handle.tell() - size))
            return handle.read(size).decode("utf-8", "replace").splitlines()
    except OSError:
        return []


# Timestamp and pointers only; 0x8xxxxxxx stays because it is an HRESULT.
_VARIABLE = re.compile(r"^\[\d[\d:.\-T ]*\]|0x(?!8[0-9a-f]{7}\b)[0-9a-f]{5,}", re.I)


def _log_excerpt(target: Path) -> list[str]:
    path = target / logread.LOG_NAME
    try:
        large = path.stat().st_size > logread.MAX_BYTES + logread.HEAD_BYTES
    except OSError:
        return []
    # A huge log keeps its startup lines in the head; the tail alone can be one repeated query.
    lines = (_chunk(path, logread.HEAD_BYTES, head=True)[:-1] if large else []) + \
        (_chunk(path, logread.MAX_BYTES)[1:] if large else _chunk(path, logread.MAX_BYTES))
    # Some games log the same query thousands of times in a row; one copy with a count keeps the startup lines in view.
    runs: list[list] = []
    for line in lines:
        if not _NOTEWORTHY.search(line) or _SKIP.search(line):
            continue
        key = _VARIABLE.sub("#", line)
        if runs and runs[-1][0] == key:
            runs[-1][2] += 1
        else:
            runs.append([key, line[:LINE_CHARS], 1])
    picked = [line if count == 1 else f"{line} (x{count})" for _, line, count in runs]
    return picked if len(picked) <= LOG_LINES else picked[:LOG_LINES // 2] + picked[-(LOG_LINES - LOG_LINES // 2):]


def _tail(path: Path) -> list[str]:
    return [line[:LINE_CHARS] for line in _chunk(path, 64 * 1024)[-LOG_LINES:]]


_LAUNCH_DLLS = {name.removesuffix('.dll').lower() for name in games.PROXY_NAMES} | {
    'd3d11', 'nvapi', 'nvapi64', 'd3dcompiler_47', 'msvcp140', 'vcruntime140', 'msvcrt40', 'reshade64',
}
_LAUNCH_MODES = {'n', 'b', 'n,b', 'b,n', 'native', 'builtin', 'native,builtin', 'builtin,native', ''}
_LAUNCH_WRAPPERS = {'mako': 'mako', 'mako-run': 'mako', 'mako-launch': 'mako', 'lsfg': 'lsfg', 'lsfg-vk': 'lsfg', 'lsfg-launch': 'lsfg',
                    'mangohud': 'mangohud', 'gamemoderun': 'gamemoderun'}


_LAUNCH_FG_ENV = {
    'ENABLE_GAMESCOPE_WSI': 'switch', 'DISABLE_LSFGVK': 'switch', 'DISABLE_LSFG': 'switch', 'PDC_LOSSLESS': 'switch', 'DXVK_HDR': 'switch', 'PROTON_ENABLE_HDR': 'switch',
    'VK_LOADER_LAYERS_ENABLE': 'switch', 'MESA_VK_WSI_PRESENT_MODE': 'switch', 'force_vk_vendor': 'switch',
    'LSFGVK_PROFILE': 'profile', 'MAKO_PROFILE': 'profile',
    'LSFGVK_CONFIG': 'path', 'MAKO_CONFIG': 'path', 'MAKO_LAUNCH_CONFIG': 'path',
    'ENABLE_VKBASALT': 'switch', 'VKBASALT_CONFIG_FILE': 'path', 'VKBASALT_CONFIG_RELOAD': 'switch',
}


_GE_PROTON_UPGRADES = {'PROTON_FSR4_UPGRADE', 'PROTON_MLFG_UPGRADE', 'PROTON_STREAMLINE_UPGRADE'}


def launch_diagnostics(value) -> dict:
    result = {'command_placeholder': False, 'command_first': False, 'render_flags': [], 'wrappers': [],
              'dll_overrides': [], 'omitted_count': 0, 'reshade_redirected': False, 'framegen_env': {}}
    if not isinstance(value, str):
        return result
    try:
        tokens = shlex.split(value[:16384])
    except ValueError:
        result['omitted_count'] = 1
        return result
    result['command_first'] = tokens[:1] == ['%command%']
    for token in tokens:
        name, assignment, assigned = token.partition('=')
        if assignment and name in _GE_PROTON_UPGRADES:
            if not result['command_placeholder'] and '%command%' in tokens:
                result['framegen_env'][name] = 'disabled' if assigned in ('', '0') else 'enabled'
            continue
        if token == '%command%':
            result['command_placeholder'] = True
        elif token.lower() in ('-dx11', '-d3d11', '-dx12', '-d3d12'):
            flag = 'dx11' if token.lower() in ('-dx11', '-d3d11') else 'dx12'
            if flag not in result['render_flags']:
                result['render_flags'].append(flag)
        elif (name := token.partition('=')[0]) in _LAUNCH_FG_ENV and '=' in token:
            value_class = 'empty'
            assigned = token.partition('=')[2]
            kind = _LAUNCH_FG_ENV[name]
            if assigned:
                if kind == 'switch':
                    value_class = assigned if assigned in ('0', '1') else 'other'
                elif kind == 'profile':
                    # A pdc-shaped name is syntax, not ownership or observed activity.
                    value_class = 'pdc' if re.fullmatch(r'pdc-(?:[0-9]{1,20}|none)', assigned) else 'other'
                else:
                    value_class = 'set'
            result['framegen_env'][name] = value_class
        elif token.startswith('RESHADE_BASE_PATH_OVERRIDE='):
            result['reshade_redirected'] = bool(token.partition('=')[2])
        elif token.startswith('WINEDLLOVERRIDES='):
            for override in token.partition('=')[2].split(';'):
                names, separator, mode = override.partition('=')
                names = [name.lower().removesuffix('.dll') for name in names.split(',')]
                if separator and all(name in _LAUNCH_DLLS for name in names) and mode.lower() in _LAUNCH_MODES:
                    result['dll_overrides'].extend({'name': name, 'mode': mode.lower()} for name in names)
                else:
                    result['omitted_count'] += 1
        elif '=' not in token and (wrapper := _LAUNCH_WRAPPERS.get(Path(token).name)):
            if wrapper not in result['wrappers']:
                result['wrappers'].append(wrapper)
        else:
            result['omitted_count'] += 1
    if len(value) > 16384:
        result['omitted_count'] += 1
    return result


def provenance(installed) -> dict:
    result = {'store': 'unknown', 'launcher': 'unknown', 'source': 'unknown',
              'license': 'unknown', 'authenticity': 'unknown'}
    if installed is None:
        return result
    if installed.launcher:
        launcher, _, runner = installed.launcher
        result['launcher'] = launcher if launcher in ('heroic', 'lutris') else 'unknown'
        result['source'] = 'launcher_config'
        if launcher == 'heroic':
            result['store'] = {'legendary': 'epic', 'gog': 'gog', 'nile': 'amazon'}.get(runner, 'unknown')
    elif installed.shortcut:
        result['source'] = 'external_shortcut'
    else:
        result.update(store='steam', launcher='steam', source='manual' if installed.manual_location else 'steam_manifest')
    return result


_LOCALCONFIG_CACHE: dict[str, tuple[tuple[int, int], dict]] = {}


def _localconfig_apps(path: Path) -> dict:
    """The apps of one account's localconfig.vdf, parsed once per file change and shared by the readers below."""
    try:
        stat = path.stat()
        stamp = (stat.st_mtime_ns, stat.st_size)
    except OSError:
        stamp = None
    cached = _LOCALCONFIG_CACHE.get(str(path))
    if stamp and cached and cached[0] == stamp:
        return cached[1]
    apps = (vdf.read_text(path).get("userlocalconfigstore") or {}).get("software", {}).get("valve", {}).get("steam", {}).get("apps", {})
    apps = apps if isinstance(apps, dict) else {}
    if stamp:
        if len(_LOCALCONFIG_CACHE) >= 4:
            _LOCALCONFIG_CACHE.clear()
        _LOCALCONFIG_CACHE[str(path)] = (stamp, apps)
    return apps


def _steam_config(home: str, appid: str) -> dict:
    """The compatibility tool and launch options Steam will actually use for the game."""
    result: dict = {}
    for root in games.steam_roots(home):
        try:
            mapping = (vdf.read_text(root / "config/config.vdf").get("installconfigstore") or {}) \
                .get("software", {}).get("valve", {}).get("steam", {}).get("compattoolmapping", {})
            tool = mapping.get(appid) if isinstance(mapping, dict) else None
            if isinstance(tool, dict) and tool.get("name"):
                result["compat_tool"] = tool.get("name")
        except (OSError, ValueError, AttributeError):
            pass
        try:
            profiles = [p for p in (root / "userdata").iterdir() if p.name.isdecimal()]
        except OSError:
            profiles = []
        for profile in profiles:
            try:
                app = _localconfig_apps(profile / "config/localconfig.vdf").get(appid)
                if isinstance(app, dict) and "launchoptions" in app:
                    result["launch_diagnostics"] = launch_diagnostics(app["launchoptions"])
            except (OSError, ValueError, AttributeError):
                continue
    shortcut = games.shortcut_launch_options(home, appid)
    if shortcut is not None:
        result["launch_diagnostics"] = launch_diagnostics(shortcut)
    return result


def _mako_launch_family(options) -> str | None:
    if not isinstance(options, str):
        return None
    options = options[:16384]
    wrapper = re.search(r"mako-(run|launch|framegen)(?![\w-])", options)
    if not wrapper and not re.search(r"\bMAKO_(?:CONFIG|PROFILE|LAUNCH_CONFIG)=", options):
        return None
    if "/panel-de-control/mako/" in options:
        return "panel"
    return f"mako-{wrapper[1]}" if wrapper and wrapper[1] in ("run", "launch") else "other"


def mako_launchers(home: str) -> dict:
    """How Steam launches each Steam game with Mako: Panel's setup, someone else's, or none. Public AppIDs only."""
    found: dict[int, str | None] = {}
    read = unreadable = 0
    for root in games.steam_roots(home):
        try:
            profiles = [p for p in (root / "userdata").iterdir() if p.name.isdecimal()]
        except OSError:
            continue
        for profile in profiles:
            try:
                apps = _localconfig_apps(profile / "config/localconfig.vdf")
            except FileNotFoundError:
                continue
            except (OSError, ValueError):
                unreadable += 1
                continue
            read += 1
            for appid, app in apps.items():
                if isinstance(app, dict) and re.fullmatch(r"[0-9]{1,10}", str(appid)) and 0 < int(appid) < 2**31:
                    family = _mako_launch_family(app.get("launchoptions"))
                    found[int(appid)] = family or found.get(int(appid))
    counts = {"panel": 0, "foreign": 0, "none": 0}
    for family in found.values():
        counts["none" if family is None else "panel" if family == "panel" else "foreign"] += 1
    listed = sorted(((appid, family) for appid, family in found.items() if family is not None), key=lambda item: (item[1] == "panel", item[0]))
    status = "ok" if not unreadable else "partial" if read else "unreadable"
    return {"status": status, "unreadable": unreadable, "counts": counts,
            "games": [{"appid": appid, "family": family} for appid, family in listed[:24]]}


def environment() -> dict:
    os_release = {}
    try:
        for line in Path("/etc/os-release").read_text().splitlines():
            key, _, value = line.partition("=")
            if key in ("NAME", "VERSION_ID", "BUILD_ID"):
                os_release[key.lower()] = value.strip('"')
    except OSError:
        pass
    return {"kernel": platform.release(), **os_release}


def _report_install(install):
    if not isinstance(install, dict):
        return None
    result = fields(install, ('build', 'engine', 'archive', 'proxy', 'installed_at', 'verification_since',
                             'recipe', 'recipe_revision', 'game_build', 'helix_release'))
    result['options'] = fields(install.get('options'), tuple(key for key in REQUEST_KEYS if key not in ('key', 'value')))
    result['components'] = components(install.get('components'))
    result['solution'] = solution(install.get('solution'))
    result['recipe_dependencies'] = [verb for verb in install.get('recipe_dependencies', [])[:16]
                                     if isinstance(verb, str) and re.fullmatch(r'[a-z0-9-]{1,80}', verb)]
    result['game_config'] = [fields(entry, ('tag', 'attribute', 'value', 'before', 'state')) for entry in install.get('game_config', [])[:4]
                             if isinstance(entry, dict)]
    result['native_dlls'] = [name for name in install.get('native_dlls', [])[:16]
                             if isinstance(name, str) and name.lower().removesuffix('.dll') in _LAUNCH_DLLS]
    return result


def _report_history(history):
    if not isinstance(history, list):
        return []
    result = []
    for item in history[-8:]:
        if not isinstance(item, dict):
            continue
        clean = fields(item, ('build', 'proxy', 'at', 'result', 'recipe', 'recipe_revision', 'game_build'))
        clean['facts'] = fields(item.get('facts'), ('present', 'stale', 'upscaler', 'input', 'fg', 'errors', 'version'))
        result.append(clean)
    return result


def recorded_state(appid: str, entry: dict) -> dict:
    """Panel's own record of a game, read from memory only: no folder, log or Steam file is touched."""
    removal = copy.deepcopy(entry.get("last_removal"))
    if isinstance(removal, dict) and isinstance(profile := removal.get("game_config_profile"), dict):
        if profile.pop("pending_receipt", None):
            profile["pending"] = True
    return {"appid": appid, "scanned": False, "actions": report_actions(entry.get("actions")),
            "previous": copy.deepcopy(entry.get("previous")), "install": _report_install(entry.get("install")),
            "last_removal": removal,
            "history": _report_history(entry.get("history")), "failed_builds": failed_builds(entry.get("failed_builds"))}


def failed_builds(value) -> list[dict]:
    """Builds that closed the game within the short window; only identifiers, versions and numbers travel."""
    if not isinstance(value, dict):
        return []
    result = []
    for build_id, item in list(value.items())[:8]:
        if not (isinstance(build_id, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", build_id) and isinstance(item, dict)):
            continue
        row: dict = {"build": build_id}
        for key in ("version", "archive"):
            text = item.get(key)
            if isinstance(text, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,63}", text):
                row[key] = text
        for key in ("seconds", "at"):
            if isinstance(item.get(key), (int, float)) and not isinstance(item.get(key), bool):
                row[key] = item[key]
        result.append(row)
    return result


def game_report(home: str, appid: str, entry: dict, installed=None, deadline: float | None = None) -> dict:
    install = entry.get("install") if isinstance(entry.get("install"), dict) else None
    installed = installed or games.find_installed(home, appid)
    report = recorded_state(appid, entry)
    del report["scanned"]
    report.update({
        "name": installed.name if installed else None,
        "state_flags": installed.state_flags if installed else None,
        "build_id": installed.build_id if installed else None,
        "provenance": provenance(installed),
        "shortcut": installed.shortcut if installed else None,
        "native": installed.native if installed else None,
        "unavailable": installed.unavailable if installed else None,
        "manual_exe_selected": bool(entry.get("exe")),
        "manual_game_location": bool(entry.get("manual_root")),
        "identity": fields(entry.get("identity"), ("steam_appid", "name", "source")),
        "launcher": list(installed.launcher) if installed and installed.launcher else None,
        "current": snapshot(install),
        "steam": _steam_config(home, appid),
    })
    if install and install.get("engine") == "helixsr":
        facts = helixsr.read_install_log(install)
        report.update({
            "helixsr_files": Path(install.get("helix_file", "")).is_file(),
            "log_verdict": helixsr.verdict(facts),
            "log_facts": facts,
            "log_excerpt": _tail(Path(facts["path"])) if facts.get("path") else [],
        })
    elif install and install.get("engine") == "dll":
        report.update({"manifest": _manifest_check(Path(install.get("target", "")), deadline),
                       "dll_targets": install.get("dll_targets", []), "log_verdict": "unverifiable"})
    elif install and install.get("engine") == "proton":
        report["log_verdict"] = "unverifiable"
    elif install:
        target = Path(install.get("target", ""))
        facts = logread.read(target, since=verification_since(install))
        if fallen := logread.fallback(install, facts):
            facts["fallback"] = fallen
        report.update({
            "manifest": _manifest_check(target, deadline),
            "ini": ini_values(target / "OptiScaler.ini"),
            "log_verdict": logread.verdict(facts),
            "log_facts": facts,
            "log_excerpt": _log_excerpt(target),
        })
        fg_provider = catalog.installed_fg_provider(install)
        if fg_provider == "anr":
            report["anr_log"] = _anr_log(target)
        elif fg_provider == catalog.HELIXSR_FG_ROUTE:
            report["helixsr_fg"] = {"prepared": helixsr_fg.ready(target)}
    return report


def _anr_log(target: Path) -> dict:
    """ANR FG writes its own log per launch beside its provider; the newest is the one support asks for."""
    folder = target / "OptiScaler" / "custom" / catalog.ANR_PROVIDER / "dlssg"
    try:
        logs = sorted(((path.stat().st_mtime, path) for path in folder.glob("nr_fg-*.log")), key=lambda item: item[0])
    except OSError:
        logs = []
    provider = folder / "nvngx_dlssg.dll"
    latest = logs[-1][1] if logs else None
    return {"provider": provider.is_file() and not provider.is_symlink(), "logs": len(logs),
            "newest_at": logs[-1][0] if logs else None, "head": _anr_head(latest) if latest else [],
            "tail": _tail(latest) if latest else [], **logread.anr_activity(latest)}


# ANR's start-up says what it generates for (output size, format, GPU path); its pacing lines soon fill the tail.
_ANR_HEAD = re.compile(r"\] \[(?:info|warn|warning|error)\] (?!step:|pacing:|slow evaluate)")
ANR_HEAD_LINES = 20


def _anr_head(path: Path) -> list[str]:
    lines = _chunk(path, 32 * 1024, head=True)
    return [line[:LINE_CHARS] for line in lines if _ANR_HEAD.search(line) and "DLSS-G provider in" not in line][:ANR_HEAD_LINES]


# Files that load code into a game besides the game itself: whose they are is the first support question.
_LOADER_FILES = ("dxgi.dll", "d3d11.dll", "d3d12.dll", "dinput8.dll", "version.dll", "winmm.dll", "winhttp.dll",
                 "dbghelp.dll", "nvngx.dll", "OptiScaler.dll", "OptiScaler.ini", "ReShade.ini", "ReShade64.dll",
                 "re2_fw_config.txt", "helixsr-install.json", "amd_fidelityfx_dx12.dll")
_LOADER_DIRS = ("reframework", "OptiScaler", "Luma", "D3D12_Optiscaler", "plugins")
# Files that replace Steam's own API layer. Reported as found, never interpreted: support reads them with the
# Steam ownership facts the frontend adds.
_STORE_FILES = ("steam_emu.ini", "steam_settings", "ColdClientLoader.ini", "OnlineFix.ini", "OnlineFix64.dll",
                "cream_api.ini", "SmartSteamEmu.ini", "CODEX.ini", "steam_interfaces.txt")
_REFRAMEWORK_FIELDS = ("pdperf_root_present", "pdperf_version", "xess_root_present", "xess_version",
                      "config_present", "config_readable", "temporal_enabled", "native_resolution", "quality")


def _reframework_inventory(root: Path, target: Path, names: dict) -> dict:
    result = dict.fromkeys(_REFRAMEWORK_FIELDS)
    if not target.is_relative_to(root):
        return result
    relative = target.relative_to(root)
    if any((root / part).is_symlink() for part in (relative, *relative.parents)):
        return result

    def file(name, present):
        entries = [entry for key, entry in names.items() if key.lower() == name.lower()]
        if not entries:
            result[present] = False
            return None
        entry = entries[0]
        if len(entries) != 1 or entry.is_symlink() or not entry.is_file():
            return None
        result[present] = True
        return entry

    for name, present, version_key in (("PDPerfPlugin.dll", "pdperf_root_present", "pdperf_version"),
                                       ("libxess.dll", "xess_root_present", "xess_version")):
        if entry := file(name, present):
            strings = pe.version_strings(str(entry))
            for key in ("FileVersion", "ProductVersion"):
                value = strings.get(key, "")
                if re.fullmatch(r"\d{1,5}(?:\s*[.,]\s*\d{1,5}){1,3}", value):
                    numbers = [int(part) for part in re.split(r"\s*[.,]\s*", value)]
                    if all(number <= 65535 for number in numbers):
                        result[version_key] = numbers
                        break
    config = file("re2_fw_config.txt", "config_present")
    if config is None:
        return result
    result["config_readable"] = False
    try:
        with config.open("rb") as stream:
            if os.fstat(stream.fileno()).st_size > 16 * 1024:
                return result
            raw = stream.read(16 * 1024)
            if os.fstat(stream.fileno()).st_size > len(raw):
                return result
        text = raw.decode("utf-8-sig")
    except (OSError, UnicodeError):
        return result
    result["config_readable"] = True
    allowed = {"TemporalUpscaler_Enabled": "temporal_enabled",
               "TemporalUpscaler_UseNativeResolution": "native_resolution", "TemporalUpscaler_UpscaleQuality": "quality"}
    seen = set()
    for line in text.splitlines():
        key, separator, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not separator or key not in allowed:
            continue
        output = allowed[key]
        if key in seen:
            result[output] = None
            continue
        seen.add(key)
        if output == "quality":
            result[output] = int(value) if value in ("0", "1", "2", "3") else None
        elif value in ("true", "false"):
            result[output] = value == "true"
    return result


def game_files(installed, analysis: dict, owned: list[str]) -> dict:
    """What the game folder holds around its executable: the game's own upscalers and anything injected."""
    root = Path(installed.root)
    target = Path(analysis["target"]) if analysis.get("target") else None
    folders = list(dict.fromkeys(f for f in (target, root) if f is not None))
    result: dict = {"exe": analysis.get("exe"), "apis": list(analysis.get("apis") or [])[:6],
                    "anti_cheat": bool(analysis.get("anti_cheat")), "anti_cheat_kind": analysis.get("anti_cheat_kind"),
                    "foreign_identity": fields(analysis.get("foreign_identity"), ("engine", "variant", "manifest_error")),
                    "inputs": {}, "loaders": [], "store_files": []}
    result["reframework_upscaler"] = dict.fromkeys(_REFRAMEWORK_FIELDS)
    mine = {str(name).lower() for name in owned}
    target_prefix = f"{target.relative_to(root).as_posix()}/" if target and target != root and target.is_relative_to(root) else ""

    def owner(relative_to_root: str) -> str:
        path = relative_to_root.lower()
        candidates = {path, path.removeprefix(target_prefix.lower())} if target_prefix else {path}
        if candidates & mine:
            return "panel"
        if any(name.startswith(candidate.rstrip("/") + "/") for candidate in candidates for name in mine):
            return "panel"
        return "other"

    for kind, paths in (analysis.get("inputs") or {}).items():
        found = []
        for relative in list(paths)[:4]:
            item = {"path": str(relative)[:160], "owner": owner(str(relative))}
            if str(relative).lower().endswith(".dll"):
                strings = pe.version_strings(str(root / relative))
                version = strings.get("FileVersion") or strings.get("ProductVersion")
                if version:
                    item["version"] = version[:40]
            found.append(item)
        result["inputs"][str(kind)[:20]] = found
    for folder in folders:
        try:
            names = {entry.name: entry for entry in folder.iterdir()}
        except OSError:
            continue
        if folder == target:
            result["reframework_upscaler"] = _reframework_inventory(root, target, names)
        for name in _LOADER_FILES + _LOADER_DIRS:
            entry = names.get(name) or next((e for n, e in names.items() if n.lower() == name.lower()), None)
            if entry is None:
                continue
            relative = entry.relative_to(root).as_posix()
            result["loaders"].append({"path": relative[:160], "dir": entry.is_dir(), "owner": owner(relative)})
        for name in _STORE_FILES:
            if any(n.lower() == name.lower() for n in names):
                result["store_files"].append(name)
    # REFramework writes its own folder beside the dinput8.dll (or ReShade64.dll) Panel placed: it comes with Panel's install.
    if any(item["path"].lower().endswith(("dinput8.dll", "reshade64.dll")) and item["owner"] == "panel"
           for item in result["loaders"]):
        for item in result["loaders"]:
            if item["dir"] and item["path"].lower().rsplit("/", 1)[-1] == "reframework":
                item["owner"] = "panel_runtime"
    result["loaders"] = result["loaders"][:24]
    result["store_files"] = sorted(set(result["store_files"]))
    return result


def proton_prefix(home: str, appid: str) -> dict:
    """Prefix format plus the currently installed runtime at its last recorded location."""
    for library in games.library_paths(home):
        compat = library / "steamapps/compatdata" / str(appid)
        try:
            version = (compat / "version").read_text(encoding="utf-8", errors="replace").strip().splitlines()[0][:60]
        except (OSError, IndexError):
            continue
        result = {"present": (compat / "pfx").is_dir(), "last_proton": version}
        if runtime := proton_runtime.from_prefix(compat):
            result["runtime"] = runtime
        return result
    return {"present": False}


def windows_components(record) -> dict | None:
    """The last attempt to install a recipe's Windows components: each way tried, how it ended and the tool's own words."""
    if not isinstance(record, dict):
        return None
    attempts = [{"via": str(item.get("via"))[:40], "result": str(item.get("result"))[:40],
                 **({"detail": str(item["detail"])[:300]} if item.get("detail") else {})}
                for item in record.get("attempts", [])[:8] if isinstance(item, dict)]
    return {"at": record.get("at"), "error": str(record["error"])[:40] if record.get("error") else None, "attempts": attempts,
            **({"game_entry_restored": True} if record.get("game_entry_restored") is True else {}),
            **({"detail": str(record["detail"])[:300]} if record.get("detail") else {}),
            **({"msvcp140": str(record["msvcp140"])[:40]} if record.get("msvcp140") else {})}


_CRASH_MAX_AGE_S = 14 * 24 * 3600
_CRASH_FILE_LIMIT = 256 * 1024
_CRASH_MODULE = re.compile(r"([A-Za-z0-9_.\-]{1,80}\.(?:dll|exe))!", re.I)
_USER_HOME = re.compile(r"(?:[A-Za-z]:)?[\\/](?:home|users)[\\/][^\\/\r\n:<>\"']{1,64}", re.I)
_PATHLIKE = re.compile(r"(?:[A-Za-z]:)?(?:[\\/][^\\/\s\"'<>]+)+[\\/]?")


def _xml_tag(text: str, tag: str) -> str:
    match = re.search(rf"<{tag}>(.*?)</{tag}>", text, re.S)
    return match.group(1).strip() if match else ""


def _entries(folder: Path, limit: int) -> list[Path]:
    try:
        with os.scandir(folder) as found:
            return [Path(entry.path) for _, entry in zip(range(limit), found)]
    except OSError:
        return []


def rockstar_launcher(user: Path | None) -> dict | None:
    """Keep only the last launch milestone. The raw log contains account and launch credentials."""
    if user is None:
        return None
    log = user / "Documents/Rockstar Games/Launcher/launcher.log"
    try:
        if not log.is_file() or log.is_symlink() or not log.resolve().is_relative_to(user.resolve()):
            return None
        with log.open("rb") as stream:
            stat = os.fstat(stream.fileno())
            stream.seek(max(0, stat.st_size - 65536))
            lines = stream.read(65536).splitlines()
    except (OSError, RuntimeError):
        return None
    stages = {
        b"Game launch thread: started": "starting",
        b"Phase One: Setup": "setup",
        b"Phase Two: Launch Executable": "launching",
        b"Phase Three: Find Game Window": "waiting_for_window",
        b"Phase Four: Game Window Active": "window_active",
    }
    for line in reversed(lines):
        if stage := stages.get(line.partition(b"[gamelaunch] ")[2]):
            return {"stage": stage, "modified": stat.st_mtime}
    return {"stage": "unknown", "modified": stat.st_mtime}


def rockstar_crash(user: Path | None) -> dict | None:
    """When the game last crashed and how often. The dump itself holds process memory and is never read."""
    if user is None:
        return None
    reports = user / "AppData/Local/Rockstar Games/Red Dead Redemption 2/CrashLogs/reports"
    stamps = []
    try:
        if not reports.resolve().is_relative_to(user.resolve()):
            return None
    except (OSError, RuntimeError):
        return None
    for dump in _entries(reports, 256):
        try:
            if dump.suffix == ".dmp" and not dump.is_symlink():
                stamps.append(dump.stat().st_mtime)
        except OSError:
            continue
    recent = [stamp for stamp in stamps if time.time() - stamp <= _CRASH_MAX_AGE_S]
    return {"at": round(max(recent)), "recent": len(recent)} if recent else None


def game_crash(home: str, appid: str) -> dict | None:
    """The newest crash Unreal recorded in the game's prefix: when, its message and the modules on top of the stack.

    Unreal shows its crash as a Windows dialog; whether OptiScaler or an FSR DLL sits in that stack is what tells
    a Panel install apart from the game's own fault."""
    newest = None
    for library in games.library_paths(home):
        local = library / "steamapps/compatdata" / str(appid) / "pfx/drive_c/users/steamuser/AppData/Local"
        for project in _entries(local, 64):
            crashes = project / "Saved/Crashes"
            if crashes.is_symlink() or not crashes.is_dir():
                continue
            # Unreal names crash folders by GUID: the newest is found by date, never by name.
            for folder in _entries(crashes, 256):
                context = folder / "CrashContext.runtime-xml"
                try:
                    if context.is_symlink() or not context.is_file():
                        continue
                    stamp = context.stat().st_mtime
                except OSError:
                    continue
                if newest is None or stamp > newest[0]:
                    newest = (stamp, context)
    if newest is None or time.time() - newest[0] > _CRASH_MAX_AGE_S:
        return None
    try:
        with newest[1].open("rb") as stream:
            text = stream.read(_CRASH_FILE_LIMIT).decode("utf-8", "replace")
    except OSError:
        return {"at": round(newest[0]), "readable": False}
    message = _PATHLIKE.sub(lambda m: re.split(r"[\\/]", m.group(0).rstrip("\\/"))[-1],
                            _USER_HOME.sub("", _xml_tag(text, "ErrorMessage")))
    stack = _xml_tag(text, "CallStack") or _xml_tag(text, "PCallStack")
    modules = list(dict.fromkeys(match.group(1) for match in _CRASH_MODULE.finditer(stack)))[:8]
    return {
        "at": round(newest[0]),
        "type": _xml_tag(text, "CrashType")[:40] or None,
        "message": message.splitlines()[0][:200] if message else None,
        "modules": modules,
    }
