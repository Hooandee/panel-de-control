# Game recipes

This directory is the versioned, public catalog used by Panel de Control. Each game has one stable file in `games/<Steam appid>.json`. Runtime implementation lives separately in `py_modules/upscalers/recipe_catalog.py`.

- `catalog.json`: schema and catalog versions.
- `assets.json`: pinned release downloads, exact sizes and SHA-256 hashes.
- `dependencies.json`: reusable file mappings and supported Proton prerequisites.
- `games/`: one file per game with its name and one block per operating system (`linux`, `windows`). A block holds that system's executable path, engine/architecture conditions, launch arguments, OptiScaler settings and dependency IDs.
- `schema.json`: document shapes; the loader additionally validates references, dependency cycles, duplicate keys, case-insensitive destinations, source origins and bounded reads.

## One block per operating system

Every game file has both a `linux` and a `windows` block, and each block has a `status`:

- `tested`: a full recipe, verified on that system.
- `untested`: a full recipe, written but not yet verified there.
- `unknown`: nobody has studied the game on that system yet. The block holds only `status`.
- `not_applicable`: the game needs no recipe there, or cannot use one. The block holds only `status`.

```json
{
  "name": "Baldur's Gate 3",
  "linux": {
    "status": "tested",
    "revision": 1,
    "conditions": { "engine": ["optiscaler"], "arch": ["x86_64"] },
    "exe": "bin/bg3_dx11.exe",
    "args": ["--skip-launcher"],
    "ini": {},
    "dependencies": [],
    "source_urls": ["https://github.com/optiscaler/OptiScaler/wiki"]
  },
  "windows": { "status": "unknown" }
}
```

Blocks are independent: nothing is inherited from one system to the other, including `revision`, `game_settings` and the evidence fields. The block key is the platform, so conditions only list engines, architectures and optional game builds. The loader validates both blocks on every system, so a broken Windows block also fails the Linux tests, but `Catalog.match` only returns the block of the system it runs on. `dependencies.json` is shared. Some kinds belong to one system: `proton_dependency` (a winetricks verb in the game's prefix) only to `linux`, and `windows_redist` (a Microsoft runtime with a minimum version, checked on the system) only to `windows`. A recipe block may not list another system's dependency, but a shared dependency may `require` runtimes of several systems: each block only follows the edges that belong to its own system. Luma, for example, needs a recent Visual C++ runtime everywhere, which is `vcrun2022` and `msvcrt40` in a Proton prefix and the Visual C++ Redistributable 14.40 or newer on Windows.

Increase a block's `revision` when changing its behavior and `catalog_version` when changing any catalog data. Keep sources on each game and release provenance on each asset. Recipes contain data only: scripts, shell commands and arbitrary Winetricks verbs are not accepted. Supported prerequisite verbs are `vcrun2022` and `msvcrt40`.

The Decky picker reads verified setups from [the tested profiles catalog](../shared/upscalers/tested-profiles.json). After confirming an upscaler in gameplay, record the Steam app ID, device key, GPU, exact selectable package and model. Include the API, game menu option or mod when the result depends on them. A device can override the game's input. Record Mako spatial scaling with its observed render and output resolutions. Frame generation has its own controls. Both picker stars use this catalog.

File mappings use `destination: archive member`, relative to the selected executable directory and archive root respectively. Paths cannot escape those roots. The installer must also reject archive symlinks and reparse points, verify downloads against the pinned hash and size, preserve unrelated files and roll back failed changes. Dependency files are merged first; the selected OptiScaler files take precedence for shared upscaler libraries.

`exe` is optional: without it Panel's own analysis picks the executable, which Unreal games need because Steam starts a small launcher next to the real one.

Luma games use the official package for each game from the same `latest-N` release; games the OptiScaler wiki sends to "Luma Unreal Engine" share its generic package and start with `-dx11`. Far Cry 5's package is Luma's template and is not used.

Final Fantasy VII Remake uses the official Luma release `latest-800`. Its `dxgi.dll` is mapped to `ReShade64.dll`, loaded through OptiScaler with `Plugins.LoadReshade=true`. The recipe requests DX11 and disables `Hotfix.CreateD3D12DeviceForLuma`. A matching recipe describes prerequisites; it does not establish that they are installed or active.

## Loader API

`load(directory)` validates the whole catalog and raises `CatalogError` on invalid data. `bundled()` caches the distributed catalog and returns an empty catalog if loading fails. `Catalog.match(appid, engine, platform=None, arch=None)` returns the recipe of that platform's block when it has one and its conditions match, or `None`; omitted platform and architecture use the actual host, with AMD64/ARM64 normalized. `Catalog.games` maps each appid to its name, the status of every block and the recipes it carries. `Catalog.dependency_order(ids)` returns prerequisites before dependents, without duplicates. Assets and dependencies are available by ID through `Catalog.assets` and `Catalog.dependencies`.

Validate changes with `python -m pytest tests/test_upscalers_recipe_catalog.py tests/test_upscalers.py`. Include this entire directory when packaging Panel de Control.

## Game updates

The canonical recipe path remains `game-recipes/games/<Steam appid>.json`, independent of runtime refactors. `tested_game_builds` and `tested_at` record observed game builds and the evidence date; they do not guarantee compatibility with every version. An optional `conditions.game_builds` in a block restricts application to listed builds. When that restriction exists, missing or different build IDs do not match. Without it, a game update alone does not disable the recipe. Pass the installed build as `Catalog.match(..., game_build=build_id)`.

After a game update, verify prerequisites and launch behavior, append the observed build and update the evidence date. If changed files or configuration require a different recipe, update its mappings/settings, increment the block's revision and the catalog version, and re-run the catalog tests. Add a build restriction only when compatibility requires one.

A fresh page starts with the game's recommended package. A star appears beside that option when its package and model have been tested in gameplay for the game and device and the required input and recipe are available. Installed settings, saved selections and pending installs take priority. Quality and frame generation remain independent choices. Before activating OptiScaler, the page can show the exact menu option to select in the game.

Add tested packages to [the selector catalog](../src/upscalers/testedDefaults.ts) using the Steam app ID, the device profile and GPU, the exact package and model, and any required recipe condition. Use the name from the game's menu for the input hint.

Una ficha nueva parte del paquete recomendado para el juego. La opción lleva una estrella cuando su paquete y modelo se han probado en partida para ese juego y equipo y están disponibles su entrada y los requisitos de la receta. La configuración instalada, la selección guardada y las instalaciones pendientes tienen prioridad. La calidad y la generación de frames se eligen por separado. Antes de activar OptiScaler, la ficha puede mostrar la opción exacta que debes elegir en el juego.

Añade los paquetes probados al [catálogo del selector](../src/upscalers/testedDefaults.ts) con el AppID de Steam, el perfil de equipo y GPU, el paquete y modelo exactos y los requisitos de su receta. Para la instrucción, usa el nombre del menú del juego.

`configuration` applies allowlisted INI keys while preserving unrelated settings. Remake sets `ReShade.ini` → `Luma.SRUserType=2` so Luma supplies DLSS input to OptiScaler even after a previous disabled selection. The installer stages this edit and includes it in its file rollback. A nonempty `INSTALL.BasePath` redirect is unsupported; an existing configuration is never silently replaced.

`recommended_input` is optional game-menu guidance (`dlss`, `fsr31`, `fsr2` or `xess`), separate from the output upscaler selected in Panel. It is offered only for detected game inputs and the matching engine. It does not change game settings or prove the requested rendering quality is active.

`anti_cheat` and `signed_only` sit at game level, beside `name`: protection belongs to the game, so they apply on every OS whatever its block says. `anti_cheat: true` marks a game whose anti-cheat leaves no files for Panel's analysis to detect (Diablo IV). It only affects the warning: every engine that injects or changes game files asks for the same warning and "I understand the risk" confirmation as EasyAntiCheat/BattlEye, and once accepted anything is installed; `proton` builds write nothing into the game and apply without it. `signed_only: true` marks anti-tamper that closes the game on unsigned code (Diablo IV). It only steers the recommendation: Panel recommends builds whose every written binary is signed (catalog `signed`), skips the unsigned helpers `dlssg_to_fsr3` and `fakenvapi` and the files the game already ships when the chosen build is signed, and enables `fsr-4.1.1` (OptiScaler 0.9.4 + AMD's `amdxcffx64`) on RDNA2. It never blocks: every build the GPU supports stays listed and installs in full when the user picks it. `recommended_build` is used only on GPUs that build supports, so a recipe can recommend `proton-fsr4` and still fall back to the GPU's own preferred build on RDNA2.
