"""What OptiScaler actually did, read from the log it writes beside the game.

OptiScaler has no IPC; its log is the only evidence Panel accepts before calling
an install active.
"""

import re
from datetime import datetime, timedelta
from pathlib import Path

LOG_NAME = "OptiScaler.log"
MAX_BYTES = 4 * 1024 * 1024
HEAD_BYTES = 1024 * 1024


_GTA_EVENTS = re.compile(rb" *(DLSS-IV build )|( *host: FSR (?:dispatch failed|provider in use:))|"
                         rb"( *host: FSR context ready:)|( *resolve (?:on|off))|( *health at frame )")
_DITTO_EVENTS = re.compile(rb"[\d:.]+ (?:(DittoSR [\d.]+ loaded from )|(DittoSR ran )|(dispatch ))")
_cursors = {}


def _log_chunk(stream, stat, header, key):
    """Resume only if the file and bytes before the cursor still match."""
    identity = (stat.st_dev, stat.st_ino, header[:256])
    start, previous = 0, None
    cursor = _cursors.get(key)
    if cursor and cursor[0] == identity and cursor[1] <= stat.st_size:
        _, position, anchor, modified, saved = cursor
        stream.seek(position - len(anchor))
        if (position < stat.st_size or modified == stat.st_mtime_ns) and stream.read(len(anchor)) == anchor:
            start, previous = position, saved
    stream.seek(start)
    remaining = stat.st_size - start
    data = stream.read(min(remaining, 2 * (HEAD_BYTES + MAX_BYTES)))
    end = data.rfind(b"\n") + 1
    checkpoint = identity, start + end, data[max(0, end - 128):end], stat.st_mtime_ns
    return previous, data[:end], checkpoint, len(data) == remaining


def _provider_log(path, pattern, since):
    """Keep the last event of each kind in order. A skipped restart or 'resolve off' invalidates later frames."""
    stat = path.stat()
    if stat.st_mtime < since:
        return ""
    with path.open("rb") as stream:
        if stat.st_size <= HEAD_BYTES:
            return stream.read(stat.st_size).decode("utf-8", "replace")
        header = stream.read(256)
        if pattern is _GTA_EVENTS and not header.startswith(b"DLSS-IV build "):
            return ""
        previous, data, checkpoint, current = _log_chunk(stream, stat, header, pattern)
        # A final stop/error may be visible before its newline. Re-read it on the next poll.
        stream.seek(checkpoint[1])
        tail = stream.read(min(4096, stat.st_size - checkpoint[1])) if current else b""
    events = dict(previous or {})
    for line in data.splitlines():
        if match := pattern.match(line):
            if pattern is _GTA_EVENTS and line.startswith(b"DLSS-IV build "):
                events.clear()
            events.pop(match.lastindex, None)
            events[match.lastindex] = line[:4096]
    if data:
        _cursors[pattern] = (*checkpoint, events)
    return b"\n".join((*events.values(), tail)).decode("utf-8", "replace") if current else ""


def sparking_live(root: Path, since: float) -> dict | None:
    path = root / "SparkingZERO/Binaries/Win64/Upscaler/Upscaler.log"
    try:
        if path.resolve() != path or not path.is_file() or path.stat().st_mtime < since:
            return None
        with path.open("rb") as stream:
            data = stream.read(HEAD_BYTES + 1)
    except OSError:
        return None
    if len(data) > HEAD_BYTES:
        return None
    context = fg = None
    for line in data.decode("utf-8", "replace").splitlines():
        if "fsr: Created FSR " in line:
            context = re.search(r"fsr: Created FSR (\d+\.\d+\.\d+) context for (\d{1,5})x(\d{1,5}) -> (\d{1,5})x(\d{1,5})", line)
        elif "fsr: Destroy" in line or "fsr: Failed" in line:
            context = None
        elif "ffxfg: frame generation " in line or "ffxfg: Destroy" in line:
            fg = line.endswith("frame generation on")
    if context:
        w, h, out_w, out_h = map(int, context.groups()[1:])
        if 0 < w < out_w <= 32768 and 0 < h < out_h <= 32768:
            return {"result": "active", "resolution": {"render": [w, h], "output": [out_w, out_h]},
                    "provider_name": "FSR", "provider_family": "fsr", "provider_source": "dbsz_log",
                    "provider_version": context[1], "provider_confidence": "log_provider", "fg": fg, "fg_toggle": False}
    return None


def dlss_iv_live(root: Path, since: float) -> dict | None:
    """DLSS-IV runs its own FFX host. The version list and warm-up precede real scene injections."""
    path = root / "GTAIV/DLSS-IV.log"
    try:
        if path.parent.is_symlink() or path.is_symlink() or not path.is_file():
            return None
        data = _provider_log(path, _GTA_EVENTS, since)
    except OSError:
        return None
    if not data.startswith("DLSS-IV build "):
        return None
    version = resolution = None
    resolving = healthy = False
    for raw in data.splitlines():
        line = raw.strip()
        if line.startswith(("DLSS-IV build ", "host: FSR dispatch failed", "host: FSR provider in use:")):
            match = re.match(r'host: FSR provider in use: "(\d+\.\d+\.\d+)"', line)
            version = match[1] if match else None
            resolution = None
            resolving = healthy = False
        elif line.startswith("host: FSR context ready:"):
            sizes = re.match(r"host: FSR context ready: (\d{1,5})x(\d{1,5}) -> (\d{1,5})x(\d{1,5}),", line)
            resolution = None
            resolving = healthy = False
            if version and sizes:
                w, h, out_w, out_h = map(int, sizes.groups())
                if 0 < w < out_w <= 32768 and 0 < h < out_h <= 32768:
                    resolution = {"render": [w, h], "output": [out_w, out_h]}
        elif line in ("resolve on", "resolve off"):
            resolving = line == "resolve on"
            healthy = False
        elif line.startswith("health at frame "):
            healthy = resolving and bool(re.search(r", [1-9]\d* this period(?:, no faults|; depth missing on [1-4] frames? \(expected before the depth path is chosen\))$", line))
    if healthy and resolution:
        return {"result": "active", "resolution": resolution, "provider_name": "FSR", "provider_family": "fsr",
                "provider_version": version, "provider_source": "dlss_iv_log", "provider_confidence": "log_provider",
                "fg_toggle": False}
    return None

_FACTS = (
    ("version", re.compile(r"OptiScaler\s+v?(\d+\.\d+[\w.\-]*)")),
    ("proxy", re.compile(r"OptiScaler working as ([A-Za-z0-9_]+\.(?:dll|asi))", re.I)),
    ("gpu", re.compile(r"Adapter Desc:\s*(.+)")),
    ("upscaler", re.compile(r"Creating new (.+?) upscaler")),
    ("upscaler", re.compile(r"Creating (.+?) upscaler feature")),
    # XeSS D3D11 also calls NGX internally: this names the backend, not the game's input.
    ("d3d11_upscaler", re.compile(r"NVSDK_NGX_D3D11_CreateFeature Creating new (.+?)(?: w/Dx1[12])? feature")),
    # CreateDLSSContext is also an internal helper for XeSS and FSR, so only identify their API entry points.
    ("xess_input", re.compile(r"(?:^|\]\s+)hk_xess(?:D3D11|D3D12|VK)Execute\s*$")),
    ("fsr_input", re.compile(r"\bffxFsr([23])ContextCreate_(?:Dx11|Dx12|Vk) context created:")),
    ("ffx_input", re.compile(r"\bffxCreateContext_Dx12 context created(?:: ([0-9A-Fa-f]+)\b)?")),
    ("fsr_upscaler_index", re.compile(r"\[I\] FSR\.UpscalerIndex: (\w+)$")),
    ("dx12_upscaler", re.compile(r"\[I\] Upscalers\.Dx12Upscaler: (\w+)$")),
    ("fg_state", re.compile(r"D3D12_Configure Enabled: (true|false), result|SetEnabled: (true|false), result")),
    ("fg_input", re.compile(r"FrameGen\.FGInput: (\w+)")),
    # The game's XeFG stays its own when OptiScaler cannot take over its library: no log line, no End key.
    ("fg_blind", re.compile(r"XeFG passthrough: (false)\s*$")),
    ("fg_context", re.compile(r"(FSRFG_Dx12::CreateContext D3D12_CreateContext result: 0|XeFG context created)")),
    ("xefg_max_interpolations", re.compile(r"XeFG_Dx12::CreateSwapchain1Internal Max supported interpolations: ([0-8])\b")),
    ("xefg_selected_interpolations", re.compile(r"XeFG_Dx12::Dispatch Interpolation count changed -?\d+ -> ([0-8])\b")),
    ("upscaler_ready", re.compile(r"init successful for (.+?), upscaler changed")),
    ("fg", re.compile(r"(D3D12_Configure Enabled: true, result: (?:0\b|FFX_API_RETURN_OK)|SetEnabled: true, result: \w*SUCCESS|Nukem.{0,40}(?:initialized|loaded))", re.I)),
    ("fsr4_model", re.compile(r"Upscaler support - fsr4: ([a-z0-9 ]+?)(?: \(forced\))?,")),
    ("initial_resolution", re.compile(r"Render Resolution:\s*(\d{2,5})x(\d{2,5}),\s*Display Resolution\s*(\d{2,5})x(\d{2,5})")),
)
# The driver query lists a candidate. Only the successful result inside OptiScaler's own FFX creation selects it.
_DRIVER_DX12_VERSION = re.compile(r"FSR4DriverDll::QueryProvider amdxcffx64\.dll provider for 10000: (4\.\d+\.\d+) \*")
_DRIVER_DX12_RESULT = "FSR4DriverProviderDx12::CreateContext Created driver upscaler context, result: "
_FFX_DX12_CONTEXT = "FFXFeatureDx12::InitFFX _createContext!"
_FFX_OTHER_CONTEXT = re.compile(r"\bffxCreateContext_Dx12\b|\bCreating with (?:upscaling|main)_dx12\b")
_FFX_DX12_CREATED = re.compile(r"\bCreateDLSSContext context created: ([0-9A-Fa-f]+)$")
_SDK_VERSION = re.compile(r"FfxApiProxy::VersionDx12 FfxApi Dx12 version: (4\.\d+\.\d+)$")
_SDK_CREATED = re.compile(r"FfxApiProxy::D3D12_CreateContext Created with upscaling_dx12: (?:0x)?([0-9A-Fa-f]{1,16})$")
_SDK_CHECK = re.compile(r"::hkIsSupported (.{1,40}): (true|false)$")
_SDK_MODELS = {"INT8 Lite": "Lite", "INT8": "INT8", "INT8 RDNA2": "INT8 RDNA2", "FP8": "FP8"}
_READY_FSR3 = re.compile(r"FSR (3\.[0-9]+(?:\.[0-9]+)?)", re.I)
_READY_FSR4 = re.compile(r"FSR (4\.\d+\.\d+)(?: (Lite|INT8(?: RDNA2)?|FP8))?", re.I)
# OptiScaler cannot hand a Vulkan game's textures to FSR 4 (D3D12 only) and drops to an older FSR.
_TEXTURE_FAILURE = re.compile(r"CreateSharedTexture Failed to get memory Win32 handle|Can't process Vulkan textures")
_CLOCK = re.compile(r"\[(\d{2}):(\d{2}):(\d{2})\.\d+\]")
_LOG_START = re.compile(r"^(?:\[\d{2}:\d{2}:\d{2}\.\d+\] )?\[[IWE]\] OptiScaler v?\d+\.\d+[^\r\n]*\bloaded[ \t]*\r?$", re.M)
# An error line and, when it names one, the function that logged it (without OptiScaler's anonymous-namespace prefix).
_ERROR = re.compile(r"\[(?:E|C)\]\s\s*(?:(?:`anonymous-namespace'::)?([A-Za-z_][\w:]{0,60}))?")
ERROR_SOURCES = 6


_FRAME_DEBUG = re.compile(rb"\[D\] (?:FFXFeatureDx12::EvaluateInternal |NVSDK_NGX_D3D12_EvaluateFeature |"
                          rb"ColorClamp_Dx12::Dispatch |AE_Dx12::Dispatch |ffxDispatch_Dx12 context:)")


def _mhw_events(handle, stat, header: bytes) -> bytes | None:
    saved, data, checkpoint, current = _log_chunk(handle, stat, header, "mhw")
    previous, dispatched = saved or (b"", False)
    if not data:
        return previous if current else None
    events = bytearray(previous)
    for line in data.splitlines(keepends=True):
        if _FRAME_DEBUG.search(line) or b"[I] lfx2::ImplicitContext::enqueue LFX2: Reset" in line:
            continue
        if b"[D] ffxDispatch_Dx12 handle:" in line:
            if dispatched:
                continue
            dispatched = True
        elif b"CreateDLSSContext context created:" in line:
            dispatched = False
        if len(events) + len(line) > HEAD_BYTES:
            # VersionDx12 is logged once per DLL. Keep it and the startup facts, but
            # require a fresh creation sequence after the gap to identify the model.
            head = events[:events.rfind(b"\n", 0, HEAD_BYTES // 4) + 1]
            cut = events.find(b"\n", len(events) // 2) + 1
            version = next((row for row in reversed(events[:cut].splitlines()) if b"FfxApiProxy::VersionDx12" in row), b"")
            events = head + b"[log gap]\n" + version[:256] + b"\n" + events[cut:]
            dispatched = False
        if len(events) + len(line) <= HEAD_BYTES:
            events.extend(line)
    result = bytes(events)
    _cursors["mhw"] = (*checkpoint, (result, dispatched))
    return result if current else None


_DITTO_LOAD = re.compile(r"CustomProviders::Load Loaded custom DittoSR from .*[\\/]DittoSR[\\/](ffx|ffx_vk|dlss)[\\/]", re.I)
_DITTO_VERSION = re.compile(r"^\d\d:\d\d:\d\d\.\d+ DittoSR (\d+\.\d+\.\d+) loaded from ", re.M)


def _ditto(target, text, facts, since):
    """OptiScaler names the interface (FSR 3.X), even when a custom DLL processes every frame."""
    loads = list(_DITTO_LOAD.finditer(text))
    if not loads or facts.get("upscaler") not in ("FSR 3.X", "DittoSR", "DLSS") or facts.get("fsr4_provider"):
        return
    folder = loads[-1][1].lower()
    if (folder == "dlss") != (facts["upscaler"] == "DLSS") and facts["upscaler"] != "DittoSR":
        return
    facts.pop("upscaler")
    facts.pop("upscaler_ready", None)
    path = target / "OptiScaler/custom/DittoSR" / folder / "dittosr.log"
    try:
        if not path.is_file() or path.resolve() != target.resolve() / path.relative_to(target):
            return
        log = _provider_log(path, _DITTO_EVENTS, max(since or 0, facts.get("started", 0)))
    except (OSError, RuntimeError):
        return
    versions = list(_DITTO_VERSION.finditer(log))
    if not versions:
        return
    session = log[versions[-1].end():]
    ran = re.findall(r"^(\d\d:\d\d:\d\d\.\d+) DittoSR ran \(frame [1-9]\d*\)", session, re.M)
    if not ran:
        return
    # A cached DLL can be loaded once, then used again after a backend switch.
    # Require a frame *after* that switch, not just an old success from the same process.
    switches = re.findall(r"^\[(\d\d:\d\d:\d\d\.\d+)\].*?init successful for .*?, upscaler changed", text, re.M)
    if switches:
        try:
            frame = datetime.strptime(ran[-1], "%H:%M:%S.%f")
            switch = datetime.strptime(switches[-1], "%H:%M:%S.%f")
        except ValueError:
            return
        if (frame - switch + timedelta(milliseconds=1)) % timedelta(days=1) > timedelta(hours=12):
            return
    facts.update(upscaler="DittoSR", ditto_version=versions[-1][1])
    sizes = re.findall(r"dispatch \d+: render (\d{2,5})x(\d{2,5}) -> (\d{2,5})x(\d{2,5}),", session)
    if sizes:
        w, h, ow, oh = map(int, sizes[-1])
        inputs = re.findall(r"EvaluateInternal Input Resolution: (\d{2,5})x(\d{2,5})", text)
        if inputs and tuple(map(int, inputs[-1])) != (w, h):
            return
        if 0 < w <= ow <= 32768 and 0 < h <= oh <= 32768:
            facts.update(resolution={"render": [w, h], "output": [ow, oh]}, resolution_source="dispatch")


def _mhw_evaluation(target: Path, facts: dict, since: float | None, sdk_ready) -> None:
    if not sdk_ready:
        facts.pop("upscaler", None)
        facts.pop("upscaler_ready", None)
        facts.pop("fsr4_provider", None)
    path = target / "OptiScaler/plugins/MHW-FSR.log"
    try:
        if not path.is_file() or path.resolve() != target.resolve() / path.relative_to(target):
            return
        stat = path.stat()
        if stat.st_mtime < max(since or 0, facts.get("started", 0)):
            return
        with path.open("rb") as stream:
            stream.seek(max(0, stat.st_size - HEAD_BYTES))
            log = stream.read(HEAD_BYTES).decode("utf-8", "replace")
    except (OSError, RuntimeError):
        return
    session = re.split(r"(?m)^.*?\[INF\] \[\s*\d+\] MHW-FSR [\d.]+ loaded from ", log)[-1]
    _, _, context = session.rpartition("FSR upscale context created: ")
    size = re.match(r"([1-9]\d{0,4})x([1-9]\d{0,4}) -> ([1-9]\d{0,4})x([1-9]\d{0,4}), flags ", context)
    if not size or re.search(r"\[ERR\]|active state -> OFF|context destroyed|evaluate .*failed", context):
        for key in ("upscaler", "upscaler_ready", "fsr4_provider"):
            facts.pop(key, None)
        return
    if re.search(r"\[INF\] \[\s*\d+\] FSR\(TAA\) evaluate #[1-9]\d* ok\b", context):
        w, h, ow, oh = map(int, size.groups())
        facts.update(upscaler="FSR 3.X", resolution={"render": [w, h], "output": [ow, oh]}, resolution_source="dispatch")


def read(target: Path, since: float | None = None) -> dict:
    """Facts from the newest log; `stale` when it predates `since` (the install)."""
    path = target / LOG_NAME
    try:
        stat = path.stat()
        with open(path, "rb") as handle:
            header = handle.read(min(16384, HEAD_BYTES))
            if b"MHW-FSR.asi" not in header and (target / "OptiScaler/plugins/MHW-FSR.asi").is_file():
                header += handle.read(max(0, HEAD_BYTES - len(header)))
            events = _mhw_events(handle, stat, header) if b"MHW-FSR.asi" in header else None
            handle.seek(0)
            if events is not None:
                text = events.decode("utf-8", "replace")
            elif stat.st_size > MAX_BYTES + HEAD_BYTES:
                head = handle.read(HEAD_BYTES)
                head = head[:head.rfind(b"\n") + 1]
                handle.seek(stat.st_size - MAX_BYTES)
                text = head.decode("utf-8", "replace") + "\n[log gap]\n" + handle.read(MAX_BYTES).decode("utf-8", "replace")
            else:
                text = handle.read(stat.st_size).decode("utf-8", "replace")
    except OSError:
        return {"present": False}

    start = 0
    for header in _LOG_START.finditer(text):
        start = header.start()
    text = text[start:]

    facts: dict = {"present": True, "modified": stat.st_mtime}
    first = _CLOCK.match(text)
    if first:
        # OptiScaler starts a fresh log at every launch and stamps lines with the time of day only.
        day = datetime.fromtimestamp(stat.st_mtime)
        started = day.replace(hour=int(first[1]), minute=int(first[2]), second=int(first[3]), microsecond=0)
        if started > day:
            started -= timedelta(days=1)
        facts["started"] = started.timestamp()
    if since is not None and stat.st_mtime < since:
        facts["stale"] = True
        return facts
    errors = 0
    sources: dict[str, int] = {}
    driver_version = None
    ffx_dx12_context = False
    ffx_input_context = None
    ffx_sdk_backend = False
    ffx_sdk_loaded = False
    driver_unavailable = False
    sdk_version = sdk_phase = sdk_model = None
    for line in text.splitlines():
        # FFX probes models before creation too. Only the first positive check in the final
        # SDK creation pass counts, after the same input context is linked and dispatched.
        if line == "[log gap]" or "ffxCreateContext_Dx12 context created" in line:
            if line == "[log gap]":
                sdk_version = None
            sdk_phase = sdk_model = None
            ffx_input_context = None
            facts.pop("sdk_ready", None)
        elif "FfxApiProxy::VersionDx12" in line:
            version = _SDK_VERSION.search(line)
            sdk_version = version[1] if version else None
        elif "upscaler feature" in line or "Creating new " in line or _DRIVER_DX12_RESULT in line:
            sdk_phase = None
        elif _FFX_DX12_CONTEXT in line:
            sdk_phase = "init" if sdk_version and ffx_input_context else None
            sdk_model = None
            facts.pop("sdk_ready", None)
        elif sdk_phase in ("init", "probing") and line.endswith("FfxApiProxy::D3D12_CreateContext Creating with upscaling_dx12"):
            sdk_phase = "probing"
            sdk_model = None
        elif sdk_phase == "probing" and (check := _SDK_CHECK.search(line)):
            if check[1] == "FP8":
                sdk_model = None
            if check[2] == "true" and sdk_model is None:
                sdk_model = check[1]
        elif sdk_phase == "probing" and (created := _SDK_CREATED.search(line)):
            sdk_phase = "created" if int(created[1], 16) and sdk_model in _SDK_MODELS else None
        elif sdk_phase == "created" and (linked := _FFX_DX12_CREATED.search(line)):
            sdk_phase = "linked" if linked[1] == ffx_input_context else None
        elif _ERROR.search(line) and ("ffxdispatch" in line.lower() or "EvaluateInternal" in line):
            facts.pop("sdk_ready", None)
            sdk_phase = None
        elif sdk_phase == "linked" and "ffxDispatch_Dx12 handle:" in line:
            handle = re.search(r"ffxDispatch_Dx12 handle: ([0-9A-Fa-f]{1,16}), internalResolution: [1-9]\d*x[1-9]\d*", line)
            if handle and int(handle[1], 16):
                facts["sdk_ready"] = f"FSR {sdk_version} {_SDK_MODELS[sdk_model]}"
            sdk_phase = None
        if match := _DRIVER_DX12_VERSION.search(line):
            driver_version = match[1]
            driver_unavailable = False
        elif "LoadDriverDll Failed to load amdxcffx64.dll" in line:
            driver_unavailable = True
        elif "FfxApiProxy::InitFfxDx12_SR LoadResult:" in line:
            ffx_sdk_loaded = line.endswith("LoadResult: true")
        elif "FFXFeatureDx12::FFXFeatureDx12 amd_fidelityfx_dx12.dll methods loaded!" in line:
            ffx_sdk_backend = True
        elif _FFX_DX12_CONTEXT in line:
            ffx_dx12_context = True
            facts.pop("fsr4_provider", None)
        elif _DRIVER_DX12_RESULT in line:
            if ffx_dx12_context and driver_version and line.endswith(_DRIVER_DX12_RESULT + "The operation was successful."):
                facts["fsr4_provider"] = driver_version
                facts.pop("texture_failure", None)
            ffx_dx12_context = False
        elif _FFX_OTHER_CONTEXT.search(line):
            ffx_dx12_context = False
        for key, pattern in _FACTS:
            match = pattern.search(line)
            if not match:
                continue
            if key == "ffx_input":
                facts["input"] = "FSR3"
                ffx_input_context = match[1] if (match[1] or "").strip("0") else None
            elif key == "xess_input":
                facts["input"] = "XeSS"
            elif key == "fsr_input":
                facts["input"] = "FSR" + match.group(1)
            elif key in ("upscaler", "d3d11_upscaler", "upscaler_ready"):
                facts.pop("sdk_ready", None)
                selected = match[1].strip()[:120]
                ffx_sdk_backend = False
                facts.pop("fsr3_sdk_selected", None)
                same_driver = bool(key == "upscaler_ready" and facts.get("fsr4_provider")
                                   and _READY_FSR4.fullmatch(selected)
                                   and _provider_family(facts.get("upscaler")) == "fsr")
                if (key != "upscaler_ready" or selected != facts.get("upscaler")) and not same_driver:
                    facts.pop("fsr4_provider", None)
                    ffx_dx12_context = False
                facts["upscaler"] = selected
                if key == "upscaler_ready":
                    facts.pop("dx11_texture_failed", None)
                    facts.pop("dx11_motion_vectors_missing", None)
                    if _READY_FSR4.fullmatch(selected):
                        facts.pop("texture_failure", None)
                    facts["upscaler_ready"] = selected
                else:
                    facts.pop("upscaler_ready", None)
            elif key == "initial_resolution":
                facts[key] = {
                    "render": [int(match.group(1)), int(match.group(2))],
                    "output": [int(match.group(3)), int(match.group(4))],
                }
            elif key in ("xefg_max_interpolations", "xefg_selected_interpolations"):
                facts[key] = int(match[1])
            else:
                facts[key] = next(g for g in match.groups() if g is not None).strip()[:120]
        # The driver can insert another FSR 4 ahead of FSR 3 in the SDK's version list.
        if (ffx_sdk_backend and ffx_sdk_loaded and driver_unavailable and facts.get("upscaler") == "FSR 3.X"
                and facts.get("dx12_upscaler") == "ffx" and str(facts.get("version", "")).startswith("10.")
                and facts.get("fsr_upscaler_index") == "1" and (created := _FFX_DX12_CREATED.search(line))
                and created[1] == ffx_input_context):
            facts["fsr3_sdk_selected"] = True
        if error := _ERROR.search(line):
            errors += 1
            if error[1]:
                sources[error[1]] = sources.get(error[1], 0) + 1
        if "Can't process Dx11 textures!" in line:
            facts["dx11_texture_failed"] = True
        if "FSR31FeatureDx11::Evaluate MotionVectors not exist" in line:
            facts["dx11_motion_vectors_missing"] = True
        if _TEXTURE_FAILURE.search(line):
            facts["texture_failure"] = True
            if _READY_FSR3.fullmatch(str(facts.get("upscaler_ready") or "")):
                facts.pop("upscaler_ready", None)
    # OptiFG starts generating as soon as its context exists and logs no activation until toggled;
    # inputs from the game's own generator wait for the game to switch it on.
    context = facts.pop("fg_context", None)
    if context and facts.pop("fg_input", "").lower() == "upscaler":
        facts.setdefault("fg", context)
    facts.pop("fg_input", None)
    sdk_ready = facts.pop("sdk_ready", None)
    if sdk_ready and facts.get("upscaler") == "FSR 3.X" and not facts.get("fsr4_provider"):
        facts["upscaler_ready"] = sdk_ready
    facts["resolution_source"] = "initialization_only" if "initial_resolution" in facts else "unavailable"
    if "Loaded custom DittoSR" in text:
        _ditto(target, text, facts, since)
    elif "MHW-FSR.asi" in text and facts.get("upscaler") == "FSR 3.X":
        _mhw_evaluation(target, facts, since, sdk_ready)
    facts["errors"] = errors
    if sources:
        facts["error_sources"] = dict(sorted(sources.items(), key=lambda item: -item[1])[:ERROR_SOURCES])
    return facts


def verdict(facts: dict) -> str:
    if not facts.get("present"):
        return "not_run"
    if facts.get("stale"):
        return "not_run"
    if facts.get("upscaler") and not (facts.get("dx11_texture_failed") or facts.get("dx11_motion_vectors_missing")):
        return "active"
    return "loaded"


def _provider_family(name: str | None) -> str | None:
    family = None
    if isinstance(name, str):
        token = name.casefold().strip()
        for candidate in ("fsr", "dlss", "xess"):
            if re.fullmatch(candidate + r"(?:[234]1?| [234](?:\.[0-9x]+)*(?:/4)?(?: (?:lite|int8|fp8))?)?", token):
                family = candidate
                break
    return family


def provider_observation(facts: dict) -> dict:
    available = bool(facts.get("present") and not facts.get("stale"))
    if available and facts.get("upscaler") == "DittoSR" and facts.get("ditto_version"):
        return {"provider_family": "dittosr", "provider_name": "DittoSR", "provider_version": facts["ditto_version"],
                "provider_model": None, "provider_source": "dittosr_log", "provider_confidence": "log_provider"}
    family = _provider_family(facts.get("upscaler")) if available else None
    ready = _READY_FSR4.fullmatch(str(facts.get("upscaler_ready") or "")) if family == "fsr" else None
    textures_usable = not (facts.get("texture_failure") or facts.get("dx11_texture_failed") or facts.get("dx11_motion_vectors_missing"))
    driver = facts.get("fsr4_provider") if family == "fsr" and textures_usable else None
    fsr3 = _active_fsr3(facts) if family == "fsr" else None
    version = driver or (ready[1] if ready and textures_usable else fsr3)
    model = ready[2].upper() if ready and ready[2] and version == ready[1] else None
    if model == "LITE":
        model = "Lite"
    return {"provider_family": family,
            "provider_name": {"fsr": "FSR", "dlss": "DLSS", "xess": "XeSS"}.get(family),
            "provider_version": version,
            "provider_model": model,
            "provider_source": "optiscaler_log" if available else "unavailable",
            "provider_confidence": "log_provider" if version else "family_only" if family else "unknown"}


_OLD_FSR = re.compile(r"FSR (?:(2)\.(\d+)|(3)\.(\d+))(?:\.\d+)?")


# OptiScaler 0.9 names the scaler it falls back to by its ini id and never logs its version.
_OLD_FSR_ID = re.compile(r"fsr2(\d)(?:_12)?")


def _active_fsr3(facts: dict) -> str | None:
    if facts.get("fsr4_provider") or facts.get("dx11_texture_failed") or facts.get("dx11_motion_vectors_missing"):
        return None
    ready = _READY_FSR3.fullmatch(str(facts.get("upscaler_ready") or ""))
    if ready:
        return ready[1]
    return "3" if facts.get("fsr3_sdk_selected") and not facts.get("texture_failure") else None


def fallback(install: dict, facts: dict) -> dict | None:
    """FSR 4 was installed but the log shows OptiScaler running an older FSR (or failing to feed it textures).

    `fsr31` and `FSR 3.X/4` are not an older FSR: with FSR 4 they are the entry point it runs through.
    """
    if install.get("engine", "optiscaler") != "optiscaler" or not str(install.get("build", "")).startswith("fsr-4"):
        return None
    if not facts.get("present") or facts.get("stale"):
        return None
    token = str(facts.get("upscaler") or "").strip()
    if token.startswith("FSR 4"):
        return None
    if fsr3 := _active_fsr3(facts):
        return {"requested": "FSR 4", "observed": f"FSR {fsr3}", "reason": "fsr3_active"}
    old = _OLD_FSR.fullmatch(str(facts.get("upscaler_ready") or ""))
    texture = bool(facts.get("texture_failure"))
    old_id = _OLD_FSR_ID.fullmatch(token)
    fsr2 = old[2] if old else old_id[1] if old_id else None
    if not fsr2 and not texture:
        return None
    observed = f"FSR 2.{fsr2}" if fsr2 else None
    return {"requested": "FSR 4", "observed": observed, "reason": "vulkan_textures" if texture else "backend_changed"}


# ANR FG logs a pacing summary every 10 s while it evaluates; End stops the evaluations and the summaries.
_ANR_PACING = re.compile(r"^\[(\d\d):(\d\d):(\d\d)\.\d+\] \[info\] pacing: \d+ real frames .*?evaluates ours (\d+)", re.M)
_ANR_LINE = re.compile(r"^\[(\d\d):(\d\d):(\d\d)\.\d+\]", re.M)
_ANR_REQUEST = re.compile(r"^\[\d\d:\d\d:\d\d\.\d+\] \[info\] frame generation feature:", re.M)
ANR_LOG_CHUNK = 64 * 1024
ANR_FRESH_S = 25


def anr_activity(path: Path | None) -> dict[str, bool | None]:
    """Distinguish a game request and generation from the provider's capability probe."""
    unknown = {"request_seen": None, "generated_frames_seen": None}
    if path is None or path.is_symlink() or not path.is_file():
        return unknown
    try:
        with path.open("rb") as handle:
            size = handle.seek(0, 2)
            handle.seek(0)
            complete = size <= 2 * ANR_LOG_CHUNK
            if complete:
                data = handle.read(2 * ANR_LOG_CHUNK)
            else:
                data = handle.read(ANR_LOG_CHUNK)
                handle.seek(size - ANR_LOG_CHUNK)
                data += b"\n" + handle.read(ANR_LOG_CHUNK)
    except OSError:
        return unknown
    text = data.decode("utf-8", "replace")
    requested = bool(_ANR_REQUEST.search(text))
    generated = any(int(match[4]) > 0 for match in _ANR_PACING.finditer(text))
    return {"request_seen": True if requested else False if complete else None,
            "generated_frames_seen": True if generated else False if complete else None}


def _clock_s(hours: str, minutes: str, seconds: str) -> int:
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds)


def anr_generating(folder: Path, now: float) -> bool | None:
    """Whether ANR FG generated in the last summaries of its newest log; None before it wrote one."""
    try:
        newest = max(folder.glob("nr_fg-*.log"), key=lambda path: path.stat().st_mtime)
        modified = newest.stat().st_mtime
        with open(newest, "rb") as handle:
            handle.seek(0, 2)
            handle.seek(max(0, handle.tell() - ANR_LOG_CHUNK))
            tail = handle.read().decode("utf-8", "replace")
    except (OSError, ValueError):
        return None
    summaries = _ANR_PACING.findall(tail)
    if not summaries:
        return None
    *clock, ours = summaries[-1]
    # Other lines may keep the file fresh after End: the summary itself must be among the newest.
    since_summary = (_clock_s(*_ANR_LINE.findall(tail)[-1]) - _clock_s(*clock)) % 86400
    return int(ours) > 0 and now - modified <= ANR_FRESH_S and since_summary <= ANR_FRESH_S
