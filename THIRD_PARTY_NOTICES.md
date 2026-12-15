# Third-Party Notices

Panel de Control is licensed under the [GNU General Public License v3.0](LICENSE)
(`GPL-3.0-only`).

This file lists the third-party work the project builds on. Three categories:

1. **Derived code** — source adapted from another project. This is why Panel de
   Control is GPL-3.0: it incorporates code from a GPL-3.0 project.
2. **Referenced projects** — we studied their approach or use documented, public
   hardware interfaces (kernel `sysfs` paths, daemon APIs). Interfaces and facts are
   not copyrightable; attribution here is given as courtesy and for transparency. No
   source code from these projects is copied into this repository.
3. **Bundled dependencies** — code that is redistributed inside the built plugin.

If you believe attribution is missing or incorrect, please open an issue.

## Derived code

| Project | License | What we adapt |
| --- | --- | --- |
| [decky-steamgriddb](https://github.com/SteamGridDB/decky-steamgriddb) | GPL-3.0 | The library context-menu patch technique (`src/launch/gameContextMenu.tsx` is adapted from its `contextMenuPatch`: locating Steam's `LibraryContextMenu` and inserting a menu item). This derivation is why the whole plugin is GPL-3.0. |

## Referenced projects (approach / hardware interfaces)

| Project | License | What we reference |
| --- | --- | --- |
| [SteamDeckHomebrew/decky-plugin-template](https://github.com/SteamDeckHomebrew/decky-plugin-template) | BSD-3-Clause | Project scaffold. |
| [SimpleDeckyTDP](https://github.com/aarron-lee/SimpleDeckyTDP) | BSD-3-Clause | TDP mechanism reference (firmware-attributes paths, per-device approach). |
| [Handheld Daemon (hhd)](https://github.com/hhd-dev/hhd) | LGPL-2.1 | Per-device strategy, resume/AC re-apply concepts; its localhost REST API for cooperative control. Approach/interface only — no LGPL code copied. |
| [RyzenAdj](https://github.com/FlyGoat/RyzenAdj) | LGPL-3.0 | Generic AMD TDP fallback. Invoked as an external subprocess (never linked into our code). See the bundled-dependencies section below — release builds ship a prebuilt binary. |
| [PowerControl](https://github.com/mengmeet/PowerControl) | See project | Upstream of the Lenovo firmware-attributes path (chain credit). |
| [LegionGoRemapper](https://github.com/aarron-lee/LegionGoRemapper) | See project | Controller/remap reference for Legion devices. |
| [InputPlumber](https://github.com/ShadowBlip/InputPlumber) | See project | SteamOS controller daemon. We cooperate with it over its D-Bus interface; no code copied. |
| [PowerTools](https://git.ngni.us/NG-SD-Plugins/PowerTools) | See project | Resume/re-apply concepts (idea only). |
| [Fantastic](https://git.ngram.ca/NG-SD-Plugins/Fantastic) | See project | Fan monitor/curve approach. Fans/temps read via the kernel `hwmon` ABI (facts). |
| Linux kernel ABI docs | Documentation | `sysfs` interfaces: `firmware-attributes`, `powercap`, `hwmon`, `power_supply`, `cpufreq`, and vendor WMI paths. |

## Bundled runtime dependencies

The built plugin (`dist/index.js`) bundles the following runtime packages:

| Package | License |
| --- | --- |
| [@decky/api](https://github.com/SteamDeckHomebrew/decky-frontend-lib) | BSD-3-Clause |
| [react-icons](https://github.com/react-icons/react-icons) | MIT |
| [tslib](https://github.com/microsoft/tslib) | 0BSD |
| [qrcode-generator](https://github.com/kazuhikoarase/qrcode-generator) 1.4.4 | MIT, Copyright (c) 2009 Kazuhiko Arase |
| React / React-DOM (provided by the Decky runtime) | MIT |

### Bundled fonts

The custom HUD and the styles of the JSAUX E-INK faceplate embed the Latin subset of these fonts,
from the `@fontsource` packages:

| Font | License |
| --- | --- |
| [Inter](https://github.com/rsms/inter) | SIL Open Font License 1.1 |
| [Space Grotesk](https://github.com/floriankarsten/space-grotesk) | SIL Open Font License 1.1 |
| [Orbitron](https://github.com/theleagueof/orbitron) | SIL Open Font License 1.1 |
| [VT323](https://github.com/phoikoi/VT323) | SIL Open Font License 1.1 |
| [B612 Mono](https://github.com/polarsys/b612) | SIL Open Font License 1.1 |
| [Barlow Condensed](https://github.com/jpt/barlow) | SIL Open Font License 1.1 |
| [Michroma](https://fonts.google.com/specimen/Michroma) | SIL Open Font License 1.1 |
| [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono) | SIL Open Font License 1.1 |
| [DSEG7 Classic](https://github.com/keshikan/DSEG) | SIL Open Font License 1.1 |
| [Doto](https://github.com/oliverlalan/Doto) | SIL Open Font License 1.1 |
| [Silkscreen](https://fonts.google.com/specimen/Silkscreen) | SIL Open Font License 1.1 |
| [Chakra Petch](https://github.com/cadsondemak/Chakra-Petch) | SIL Open Font License 1.1 |
| [Fredoka](https://github.com/hafontia-zz/Fredoka) | SIL Open Font License 1.1 |
| [Bodoni Moda](https://github.com/indestructible-type/Bodoni) | SIL Open Font License 1.1 |
| [Big Shoulders Display](https://github.com/xotypeco/big_shoulders) | SIL Open Font License 1.1 |
| [Saira Stencil One](https://github.com/Omnibus-Type/Saira) | SIL Open Font License 1.1 |
| [Nixie One](https://fonts.google.com/specimen/Nixie+One) | SIL Open Font License 1.1 |
| [Literata](https://github.com/googlefonts/literata) | SIL Open Font License 1.1 |
| [Unbounded](https://github.com/StefanHuber/Unbounded) | SIL Open Font License 1.1 |
| [Instrument Serif](https://github.com/Instrument/instrument-serif) | SIL Open Font License 1.1 |
| [Archivo Black](https://github.com/Omnibus-Type/Archivo) | SIL Open Font License 1.1 |

### Bundled with the backend

| Package | License | Use |
| --- | --- | --- |
| [hls.js](https://github.com/video-dev/hls.js) 1.7.3 | Apache-2.0 (`py_modules/ambient/adapters/vendor/hls.js.LICENSE`) | Plays HLS streams (IPTV, radio, Steam trailers with separate audio) in Ambiente's video window page. |
| [jeepney](https://gitlab.com/takluyver/jeepney) 0.9.0 | MIT (`py_modules/jeepney/LICENSE`) | Pure-Python D-Bus client: talks to BlueZ for the JSAUX E-INK faceplate and holds the logind sleep delay. |

### Bundled data

| Data | License | Use |
| --- | --- | --- |
| [Natural Earth](https://www.naturalearthdata.com/) 1:110m admin-0 countries | Public domain | Simplified country outlines for the Ambiente station map (`src/ambient/ui/worldMap.data.ts`). |

### Online services used at runtime (nothing bundled)

| Service | Use |
| --- | --- |
| [Radio Browser](https://www.radio-browser.info/) | Community station directory: search, countries, styles and stream URLs. |
| [NASA APOD](https://apod.nasa.gov/) | Astronomy Picture of the Day as an optional background collection. |
| Bing image of the day | Daily landscape as an optional background collection; images belong to their owners. |

### Bundled binary (release builds only)

Release builds also include a prebuilt [RyzenAdj](https://github.com/FlyGoat/RyzenAdj)
CLI binary at `bin/ryzenadj` (built from source at a pinned tag during the release
pipeline; not committed to this repository). It is used only as a last-resort generic
AMD power fallback and is invoked as a standalone subprocess — it is **not** linked
into the plugin's code. RyzenAdj is licensed under the **LGPL-3.0**; its full license
text ships alongside the binary as `bin/ryzenadj-LICENSE.txt`. RyzenAdj's
corresponding source is available at its upstream repository at the pinned tag. Dev
and prerelease builds omit the binary; the fallback simply reports as unsupported.

Release and prerelease builds also include a static
[Dropbear SSH](https://matt.ucc.asn.au/dropbear/dropbear.html) server at
`bin/dropbear-x86_64` and `bin/dropbear-aarch64`, built from the pinned upstream release by
`scripts/build-dropbear.sh`. It backs the hidden developer options only where the system has no
usable OpenSSH, and runs as a standalone process. Dropbear is licensed under the **MIT** license
(with some files under their own permissive terms); its license text ships as
`bin/dropbear-LICENSE`.

### Windows Xbox Game Bar package

The experimental Windows package redistributes these runtime dependencies:

| Package | License |
| --- | --- |
| [Microsoft.Gaming.XboxGameBar](https://www.nuget.org/packages/Microsoft.Gaming.XboxGameBar) | Microsoft Software License Terms |
| [Microsoft.NETCore.UniversalWindowsPlatform](https://www.nuget.org/packages/Microsoft.NETCore.UniversalWindowsPlatform) | Microsoft Software License Terms |
| [LibreHardwareMonitorLib](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) | MPL-2.0 |
| [.NET runtime, System.Management and System.IO.Pipes.AccessControl](https://github.com/dotnet/runtime) | MIT |
| [System.IO.Pipes](https://www.nuget.org/packages/System.IO.Pipes) | MIT |
| [DiskInfoToolkit](https://github.com/Blacktempel/DiskInfoToolkit), [BlackSharp.Core](https://github.com/Blacktempel/BlackSharp), and [RAMSPDToolkit-NDD](https://github.com/Blacktempel/RAMSPDToolkit) | MPL-2.0 |
| [HidSharp](https://www.nuget.org/packages/HidSharp) | Apache-2.0 |
| [Mono.Posix.NETStandard](https://www.nuget.org/packages/Mono.Posix.NETStandard) | See package license terms |
| [7-Zip](https://www.7-zip.org) `7za.exe` (standalone console version, pinned release from [ip7z/7zip](https://github.com/ip7z/7zip)) | LGPL-2.1-or-later (license text ships as `HardwareBroker\7-Zip\License.txt`) |

The package includes this notice plus the license files supplied by dependencies
that require redistribution. Source for MPL-covered components is available from
the linked upstream projects. Exact resolved versions are recorded in
`windows/src/PanelDeControl.Hardware/packages.lock.json`.

Development-only tooling (TypeScript, Rollup, Vitest, Ruff, pytest, `@decky/ui`,
`@decky/rollup`, type stubs) is not redistributed and is listed in `package.json`
and `requirements-dev.txt`.

## Millennium class map

`data/steam-classes/map.json` is partly derived from the Millennium class map (MIT). See `data/steam-classes/NOTICE.md` and `data/steam-classes/LICENSE.millennium`.
