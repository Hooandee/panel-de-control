"""Upscaler builds Panel can install, identified by content hash.

A build is the user's "version" choice. Every file it needs is an asset whose
identity is its SHA-256; URLs are interchangeable mirrors, so moving a download
never invalidates an install.
"""

import json
import logging
import re
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath

CATALOG_PATH = Path(__file__).resolve().parents[2] / "shared" / "upscalers" / "catalog.json"


class CatalogError(ValueError):
    pass


def _fields(value, required, optional=()):
    if not isinstance(value, dict) or not set(required) <= value.keys() or value.keys() - set(required) - set(optional):
        raise CatalogError("invalid_fields")
    return value


def _unique_keys(pairs):
    if len({key for key, _ in pairs}) != len(pairs):
        raise CatalogError("duplicate_key")
    return dict(pairs)


def _read(path: Path = CATALOG_PATH) -> dict:
    """The neutral build catalog the Windows app reads too, straight from the same JSON file."""
    raw = _fields(json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys),
                  ("schema_version", "archives", "gpu_groups", "preferred", "quality_ratios", "easy_modes", "sharpness",
                   "proxies", "base_ini", "ffx_loader", "anr", "tracks", "assets", "builds"), ("notes",))
    if type(raw["schema_version"]) is not int or raw["schema_version"] != 1:
        raise CatalogError("unsupported_schema")
    return raw


_ARCHIVE_ROLES = ("optiscaler", "optiscaler_signed", "optiscaler_beta", "lsfg", "helixsr", "optipatcher")
_UNREADABLE = (OSError, ValueError, KeyError, TypeError)
# Set when the catalog could not be read: the rest of the plugin keeps working and Escaladores reports it unavailable.
ERROR: str | None = None


def _unavailable(error: Exception) -> None:
    global ERROR
    ERROR = str(error) or type(error).__name__
    logging.getLogger(__name__).error("Upscaler catalog unavailable (%s: %s): Escaladores is off", type(error).__name__, ERROR)


try:
    _RAW = _read()
    _ARCHIVES = _fields(_RAW["archives"], _ARCHIVE_ROLES)
except _UNREADABLE as _error:
    _unavailable(_error)
    _RAW = None
    _ARCHIVES = dict.fromkeys(_ARCHIVE_ROLES, "")
OPTISCALER_ARCHIVE = _ARCHIVES["optiscaler"]
OPTISCALER_SIGNED = _ARCHIVES["optiscaler_signed"]
OPTISCALER_BETA = _ARCHIVES["optiscaler_beta"]
LSFG_ARCHIVE = _ARCHIVES["lsfg"]
HELIXSR_ARCHIVE = _ARCHIVES["helixsr"]
OPTIPATCHER = _ARCHIVES["optipatcher"]


@dataclass(frozen=True)
class Asset:
    id: str
    filename: str
    sha256: str
    size: int
    urls: tuple[str, ...]
    archive: bool = False
    member: str | None = None
    generation: int = 9
    # The shipped binary carries a valid Authenticode signature.
    signed: bool = False


@dataclass(frozen=True)
class Track:
    repo: str
    name: str
    prerelease: bool = False
    cache_key: str | None = None


@dataclass(frozen=True)
class Build:
    id: str
    family: str
    version: str
    gpus: tuple[str, ...]
    image: int
    cost: int
    assets: tuple[str, ...] = ()
    replace: dict[str, str] = field(default_factory=dict)
    ini: dict[str, str] = field(default_factory=dict)
    injector: str | None = None
    available: bool = True
    archive: str = OPTISCALER_ARCHIVE
    channel: str = "stable"
    extra_dir: str = ""
    # (model id, INI overrides); the first one is the default.
    models: tuple[tuple[str, dict[str, str]], ...] = ()
    # "helixsr" builds go through HelixSR's own bridge; `way` is its route (only the FSR drop-in).
    engine: str = "optiscaler"
    way: str = ""
    legacy_replace: dict[str, str] = field(default_factory=dict)
    # Assets one platform needs on top (Windows has no Python for HelixSR's bridge); Linux never reads them.
    platform_assets: dict[str, tuple[str, ...]] = field(default_factory=dict)


def _check(condition: bool, reason: str) -> None:
    if not condition:
        raise CatalogError(reason)


def _text(value) -> str:
    _check(isinstance(value, str) and bool(value), "invalid_text")
    return value


def _strings(value) -> tuple[str, ...]:
    _check(isinstance(value, list) and all(isinstance(item, str) and item for item in value), "invalid_list")
    return tuple(value)


def _mapping(value, kinds=(str,)) -> dict:
    _check(isinstance(value, dict) and all(isinstance(item, kinds) and type(item) is not bool for item in value.values()), "invalid_mapping")
    return dict(value)


def _asset(item) -> Asset:
    item = _fields(item, ("id", "filename", "sha256", "size", "urls"), ("archive", "member", "generation", "signed", "note"))
    _check(type(item["size"]) is int and item["size"] > 0 and type(item.get("generation", 9)) is int, "invalid_asset")
    _check(type(item.get("archive", False)) is bool and type(item.get("signed", False)) is bool
           and isinstance(item.get("member", ""), str), "invalid_asset")
    _check(isinstance(item["sha256"], str) and len(item["sha256"]) == 64 and set(item["sha256"]) <= set("0123456789abcdef"), "invalid_sha256")
    return Asset(_text(item["id"]), _text(item["filename"]), item["sha256"], item["size"], _strings(item["urls"]),
                 item.get("archive", False), item.get("member"), item.get("generation", 9), item.get("signed", False))


def _build(item) -> Build:
    item = _fields(item, ("id", "family", "version", "engine", "gpus", "image", "cost", "archive"),
                   ("way", "channel", "available", "extra_dir", "assets", "injector", "replace", "legacy_replace",
                    "ini", "models", "note", "platform_assets"))
    _check(type(item["image"]) is int and type(item["cost"]) is int and type(item.get("available", True)) is bool, "invalid_build")
    _check(all(isinstance(item.get(key, ""), str) for key in ("channel", "extra_dir", "way"))
           and isinstance(item.get("injector", ""), str), "invalid_build")
    models = item.get("models", [])
    _check(isinstance(models, list), "invalid_models")
    platform_assets = item.get("platform_assets", {})
    _check(isinstance(platform_assets, dict), "invalid_mapping")
    return Build(
        _text(item["id"]), _text(item["family"]), _text(item["version"]), _strings(item["gpus"]), item["image"], item["cost"],
        assets=_strings(item.get("assets", [])), replace=_mapping(item.get("replace", {})), ini=_mapping(item.get("ini", {})),
        injector=item.get("injector"), available=item.get("available", True), archive=_text(item["archive"]),
        channel=item.get("channel", "stable"), extra_dir=item.get("extra_dir", ""),
        models=tuple((_text(model["id"]), _mapping(model["ini"])) for model in (_fields(m, ("id", "ini")) for m in models)),
        engine=_text(item["engine"]), way=item.get("way", ""), legacy_replace=_mapping(item.get("legacy_replace", {})),
        platform_assets={str(name): _strings(ids) for name, ids in platform_assets.items()},
    )


def _track(item) -> Track:
    item = _fields(item, ("repo", "name"), ("prerelease", "cache_key"))
    _check(isinstance(item["repo"], str) and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", item["repo"]) is not None
           and type(item.get("prerelease", False)) is bool, "invalid_track")
    cache_key = _text(item["cache_key"]) if "cache_key" in item else None
    try:
        re.compile(_text(item["name"]))
    except re.error:
        raise CatalogError("invalid_track") from None
    return Track(item["repo"], item["name"], item.get("prerelease", False), cache_key)


def _parse(raw: dict) -> dict:
    groups = _fields(raw["gpu_groups"], ("amd", "every"))
    archives = _fields(raw["archives"], _ARCHIVE_ROLES)
    _check(all(isinstance(value, str) and value for value in archives.values()), "invalid_archives")
    assets = {asset.id: asset for asset in map(_asset, raw["assets"])}
    builds = {build.id: build for build in map(_build, raw["builds"])}
    _check(len(assets) == len(raw["assets"]) and len(builds) == len(raw["builds"]), "duplicate_id")
    for build in builds.values():
        referenced = (*build.assets, *build.replace.values(), *build.legacy_replace.values(), build.archive,
                      *((build.injector,) if build.injector else ()),
                      *(asset_id for ids in build.platform_assets.values() for asset_id in ids))
        _check(all(asset_id in assets for asset_id in referenced), "missing_asset")
    _check(set(archives.values()) <= assets.keys(), "missing_asset")
    preferred = _mapping(raw["preferred"])
    _check(set(preferred.values()) <= builds.keys(), "missing_build")
    _check(isinstance(raw["ffx_loader"], str) and raw["ffx_loader"], "invalid_ffx_loader")
    anr = _fields(raw["anr"], ("asset", "provider", "builds"))
    anr_builds = _mapping(anr["builds"])
    _check(_text(anr["asset"]) in assets and set(anr_builds.values()) <= builds.keys(), "missing_anr")
    _check(isinstance(raw["tracks"], dict), "invalid_track")
    tracks = {asset_id: _track(item) for asset_id, item in raw["tracks"].items()}
    return {
        "tracks": tracks, "amd": _strings(groups["amd"]), "every_gpu": _strings(groups["every"]),
        "assets": assets, "builds": builds, "preferred": preferred,
        "quality_ratios": _mapping(raw["quality_ratios"], (int, float)), "easy_modes": _mapping(raw["easy_modes"]),
        "sharpness": _mapping(raw["sharpness"], (int, float, type(None))), "proxies": _strings(raw["proxies"]),
        "base_ini": _mapping(raw["base_ini"]), "ffx_loader": raw["ffx_loader"],
        "anr_fg": anr["asset"], "anr_provider": _text(anr["provider"]), "anr_builds": anr_builds,
    }


_EMPTY = {
    "tracks": {}, "amd": (), "every_gpu": (), "assets": {}, "builds": {}, "preferred": {}, "quality_ratios": {},
    "easy_modes": {}, "sharpness": {}, "proxies": (), "base_ini": {}, "ffx_loader": "", "anr_fg": "",
    "anr_provider": "", "anr_builds": {},
}
_DATA = _EMPTY
if _RAW is not None:
    try:
        _DATA = _parse(_RAW)
    except _UNREADABLE as _error:
        _unavailable(_error)
ASSETS: dict[str, Asset] = _DATA["assets"]
TRACKS: dict[str, Track] = _DATA["tracks"]
AMD = _DATA["amd"]
EVERY_GPU = _DATA["every_gpu"]
BUILDS: dict[str, Build] = _DATA["builds"]
PREFERRED = _DATA["preferred"]
QUALITY_RATIOS = _DATA["quality_ratios"]
EASY_MODES = _DATA["easy_modes"]
SHARPNESS = _DATA["sharpness"]
PROXIES = _DATA["proxies"]
BASE_INI = _DATA["base_ini"]
FFX_LOADER = _DATA["ffx_loader"]
ANR_FG = _DATA["anr_fg"]
# OptiScaler 10 loads an nvngx_dlssg replacement from `custom/<name>/dlssg/`; ANR FG takes the game's DLSS-FG calls.
ANR_PROVIDER = _DATA["anr_provider"]
HELIXSR_FG_ROUTE = "helixsr-fg"
HELIXSR_FG_PROVIDER = "HelixSR-FG"
FG_ADDONS = {"anr": ANR_PROVIDER, HELIXSR_FG_ROUTE: HELIXSR_FG_PROVIDER}
# ANR FG needs OptiScaler 10; on these GPUs Panel pairs it with FSR 4.1.2 on OptiScaler 10.
ANR_BUILDS = _DATA["anr_builds"]


def anr_capable(build: Build | None, gpu: str) -> bool:
    return bool(build and build.engine == "optiscaler" and build.available and gpu in ANR_BUILDS
                and gpu in build.gpus and ASSETS[build.archive].generation >= 10)


def anr_build(gpu: str) -> str | None:
    """The build ANR FG goes in with when the game isn't already on OptiScaler 10."""
    name = ANR_BUILDS.get(gpu)
    return name if anr_capable(BUILDS.get(str(name)), gpu) else None


def installed_fg_provider(install: dict) -> str | None:
    route = install.get("fg_provider")
    return route if isinstance(route, str) and route in FG_ADDONS else "anr" if install.get("anr") else None


def has_luma_dependency(recipe) -> bool:
    return any(dep.startswith("luma-") for dep in getattr(recipe, "dependencies", ()))


_FSR411_PROVIDER = "amdxcffx64-4.1.1"
OPTISCALER_RELEASES = ("recommended", "stable", "nightly")


def for_game(build: Build, inputs: dict, gpu: str, recipe=None, *, require_signed: bool = False) -> Build:
    """The build as this game needs it. OptiScaler 0.9 never sees FSR calls made through the FidelityFX SDK 2
    loader (Witcher 3 kept its own FSR 3.1 on an MSI Claw), so XeSS, and FSR 3.1 away from AMD, move to 10 there."""
    if require_signed or signed_only(recipe):
        return _signed_build(build, True)
    if build.id == "fsr-4.1.1" and has_luma_dependency(recipe):
        return replace(build, archive=OPTISCALER_BETA, version="4.1.1", extra_dir="OptiScaler",
                       assets=(*build.assets, _FSR411_PROVIDER), ini={
            "Upscalers.Dx12Upscaler": "ffx", "Upscalers.Dx11Upscaler": "ffx_12",
            "Upscalers.VulkanUpscaler": "ffx_12", "FSR.Fsr4GpuSupport": "2", "FSR.UpscalerIndex": "1",
        })
    if build.archive != OPTISCALER_ARCHIVE or not (build.id == "xess" or (build.id == "fsr-3.1" and gpu not in AMD)):
        return build
    if not any(PurePosixPath(str(path)).name.lower() == FFX_LOADER for path in inputs.get("fsr31", ())):
        return build
    # The loader only hands the game's FSR to OptiScaler when OptiScaler offers an FSR 4 model it prefers; with
    # `auto` on a GPU without FSR 4 nothing is offered and the game's FSR 3.1 runs untouched (MSI Claw, Witcher 3).
    ini = {key: value for key, value in build.ini.items() if key != "FSR.Fsr4Update"}
    if ini.get("Upscalers.VulkanUpscaler") == "fsr31":
        ini["Upscalers.VulkanUpscaler"] = "ffx"
    return replace(build, archive=OPTISCALER_BETA, extra_dir="OptiScaler", ini={**ini, "FSR.Fsr4GpuSupport": "4"})


def for_install(build: Build, inputs: dict, gpu: str, recipe=None, *, require_signed: bool = False,
                optiscaler_release: str = "recommended") -> Build:
    if build.engine != "optiscaler":
        return build
    if require_signed or signed_only(recipe):
        if ASSETS[build.archive].generation >= 10 or (build.id == "fsr-4.1.1" and has_luma_dependency(recipe)):
            raise CatalogError("optiscaler_release_unsupported")
        return for_game(build, inputs, gpu, recipe, require_signed=True)
    effective = for_game(build, inputs, gpu, recipe)
    generation = ASSETS[effective.archive].generation
    if optiscaler_release == "stable" and generation >= 10:
        raise CatalogError("optiscaler_release_unsupported")
    if optiscaler_release != "nightly":
        return effective
    return replace(effective, archive=OPTISCALER_BETA, extra_dir="OptiScaler", ini=_nightly_ini(effective, gpu))


def _nightly_ini(build: Build, gpu: str) -> dict[str, str]:
    values = {key: value for key, value in build.ini.items()
              if key not in ("FSR.Fsr4Update", "FSR.Fsr4ForceEnableInt8")}
    for name in ("Dx11Upscaler", "Dx12Upscaler", "VulkanUpscaler"):
        key = f"Upscalers.{name}"
        if values.get(key) == "fsr31_12":
            values[key] = "ffx_12"
        elif name != "Dx11Upscaler" and values.get(key) == "fsr31":
            values[key] = "ffx"
    if build.id == "fsr-3.1" and "FSR.Fsr4GpuSupport" not in values:
        values["FSR.UpscalerIndex"] = "1"
    elif build.id in ("fsr-4.1.1", "fsr-4.0.2c"):
        values["FSR.UpscalerIndex"] = "0"
        if build.id == "fsr-4.1.1" and gpu == "rdna4":
            values.pop("FSR.Fsr4GpuSupport", None)
        else:
            values["FSR.Fsr4GpuSupport"] = "2"
    return values


def native_vulkan_selector(build: Build, api: str | None, gpu: str, require_signed: bool) -> str | None:
    if api != "vulkan" or require_signed or gpu not in AMD or gpu not in build.gpus:
        return None
    if build.id == "fsr-4.1.1" and build.archive == OPTISCALER_ARCHIVE:
        return "fsr31"
    if build.archive == OPTISCALER_BETA and (build.id == "fsr-4.1.2-beta"
                                           or (build.id == "fsr-4.1.1" and build.version == "4.1.2")):
        return "ffx"
    return None


def _signed_build(build: Build, required: bool) -> Build:
    if not required or build.archive != OPTISCALER_ARCHIVE:
        return build
    if build.id == "fsr-4.1.1":
        return replace(build, archive=OPTISCALER_SIGNED, version="4.1.1", assets=(*build.assets, _FSR411_PROVIDER))
    return replace(build, archive=OPTISCALER_SIGNED)


def configured_version(install: dict) -> str | None:
    build = BUILDS.get(str(install.get("build")))
    if build is None:
        return None
    archive = install.get("archive")
    if build.id != "fsr-4.1.1" or (archive and archive not in (OPTISCALER_SIGNED, OPTISCALER_BETA)):
        return build.version
    if archive == OPTISCALER_BETA:
        nightly_requested = (install.get("options") or {}).get("optiscaler_release") == "nightly"
        if nightly_requested and not any(item.get("id") == _FSR411_PROVIDER
                                         for item in (install.get("components") or ()) if isinstance(item, dict)):
            return build.version
        return "4.1.1"
    # Older receipts keep the 0.9.4 id even when the release resolver installed a newer archive.
    component = next((item for item in (install.get("components") or ()) if isinstance(item, dict) and item.get("id") == archive), {})
    tag = re.match(r"v?0\.9\.([0-9]+)(?:\D|$)", str(component.get("version") or ""))
    return build.version if tag and int(tag[1]) >= 5 else _signed_build(build, True).version


def signed_only(recipe) -> bool:
    return bool(getattr(recipe, "signed_only", False))


# What Panel measured in the files it unpacked, keyed by sha256 and asset id (several assets are members of one archive):
# the declared Asset.signed only stands in until then.
MEASURED: dict[str, dict] = {}


def signature_key(sha256: str, asset_id: str) -> str:
    return f"{sha256}:{asset_id}"


def record_signature(asset_id: str, sha256: str, signed: bool) -> None:
    key = signature_key(sha256, asset_id)
    MEASURED.pop(key, None)
    MEASURED[key] = {"id": asset_id, "signed": bool(signed)}


def asset_signed(asset: Asset) -> bool:
    measured = MEASURED.get(signature_key(asset.sha256, asset.id))
    return asset.signed if measured is None else measured["signed"]


def build_signed(build: Build) -> bool:
    """Whether every binary the build writes into the game is signed: engines that write nothing qualify."""
    if build.engine == "proton":
        return True
    if build.engine != "optiscaler":
        return False
    ids = [build.archive, *build.assets, *build.replace.values()]
    if build.injector:
        ids.append(build.injector)
    return all(asset_signed(ASSETS[asset_id]) for asset_id in ids)


def preferred_build(gpu: str, recipe=None, device: str = "", *, require_signed: bool = False, prefer_signed: bool = False,
                    failed=frozenset()) -> str:
    """The build to recommend: a recipe's pick, else the GPU's default; signed ones when the game's protection asks
    for them (or merely likes them), and never one that already closed this game early."""
    required = require_signed or signed_only(recipe)

    def signed(build) -> bool:
        return build_signed(_signed_build(build, required))

    def usable(build) -> bool:
        return bool(build and build.available and build.id not in failed
                    and build_supported(build, gpu, device, recipe, require_signed=required) and (not required or signed(build)))

    default = PREFERRED.get(gpu, "fsr-3.1")
    ordered = [BUILDS.get(getattr(recipe, "recommended_build", None)), BUILDS.get(default)]
    chosen = [build for build in ordered if usable(build)]
    pool = [build for build in BUILDS.values() if build.engine == "optiscaler" and usable(build)]

    family = getattr(BUILDS.get(default), "family", "")

    def best(builds):
        return max(builds, key=lambda b: (required and signed(b), b.family == family, b.image, -b.cost)).id

    if prefer_signed and chosen:
        top = chosen[0]
        peers = [b for b in (*chosen, *pool) if b.family == top.family and b.image == top.image and signed(b)]
        if peers and not signed(top):
            return best(peers)
    if chosen:
        return chosen[0].id
    if (required or failed) and pool:
        return best(pool)
    return "" if required else default


_DGPU_CYBOMAN = frozenset({"fsr-4.1.2-lite-dgpu-dll", "fsr-4.1.2-lite-dgpu-lossy-dll"})


_SIGNED_ONLY_GPUS = {"fsr-4.1.1": ("rdna2",)}


def build_supported(build: Build, gpu: str, device: str = "", recipe=None, *, require_signed: bool = False) -> bool:
    if (require_signed or signed_only(recipe)) and gpu in _SIGNED_ONLY_GPUS.get(build.id, ()):
        return True
    if build.id in _DGPU_CYBOMAN:
        return gpu == "rdna3" and device == "steam_machine"
    if build.id == "fsr-4.1.2-lite-igpu-dll":
        return gpu == "rdna3" and device in ("rog_ally", "rog_ally_x", "legion_go", "legion_go_s")
    if build.id == "fsr-4.1.2-dll" and device in ("steam_deck_lcd", "steam_deck_oled"):
        return False
    return gpu in build.gpus


def build_assets(build: Build) -> list[Asset]:
    if build.engine == "dll":
        return [ASSETS[asset_id] for asset_id in dict.fromkeys((*build.assets, *build.replace.values(), *build.legacy_replace.values()))]
    if build.engine == "helixsr":
        return [ASSETS[build.archive]]
    if build.engine == "proton":
        return []
    ids = [build.archive, *build.assets, *build.replace.values()]
    if build.injector:
        ids.append(build.injector)
    return [ASSETS[asset_id] for asset_id in dict.fromkeys(ids)]


def model_overrides(build: Build | None, model: str | None) -> dict[str, str]:
    if not build or not build.models:
        return {}
    return dict(next((ini for name, ini in build.models if name == model), build.models[0][1]))


# AMD's FP8 SDK providers ship their own FSR 3.1.6 and use it when the GPU can't run FP8 FSR 4 (seen on the Ally).
_FP8_SDK = frozenset({"fsr-4.1.2-dll", "fsr-4.1.1-dll"})


def may_fallback(build: Build, gpu: str) -> str | None:
    return "3.1.6" if build.id in _FP8_SDK and gpu != "rdna4" else None


def describe(gpu: str, device: str = "", recipe=None, *, require_signed: bool = False) -> list[dict]:
    required = require_signed or signed_only(recipe)
    return [
        {
            "id": build.id,
            "family": build.family,
            "version": effective.version,
            "image": build.image,
            "cost": build.cost,
            "available": build.available,
            "channel": build.channel,
            "supported": build_supported(build, gpu, device, recipe, require_signed=require_signed),
            "download_bytes": sum({asset.sha256: asset.size for asset in build_assets(effective)}.values()) if build.available else 0,
            "models": [model for model, _ in build.models],
            "dll_names": list(build.replace) if build.engine == "dll" else [],
            "dll_legacy_names": list(build.legacy_replace) if build.engine == "dll" else [],
            "engine": build.engine,
            "way": build.way or None,
            "may_fallback": may_fallback(build, gpu),
            "anr": anr_capable(build, gpu),
        }
        for build in BUILDS.values()
        for effective in (for_game(build, {}, gpu, recipe, require_signed=required),)
    ]


def fg_routes(gpu: str, inputs: dict, apis: list | tuple = (), streamline: int | None = None, generation: int = 9) -> dict:
    """Every frame generation path this game, GPU and OptiScaler generation can take.

    The OptiScaler wiki ranks DLSSG via Streamline first, then the game's FSR/Xe FG, then OptiFG.
    0.9 only reads DLSSG through Streamline 2+, so Streamline 1 games go through Nukem's there;
    v10 hooks Streamline 1 itself. OptiFG and XeFG are DX12 only.
    """
    output = "xefg" if gpu == "intel" else "fsrfg"
    dx12 = not apis or "d3d12" in apis
    candidates = []
    if "dlssg" in inputs:
        if generation >= 10:
            candidates.append({"input": "dlssg", "output": output, "follows_game": (streamline or 0) >= 2})
        elif (streamline or 0) >= 2:
            candidates.append({"input": "dlssg", "output": output, "follows_game": False})
        else:
            candidates.append({"input": "nukems", "output": "nukems", "follows_game": False})
    native = []
    if "fsrfg" in inputs and dx12:
        native.append({"input": "fsrfg", "output": output, "follows_game": False})
    if "xefg" in inputs and dx12 and generation >= 10:
        native.insert(0 if gpu == "intel" else len(native), {"input": "xefg", "output": output, "follows_game": False})
    # Off NVIDIA, DLSSG only appears through spoofing the game may refuse (Witcher 3 resets DLSSGMode);
    # the game's own FSR/Xe generator needs no spoofing.
    candidates = native + candidates if gpu != "nvidia" else candidates + native
    game = candidates[0] if candidates else None
    if game and output == "xefg" and not dx12:
        game = {**game, "output": "fsrfg"}
    routes = {}
    if game:
        routes["game"] = {**game, "source": "game", "experimental": False}
    if dx12:
        routes["optiscaler"] = {"input": "upscaler", "output": output, "follows_game": False,
                                "source": "optiscaler", "experimental": True}
    # Offered whatever the build: choosing it moves the game to OptiScaler 10 (`anr_build`).
    if "dlssg" in inputs and dx12 and anr_build(gpu):
        for name, provider in FG_ADDONS.items():
            routes[name] = {"input": "nvngxfg", "output": "auto", "follows_game": True, "source": name,
                            "experimental": True, "provider": provider}
    return routes


def fg_plan(gpu: str, inputs: dict, recipe_fg: dict | None = None, generation: int = 9,
            apis: list | tuple = (), streamline: int | None = None, route: str | None = None) -> dict | None:
    routes = fg_routes(gpu, inputs, apis, streamline, generation)
    if recipe_fg and generation == 9:
        routes["game"] = {"input": recipe_fg["input"], "output": recipe_fg.get("output", "fsrfg"),
                          "follows_game": False, "source": "game", "experimental": False}
    if not routes:
        return None
    name = route if route in routes else ("game" if "game" in routes else "optiscaler")
    return {**routes[name], "route": name, "routes": routes}


def fg_route_plan(plan: dict | None, route: str | None) -> dict | None:
    """The stored plan switched to another of its routes, without re-scanning the game."""
    if not plan or route not in (plan.get("routes") or {}):
        return plan
    return {**plan["routes"][route], "route": route, "routes": plan["routes"]}


def fg_overrides(plan: dict | None, enabled: bool, anr_files: bool = False,
                 multiplier: int | None = None) -> dict[str, str]:
    provider = plan.get("provider") if enabled and plan else None
    # Only where ANR is or was: leaving it hands DLSSG back to OptiScaler's default. ANR draws the HUD over the
    # HUD-less colour itself, so OptiScaler must not strip it.
    replacement = ({"FrameGen.FGNvngxReplacement": provider or "auto",
                    "FrameGen.DisableHudless": "false" if provider and provider != HELIXSR_FG_PROVIDER else "auto"} if provider or anr_files else {})
    if not enabled or not plan:
        return {"FrameGen.Enabled": "false", "FrameGen.FGInput": "nofg", "FrameGen.FGOutput": "nofg", **replacement}
    enabled = "auto" if plan.get("follows_game") else "true"
    overrides = {"FrameGen.Enabled": enabled, "FrameGen.FGInput": plan["input"], "FrameGen.FGOutput": plan["output"],
                 **replacement}
    if multiplier is not None and plan["output"] == "xefg":
        key = "XeFG.OverrideInterpolationCount" if plan["input"] == "xefg" else "XeFG.InterpolationCount"
        overrides[key] = str(multiplier - 1)
    if plan["input"] == "upscaler":
        overrides["OptiFG.HUDFix"] = "true"
    return overrides
