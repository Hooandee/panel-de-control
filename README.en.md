# Panel de Control

[Español](README.md) · **English**

<p align="center">
  <a href="https://github.com/Hooandee/panel-de-control/releases/latest"><img src="https://img.shields.io/github/v/release/Hooandee/panel-de-control?label=latest%20release&color=blue" alt="Latest release"></a>
  <a href="https://github.com/Hooandee/panel-de-control/releases"><img src="https://img.shields.io/github/downloads/Hooandee/panel-de-control/total?label=downloads&color=brightgreen" alt="Downloads"></a>
</p>

<p align="center">
  <a href="https://ko-fi.com/hooandee"><img src="https://img.shields.io/badge/Ko--fi-Buy%20me%20a%20coffee-FF5E5B?style=for-the-badge&logo=ko-fi&logoColor=white" alt="Ko-fi"></a>
  <a href="https://www.patreon.com/hooandee"><img src="https://img.shields.io/badge/Patreon-Support%20me-FF424D?style=for-the-badge&logo=patreon&logoColor=white" alt="Patreon"></a>
  <a href="https://www.youtube.com/channel/UCDsSJByXklp6xc_WwQJI7Lw/join"><img src="https://img.shields.io/badge/YouTube-Become%20a%20member-FF0000?style=for-the-badge&logo=youtube&logoColor=white" alt="YouTube"></a>
  <a href="https://discord.gg/x2ZNARy"><img src="https://img.shields.io/badge/Discord-Join-5865F2?style=for-the-badge&logo=discord&logoColor=white" alt="Discord"></a>
  <a href="https://linktr.ee/hooandee"><img src="https://img.shields.io/badge/All%20my%20links-Linktree-43E660?style=for-the-badge&logo=linktree&logoColor=white" alt="Linktree"></a>
</p>

<h3 align="center">The control center your handheld PC was missing.</h3>

Panel de Control lives in Steam's quick access menu and runs everything from there: power, fans,
battery, display, sound, HUD, launch options and themes that completely change how Steam looks. All
without leaving your game or opening a terminal.

I'm Hooandee, I make it, and I test every feature on my own machines. Panel doesn't make up data.
If your device doesn't let it read or change something, it just doesn't show up, and the numbers you
see are the real ones.

It runs on [Decky Loader](https://decky.xyz/) and is available in English, Spanish, Italian,
German, Brazilian Portuguese and French.

## 🎬 Video guides

The videos are in Spanish, but YouTube's auto-translated subtitles work well.

| [![Panel de Control in depth](https://img.youtube.com/vi/sDpXFTxG7NQ/hqdefault.jpg)](https://youtu.be/sDpXFTxG7NQ) | [![How to install themes](https://img.youtube.com/vi/aENDY4BFcRE/hqdefault.jpg)](https://youtu.be/aENDY4BFcRE) | [![Panel on ARM with Armada](https://img.youtube.com/vi/1BHufGK6nbo/hqdefault.jpg)](https://youtu.be/1BHufGK6nbo) | [![TV, music and backgrounds with Ambient](https://img.youtube.com/vi/tSKquRbJgeg/hqdefault.jpg)](https://youtu.be/tSKquRbJgeg) |
|:---:|:---:|:---:|:---:|
| **The plugin in depth** | **How to install themes** | **Panel on ARM with Armada** | **TV, music and backgrounds** |

## What it does

Main menu cards keep their rounded corners as you move between sections.

⚡ **Power.** TDP across your device's real range, presets your way and a separate profile for
each game. Auto-TDP raises or lowers the watts depending on what the game needs, so you get the
FPS you want without wasting battery. With manual TDP and a supported APU, open Boost to see
the peak measured this session and the sustained limit at the time.
On OneXFly F1 Pro, if RyzenAdj cannot read limits at startup, Auto-TDP uses measured
power when Panel can identify a single APU power source.
On a new install, Panel de Control leaves the power as it is until you pick a value. If another plugin also
manages the TDP, it asks who should be in charge: it can turn the other one off or stop touching
the power itself. The button to stop controlling the TDP with Panel de Control is always at the bottom of
Power, and everything else keeps working.
Power and Fans have a tab for **Battery**, one for **Charger** and one for when the battery drops below the
percentage you choose. Each keeps its own TDP, FPS limit, CPU, GPU and curve, for every game or only for the one
you are playing. Panel switches on its own when you plug in, unplug or reach that percentage. In Charger, **BOOST** gives the
device's maximum while it is plugged in. Next to the menu you can see what each tab uses and what belongs only to that game.
The FPS limit uses Steam's own, and you can hand it back as it was.

🌀 **Fans.** Live temperatures and RPM, and curves you draw with your finger. Over time it learns
how hot each game runs and suggests a curve made for it.
Fans that report only a percentage show that reading instead of RPM.
In handheld mode, when Panel can distinguish the APU from an AMD eGPU with its own fan,
the monitor and fan curve use the handheld's sensors.
On the original Legion Go, Panel hands control back to firmware if the fan stays at 8,500–10,000 RPM
for at least a minute with a cool APU and the curve at 50% or less.
On Steam Deck, Panel checks for fan rotation after a reset when the curve requests at
least 3,000 RPM or the APU reaches 85 °C. If the fan stays at zero, Panel returns control to the system.
Each profile keeps its custom curve when you switch modes and restores it when you return to Custom.
Dragging one point leaves its neighbors in place. If several points overlap in the upper-right
corner, drag them to the left one at a time.

🎨 **Display.** One-tap color modes (Native, Cinema, Vivid, Comfort) or fine tuning if you like to
tinker, an OLED look for LCD screens, scheduled night mode and HDR where the panel supports it.
If Panel enables HDR for a game and confirms the switch, it restores SDR on exit
when the global profile calls for it.

🎧 **Sound.** A real system-wide equalizer with presets, ten bands, separate curves for speakers
and headphones, bass boost and volume leveling. On multichannel outputs, it preserves
relative channel levels when you turn the equalizer on and off.

🔋 **System.** Battery health and charge limit, CPU, GPU clock, exact brightness and volume, and a
Download Mode that keeps your device grabbing games while using as little power as possible, with
the screen off until you touch it. If you adjust brightness in Panel on wake, Download Mode
remembers the new level for that session. If Steam supports adaptive brightness, you can turn it
off next to the brightness slider to keep your manual setting after a restart.
If a Snapdragon device stops offering a charge limit after two unconfirmed attempts,
Panel warns you and lets you clear the saved preference.

📊 **HUD.** Pick MangoHud or the panel's own HUD, with 11 templates, 34 styles and a full gamepad
editor: which metrics show up, where, in what shape and colors, previewed over your own Steam
screenshots. In MangoHud you can choose separate colors for the FPS label and its value.
For just two numbers, add FPS and choose a CPU, GPU or battery temperature under
**Add → Temperatures**. Each temperature depends on the sensors your device exposes and can be
shown without a load or charge percentage. **Battery life** shows charge, estimated runtime and
battery power. **Session** shows the clock, current session duration and total playtime. The compact
battery pill switches from runtime to charging status when plugged in. Add FPS/W (while discharging)
or frame headroom for 30, 40 or 60 FPS in the editor. A negative margin means the last frame missed
the target.
In **Test background**, choose Automatic, Dark scene or Bright scene in the first row, or use a screenshot or library image.
HUD v2 hides while Steam asks you to confirm quitting a game.
Under **HUD v2 → HUD shortcut**, press and release controller buttons or keyboard keys to toggle the HUD
without opening the menu. The shortcut works across games. Each session starts with the HUD visible
if enabled. Choose a shortcut that neither Steam nor the game uses.

🚀 **Launch options.** Each game's launch options turned into toggles with a plain explanation.
FSR4, HDR, scaling and more, but only what your Proton version supports.
In your Steam library, open a game's menu to go straight to **Launch options** or **Upscalers**.
If you see two HUDs, you can remove MangoHud from that game's launch options and relaunch it.

On SteamOS, the game page shows the Proton version tested with your game build. If that version is installed and Steam selects Proton automatically, you can choose it in Panel. **Restore automatic Proton** remains available after game updates.

🎮 **Upscalers.** A star marks the tested mode and model for that game and device, even when you select others. On Steam Deck LCD, for example, it marks OptiScaler for Deep Rock Galactic and DLL for Resident Evil Requiem.
Close the game and turn on the mod. On Decky, Panel de Control downloads compatible Steam Deck Base and GitHub packages, checks the files and installs the Steam edition. If the site needs your input, select **Download** and save the archive in Downloads without extracting it. Panel de Control detects the file and continues. You can also choose an existing archive. Turning Eclipse off restores the original files while keeping Steam updates.
On Linux, use “Add a mod” to choose a loose DLL or a ZIP, 7z or RAR archive for that game.
If the system’s 7-Zip lacks RAR5 support, Panel uses `bsdtar` when available to read local mods.
On Linux, “External mods” lists what the game folder holds that Panel de Control didn't install, such as Luma, ReShade or OptiScaler. **Remove** keeps a copy and **Put back** restores it. Unidentified files are only listed. If the game uses the OptiScaler from Panel de Control, remove that first.
If the game was running when the Eclipse download finished, close it and select **Try again**. If the file changed, select it again.
When applicable, the game-menu hint appears above Activate.
The badge distinguishes the configured profile from the upscaler confirmed by the log. It shows the
version when OptiScaler logs its initialization or confirms that the DX12 driver context was created.
If the log omits the variant, use OptiScaler’s watermark to identify FSR4-i8 (INT8), FSR4-i8-2
(RDNA2 INT8), FSR4L-i8 (INT8 Lite), or FSR3.
In compatible DirectX 12 games with DLSS Frame Generation, you can choose HelixSR-FG ×2 alongside Apex ANR. Enable DLSS Frame Generation in the game.

On x86-64 Linux you can choose Mako 5.9, **Lossless Scaling 4** (the LSFG 4 model through lsfg-vk with your copy of Lossless Scaling), Mako 4.6 Lossless or Lossless Scaling 3.1. All three Lossless Scaling options use its `lsfg-vk` version on Steam: Panel sets it when needed, waits for the download and moves to lsfg-vk the games that had Lossless Scaling 4 through Mako. Mako 5.9 uses its own model and doesn't depend on Lossless Scaling. The HUD can show the generator, its multiplier and the game's base FPS.
[OptiScaler 0.9.5 release notes](https://github.com/optiscaler/OptiScaler/releases/tag/v0.9.5)
On Linux, supported profiles with a Vulkan game plan offer Native Vulkan in Advanced. This
experimental option uses the available Vulkan driver. Turn it off to restore the D3D12 bridge.
If your launch options already enable GE-Proton’s FSR 4 or frame generation, Panel keeps those
settings until you confirm a replacement. Removing the upscaler restores the settings Panel
replaced if you have left them unchanged.
Pick an installed game to configure upscaling and frame generation. The list
also recognizes games installed in other Steam library folders.
On Linux, if the game folder can't be found, select **Choose .exe manually** and pick the game's executable inside its Steam library.
On an HDR screen, games keep their HDR with any frame generator. If you prefer SDR, turn off “HDR” on the game's page.
If part of the Lossless Scaling installation is missing, Repair keeps the game's profile.
Panel uses its own copy of Lossless Scaling and leaves other tools' configuration alone. It also works with Heroic and Lutris games. If another tool changes the launch options, Panel puts them back when you open the game's page.

On Steam with x86-64 Proton, Panel sets up FSR 4.1.2 for supported builds of Monster Hunter: World and Digimon Story Time Stranger. In Digimon, change quality with **Home → DigimonDLSS → Mode**. In Elden Ring, import the [ERSS 6.2.0 archive](https://www.patreon.com/huutaiii/posts/erss-v6-free-for-125972766) to use FSR and frame generation offline. Press **F1** to open its settings.

**Resident Evil 4 Remake on Windows**. Close the game and select the [UpscalerBasePlugin 1.1.2 ZIP](https://www.nexusmods.com/site/mods/502?tab=files&file_id=2293) on the game page before enabling upscaling. Disable FSR 2 in the game. To change quality, close the game, choose a preset in Panel, then launch it again.

**GTA IV: The Complete Edition on Proton**. On build 14009960, turn on DLSS-IV in Upscalers. Panel de Control installs DLSS-IV 1.3.0 and FusionFix 5.1.2 with FSR and Vulkan. Start with a clean game folder. Keep FusionFix anti-aliasing off. Mako is optional.

**MHGU Recomp on Proton**. Add the Windows build's `mhgurecomp.exe` as a non-Steam game, run it with Proton and turn on FSR 4.1.2 on its page. Panel de Control downloads the [FSR 4 module](https://github.com/Huss3A/mhgurecomp-fsr4-module) and tells FSR 4 which GPU you have. The Linux build can't use FSR 4. The same page can install PixelCover's HD Pack (HD textures and UI): its page opens, you download it and Panel puts it in the recomp's `mods` folder without running its installer.

**Sparking! ZERO on Proton and Windows**. On build 26908194, disable other injectors and download the [main DBSZ Upscaler 1.4.0 ZIP](https://www.nexusmods.com/dragonballsparkingzero/mods/1551?tab=files&file_id=3903) from the game card. The mod starts with FSR 4 INT8. For optional frame generation, use **F5 → Enable Frame Generation**.

For both games, Panel de Control adds the required Steam launch options and removes only its own additions when you disable the mod. For an existing installation, open the game card with the game closed.

**Rogue Trader on Proton**. Launch the game once and close it. On build 27392449, turn on EnhancedGraphics 2.2. Panel de Control downloads the mod and NVIDIA DLL and sets up the selected upscaler. The prefix must be in the game's Steam library. Adjust quality under **Ctrl+F10 → EnhancedGraphics → DLSS**. Disable the upscaler and mod separately.

On Radeon RX 9000, Panel prioritizes FSR 4.1.2 FP8. If it fails, you can select INT8. To use **DittoSR 0.7.1**, select its OptiScaler entry. Panel waits for DittoSR to confirm it processed a frame before reporting it as active.

With Mako 5.5 on Linux, choose Vibrance, Clarity, Sepia or Black and white for each game. Close the game before changing effects.

On Linux, if another app already has a Mako configuration for the game, Panel de Control keeps its own configuration separate. On Windows, when you choose an executable in another folder, Panel de Control verifies the new OptiScaler installation before removing the previous one. In DLL mode, choosing an executable keeps the installed libraries in place.

With XeFG on Linux, the in-game view shows the limit reported by the runtime when it is below the selected multiplier. Killer Instinct on Windows retains its built-in FSR 2. Panel de Control leaves replacement selection to the player. Diagnostics identify rejected textures and missing motion vectors.

🧹 **Cleanup.** See how much space your games' Shader Cache and prefixes take up and get it back in
a moment.

🌄 **Ambient.** Your own Home backgrounds and a player for music, radio, YouTube, Twitch and TV
that keeps going while you play. More on it below.

✨ **Themes.** Change how Steam looks from top to bottom with themes you install and update right
from Panel. The Cromo card shows the cover carousel and explains how to play a game or open its
details. Themes in early access show an Early label and install from their zip. Compatible themes can show your handheld model on screen.
In supported themes, **Game details** groups the settings for what appears on each game's page.
If Cromo's covers change without sliding or Duo's menus or loading screen appear static, open the shield in Themes to check whether Steam detects reduced motion.
Panel prevents a black screen when returning to Quick Access after enabling Duo with Decky. With Duo 0.9.0 it also keeps Home mounted while applying appearance changes.

🎮 **Controllers (beta).** Button remapping with Handheld Daemon and InputPlumber. On Steam Deck
with InputPlumber installed but inactive, assign screenshots or keys to L4, L5, R4 and R5
globally or per game. If Steam Input already uses a button, both actions may run.
On Zotac Zone, Panel can also identify the left paddle from the InputPlumber 0.78.0 and 0.79.0 key map.
On Legion Go 2 with SteamOS, if InputPlumber loses the controller at boot and exhausts its retries,
Panel can restart the service once in gamepad mode while no game is running.

🟪 **Accessories.** If your Steam Machine wears the JSAUX PIXEL faceplate, Panel runs it with
nothing else to install: clocks, animated art, the cover and stats of the game you're playing,
your city's weather, a pet that reacts to what you do and a drawing mode to make and animate your
own art with the controller. Animations play on the display by themselves, so its memory barely
gets touched. Experimental.

🧩 **Your way.** Reorder and hide tabs, build your own views and pick an accent color. Everything
works with the controller, and updates show up on their own in the quick access menu.

## 📺 Ambient

Put your photos, your videos or your games' art behind Home, and let a game's soundtrack play or
its trailer show when you land on it, and pick which of the two leads. If the covers are hard to read,
blur or darken the background, or add a vignette, as much as you like.

If a trailer fails, Ambient resumes available music and retries the video without making you select another game.

If you chose to keep a theme’s background, **Show mine anyway** lets Ambient take it back for
Panel while keeping your images and settings.
If Home is slow to load, Ambient automatically retries showing your pinned background.

It's also a player for everything: your music, radio from around the world on a map, YouTube,
Twitch or TV channels from M3U lists. Queue it up, pick repeat or shuffle and take it into your game
in a mini player you control with the gamepad. If Steam removes the mini player, the gamepad
returns to Steam and playback continues. Instead of typing links with the D-pad, scan a
QR code with your phone and send them from there.

It starts off, so Steam stays as it is until you turn it on. The
[video](https://youtu.be/tSKquRbJgeg) shows it in action.

## 📱 ARM too

Panel isn't just for PCs. With Armada it also runs on ARM consoles, recognizes the model and chip,
and only shows what that hardware lets it control. The [video](https://youtu.be/1BHufGK6nbo) goes
through the setup step by step.

The Power dial moves the CPU and GPU together or apart: if a game leans on graphics, you can lower
the CPU and keep the GPU high.

And if you have an AYN Thor, Panel can use the bottom screen as a touch panel while you play on the
top one.

## 🪟 Also on Windows

Panel is coming to Windows in early access, as an Xbox Game Bar widget and as an app. Themes already
work in Steam Big Picture just like on Linux, with no CSS Loader: install, enable and tweak them from
Panel itself. Keyboard themes style Steam’s on-screen keyboard. Windows keeps its own touch keyboard.
The other sections show what your device reports and will open up over time. In
Themes you pick the look of Panel itself: Glass, Instrument or Editorial. If something doesn't work as
you expected, you can send me a report from Settings.
The installer includes PawnIO to read processor sensors.

In **HUD**, enable the overlay and open the editor to pick a template, change its style or create
your own design. You can hide it during a game with a keyboard or controller shortcut. FPS,
frame time and 1% lows use the game's DXGI presentations. Use borderless mode to see the HUD
in full screen.

In **Settings → Updates**, you can read the release notes and install the latest version without
losing your settings. Daily checks are optional. You decide when to install.

With Cromo in Big Picture, press the Xbox button once for Game Bar or twice in quick succession
for the Steam menu. During a game, a double press opens the pause menu.

## 🕹️ Devices

I test everything on the machines I have at home: **Steam Deck LCD and OLED, ROG Ally, ROG Ally X,
ROG Xbox Ally X, Legion Go, Legion Go S, Legion Go 2 and MSI Claw 8 AI+**, and on ARM, **AYN Thor,
AYN Odin 3, AYN Odin 2 Portal, Retroid Pocket 5, Retroid Pocket Nova and Anbernic RG Cube**.

Many more have received support too: OneXFly Apex, GPD Win 5, GPD Win Max 3, GPD Win 4, GPD Win Mini, AOKZOE A1X, MSI Claw A8, MSI Claw 7 AI+, MSI Claw A1M, MSI Claw 8 EX AI+,
OneXPlayer X2 Mini Pro and quite a few others, even desktop PCs, the Steam Machine and the PS5 running Linux. If
your device isn't on the list, Panel looks at what it can control on it and shows you that.

On Linux, Panel recognizes the **AYANEO FLIP 1S DS** and displays fan RPM when the
kernel exposes it through `ayaneo_ec`. TDP control starts enabled on a fresh install.
Updates preserve the saved TDP setting. Use one TDP manager at a time. Auto-TDP
and low-battery TDP hold have independent settings. Hold is inactive while Auto-TDP is active.
Panel uses unmodified RyzenAdj and caps its STAPM, fast PPT and slow PPT targets
at 25 W on battery and AC. It saves the exact limits it reads before taking
control and can restore them even above 25 W. If the power source changes or
cannot be confirmed, Panel does not write the saved limits until the original
power source is confirmed again. This restores a snapshot, not factory defaults.
CPU, GPU and fan controls remain with the system or your existing tools.

## 📦 Installation

With [Decky Loader](https://decky.xyz/) installed:

1. Download `Panel de Control.zip` from the [latest release](https://github.com/Hooandee/panel-de-control/releases/latest).
2. In Decky, go to **Developer Mode → Install Plugin from ZIP** and pick the file.

When a new version is available, you'll see a notice in the quick access menu. Choose **Later** to
hide it until the next release. You can still update from **Settings** at any time.

## 💬 Bugs and ideas

If something isn't working or you're missing something, the quickest way to tell me is from Panel
itself, in **Settings → Send a report**. You can send a problem or an idea, and Panel attaches only
the technical info about your device that I need to understand it, nothing personal. You can also
open an [issue](https://github.com/Hooandee/panel-de-control/issues) here on GitHub.
When writing a report, you can choose the affected area, including **UI / Interface**.

If you have a device I don't, your reports are what help me polish it the most.

## 🔒 Privacy

Learning data for suggestions stays on your device. You can turn learning off or clear it in Settings.

**Settings → Usage analytics** is on by default. Panel de Control sends feature usage, outcomes,
errors, device model, OS, versions, themes and whether a game is running to PostHog (EU).
With a theme such as Duo, it also sends which parts of the theme you open and which of its options you change,
once a day each at most. An installation ID links sessions and lets support match them to a report you submit. When available,
the report references the last session sent since Panel started. Game names,
report text and screen recordings are not sent to PostHog. Turning analytics off discards queued
events and stops transmission. If saving fails, transmission stays off for that session.
Retry saving before you restart.

On Decky, analytics include operation duration and, when available, previous, requested and
observed values for TDP, active cores, automatic TDP, audio, CPU Boost and SMT.
Panel de Control groups actions in local JSONL files. It sends each batch after 15 minutes
or sooner when context changes, the batch reaches 128 KB or an urgent failure occurs.
Pending batches survive restarts. Confirmed batches are removed. During queue processing,
batches older than seven days are discarded and the queue is trimmed to 5 MB.

If you put the weather scene on the JSAUX PIXEL display, Panel asks Open-Meteo for the weather in
the city you pick while that scene is on.
If you press "Use my location" while picking a city, Panel asks ipwho.is for a rough city based on
your IP, just that once.

> [!WARNING]
> Panel runs with root permissions and changes power, thermal and firmware settings. It's built to
> fail safely, but you use it at your own risk and without warranty.

## ❤️ Thanks

Panel de Control was born after using [SimpleDeckyTDP](https://github.com/aarron-lee/SimpleDeckyTDP)
by Aarron Lee. It's what got me to build something bigger, and Panel has followed its own path ever
since.

Thanks as well to the handheld community for everything it shares, especially
[Handheld Daemon](https://github.com/hhd-dev/hhd), [PowerControl](https://github.com/mengmeet/PowerControl),
[Fantastic](https://git.ngram.ca/NG-SD-Plugins/Fantastic), [PowerTools](https://git.ngni.us/NG-SD-Plugins/PowerTools),
[RyzenAdj](https://github.com/FlyGoat/RyzenAdj), [decky-steamgriddb](https://github.com/SteamGridDB/decky-steamgriddb)
and [Decky Loader](https://decky.xyz/), which is where all of this runs. License details are in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## License

[GPL-3.0](LICENSE) © Hooandee. If you find a security issue, let me know privately through the
[security policy](SECURITY.md).
