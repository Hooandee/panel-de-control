# Panel de Control

[Español](README.md) · [English](README.en.md) · **台灣繁體中文**

<p align="center">
  <a href="https://github.com/Hooandee/panel-de-control/releases/latest"><img src="https://img.shields.io/github/v/release/Hooandee/panel-de-control?label=%E6%9C%80%E6%96%B0%E7%89%88%E6%9C%AC&color=blue" alt="最新版本"></a>
  <a href="https://github.com/Hooandee/panel-de-control/releases"><img src="https://img.shields.io/github/downloads/Hooandee/panel-de-control/total?label=%E4%B8%8B%E8%BC%89%E6%AC%A1%E6%95%B8&color=brightgreen" alt="下載次數"></a>
</p>

<p align="center">
  <a href="https://ko-fi.com/hooandee"><img src="https://img.shields.io/badge/Ko--fi-%E8%AB%8B%E6%88%91%E5%96%9D%E6%9D%AF%E5%92%96%E5%95%A1-FF5E5B?style=for-the-badge&logo=ko-fi&logoColor=white" alt="Ko-fi"></a>
  <a href="https://www.patreon.com/hooandee"><img src="https://img.shields.io/badge/Patreon-%E8%B4%8A%E5%8A%A9%E6%88%91-FF424D?style=for-the-badge&logo=patreon&logoColor=white" alt="Patreon"></a>
  <a href="https://www.youtube.com/channel/UCDsSJByXklp6xc_WwQJI7Lw/join"><img src="https://img.shields.io/badge/YouTube-%E5%8A%A0%E5%85%A5%E6%9C%83%E5%93%A1-FF0000?style=for-the-badge&logo=youtube&logoColor=white" alt="YouTube"></a>
  <a href="https://discord.gg/x2ZNARy"><img src="https://img.shields.io/badge/Discord-%E5%8A%A0%E5%85%A5-5865F2?style=for-the-badge&logo=discord&logoColor=white" alt="Discord"></a>
  <a href="https://linktr.ee/hooandee"><img src="https://img.shields.io/badge/%E6%89%80%E6%9C%89%E9%80%A3%E7%B5%90-Linktree-43E660?style=for-the-badge&logo=linktree&logoColor=white" alt="Linktree"></a>
</p>

<h3 align="center">專為掌上型 PC 打造、不可或缺的控制中心。</h3>

Panel de Control 內建於 Steam 的快速存取選單中，讓你直接從這裡掌控一切：電源功耗、風扇、電池、顯示、音效、HUD、啟動選項，以及徹底改變 Steam 外觀的主題。全程無須離開遊戲或開啟終端機。

我是 Hooandee，這款外掛由我開發，且每項功能都在我自己的裝置上實機測試過。Panel 絕不捏造數據。如果你的裝置不允許讀取或變更某項參數，該選項就不會顯示，而你看到的數字都是真實數值。

本外掛需搭配 [Decky Loader](https://decky.xyz/) 運作，並支援英文、西班牙文、義大利文、德文、巴西葡萄牙文與法文。

## 🎬 影片指南

影片為西班牙語發音，但 YouTube 的自動翻譯字幕效果相當不錯。

| [![深入介紹 Panel de Control](https://img.youtube.com/vi/sDpXFTxG7NQ/hqdefault.jpg)](https://youtu.be/sDpXFTxG7NQ) | [![如何安裝主題](https://img.youtube.com/vi/aENDY4BFcRE/hqdefault.jpg)](https://youtu.be/aENDY4BFcRE) | [![透過 Armada 在 ARM 上執行 Panel](https://img.youtube.com/vi/1BHufGK6nbo/hqdefault.jpg)](https://youtu.be/1BHufGK6nbo) | [![透過環境（Ambient）享受電視、音樂與背景](https://img.youtube.com/vi/tSKquRbJgeg/hqdefault.jpg)](https://youtu.be/tSKquRbJgeg) |
|:---:|:---:|:---:|:---:|
| **外掛深度介紹** | **如何安裝主題** | **透過 Armada 在 ARM 上執行** | **電視、音樂與背景** |

## 功能介紹

在各分區之間切換時，主選單卡片會保留圓角外觀。

⚡ **電源（Power）。** 依據裝置的真實範圍調整 TDP、自訂預設檔，並為每款遊戲設定獨立設定檔。Auto-TDP 會根據遊戲需求自動提高或降低瓦數，讓你在不浪費電力的情況下獲得想要的 FPS。在支援的 APU 上使用手動 TDP 時，可開啟 Boost 查看本次遊玩測得的峰值與當時的持續功耗上限。
在 OneXFly F1 Pro 上，若 RyzenAdj 無法在開機時讀取上限，當 Panel 能識別單一 APU 電源來源時，Auto-TDP 會改用實測功耗。
全新安裝後，Panel de Control 會維持系統原本的電源設定，直到你手動選擇數值。若同時有其他外掛管理 TDP，它會詢問由誰接管：可關閉另一個外掛，或讓 Panel 停止調整電源。電源頁面最底部永遠設有停止由 Panel de Control 控制 TDP 的按鈕，其餘功能皆不受影響。

🌀 **風扇（Fans）。** 即時顯示溫度與轉速（RPM），並可用手指繪製風扇曲線。隨著使用時間累積，它會學習每款遊戲的發熱狀況並建議專屬曲線。
僅回報百分比的風扇會顯示百分比而非 RPM。
在掌機模式下，當 Panel 能區分 APU 與具備獨立風扇的 AMD eGPU 時，監控與風扇曲線會採用掌機本身的感測器。
在初代 Legion Go 上，若 APU 處於低溫且風扇曲線在 50% 以下，但風扇仍維持在 8,500–10,000 RPM 達一分鐘以上，Panel 會將控制權交還給韌體。
在 Steam Deck 上，當曲線要求至少 3,000 RPM 或 APU 達到 85 °C 時，Panel 會在重設後檢查風扇是否轉動。若轉速仍為零，Panel 會將控制權交還給系統。
切換模式時，每個設定檔都會保留其自訂曲線，切回「自訂（Custom）」時便會還原。
拖曳單一節點時，相鄰節點會維持在原位。若右上角有多個節點重疊，請逐一將它們向左拖曳。

🎨 **顯示（Display）。** 一鍵切換色彩模式（原生、電影、鮮豔、舒適），喜歡微調的人也能進行精細校準；為 LCD 螢幕提供類 OLED 視覺效果、排程夜間模式，以及在面板支援時啟用 HDR。
若 Panel 為遊戲啟用 HDR 並確認切換成功，當全域設定檔需要時，會在結束遊戲後還原為 SDR。

🎧 **音效（Sound）。** 真正的系統全域等化器，提供預設檔、十段頻率調整、喇叭與耳機獨立曲線、低音增強與音量平衡。在多聲道輸出時，開關等化器會保留各聲道的相對音量比例。

🔋 **系統（System）。** 電池健康度與充電上限、CPU 與 GPU 時脈、精準亮度與音量調整，以及「下載模式（Download Mode）」——讓裝置以最低耗電量持續下載遊戲，並關閉螢幕直到你觸碰它為止。若在喚醒時於 Panel 中調整亮度，下載模式會在該次工作階段中記住新的亮度等級。若 Steam 支援自動調整亮度，可在亮度滑桿旁將其關閉，以在重新開機後保留手動設定的亮度。
若 Snapdragon 裝置在兩次未確認的嘗試後停止提供充電上限選項，Panel 會發出提示並讓你清除已儲存的偏好設定。

📊 **HUD。** 可選擇 MangoHud 或 Panel 內建的 HUD，內含 11 種範本、34 種樣式與完整的控制器編輯器：可自訂顯示哪些指標、顯示位置、外觀形狀與顏色，並直接在你自己的 Steam 螢幕擷取畫面上預覽。在 MangoHud 中，可分別為 FPS 標籤與數值選擇不同顏色。
若只想顯示兩個數字，請加入 FPS 並在**加入 → 溫度（Add → Temperatures）**中選擇 CPU、GPU 或電池溫度。各項溫度取決於裝置提供的感測器，且可選擇不顯示負載或電量百分比。**電池續航（Battery life）**會顯示電量、預估剩餘時間與電池功耗。**工作階段（Session）**會顯示時鐘、本次遊玩時長與總遊玩時間。精簡型電池膠囊在接上電源時會從剩餘時間切換為充電狀態。在編輯器中可加入 FPS/W（放電時顯示）或針對 30、40、60 FPS 的影格餘裕（frame headroom）；負值表示上一個影格未能在目標時間內完成。
在**測試背景（Test background）**中，可於第一列選擇「自動（Automatic）」、「深色場景（Dark scene）」或「亮色場景（Bright scene）」，或使用螢幕擷取畫面與遊戲庫圖片。
當 Steam 詢問是否確認結束遊戲時，HUD v2 會自動隱藏。
在 **HUD v2 → HUD 快速鍵（HUD shortcut）**中，按下並放開控制器按鈕或鍵盤按鍵，即可在不開啟選單的情況下切換顯示 HUD。此快速鍵適用於所有遊戲；若已啟用 HUD，每次啟動遊戲時都會預設顯示。請選擇 Steam 與遊戲皆未使用的按鍵組合。

🚀 **啟動選項（Launch options）。** 將每款遊戲的啟動選項化為附帶淺顯說明的開關。包含 FSR4、HDR、縮放等功能，但僅顯示你目前 Proton 版本所支援的項目。
在 Steam 遊戲庫中開啟遊戲選單，即可直接前往**啟動選項（Launch options）**或**升頻器（Upscalers）**。
若畫面上同時出現兩個 HUD，可從該遊戲的啟動選項中移除 MangoHud 並重新啟動遊戲。

在 SteamOS 上，遊戲頁面會顯示經實測與該遊戲組建相容的 Proton 版本。若已安裝該版本且 Steam 設為自動選擇 Proton，你可直接從 Panel 中指定它。即使遊戲更新，**還原為自動選擇 Proton（Restore automatic Proton）**選項仍會保留。

🎮 **升頻器（Upscalers）。** 星號代表該遊戲與裝置經實測驗證的模式與模型，即使你選擇其他選項也會標示。例如在 Steam Deck LCD 上，會為《Deep Rock Galactic》標記 OptiScaler，為《Resident Evil Requiem》標記 DLL。
關閉遊戲後再開啟模組。在 Decky 上，Panel de Control 會下載相容的 Steam Deck Base 與 GitHub 套件、驗證檔案並安裝 Steam 版本。若網站需要你手動操作，請選擇**下載（Download）**並將壓縮檔儲存至「下載（Downloads）」資料夾且不要解壓縮。Panel de Control 會自動偵測該檔案並繼續安裝。你也可以選擇已下載的壓縮檔。關閉 Eclipse 時會還原原始檔案，同時保留 Steam 的更新。
在 Linux 上，使用「新增模組（Add a mod）」可為該遊戲選擇單一 DLL 或 ZIP、7z、RAR 壓縮檔。
若系統的 7-Zip 不支援 RAR5，Panel 會在可用時改用 `bsdtar` 讀取本機模組。
在 Linux 上，「外部模組（External mods）」會列出遊戲資料夾中並非由 Panel de Control 安裝的項目，例如 Luma、ReShade 或 OptiScaler。**移除（Remove）**會保留備份，**放回（Put back）**則可還原。未識別的檔案僅會列出。若遊戲使用 Panel de Control 安裝的 OptiScaler，請先將其移除。
若 Eclipse 下載完成時遊戲仍在執行，請關閉遊戲並選擇**重試（Try again）**。若檔案已變更，請重新選擇該檔案。
適用時，遊戲內選單提示會顯示在「啟用（Activate）」上方。
徽章會區分已設定的設定檔與記錄檔確認啟用的升頻器。當 OptiScaler 記錄其初始化或確認已建立 DX12 驅動程式內容時，便會顯示版本號。
若記錄檔未顯示變體名稱，可透過 OptiScaler 的浮水印辨識 FSR4-i8（INT8）、FSR4-i8-2（RDNA2 INT8）、FSR4L-i8（INT8 Lite）或 FSR3。
在支援 DLSS 影格生成的相容 DirectX 12 遊戲中，你可在 Apex ANR 旁選擇 HelixSR-FG ×2。請在遊戲內啟用 DLSS 影格生成。

在 x86-64 Linux 上，你可選擇 Mako 5.9、**Lossless Scaling 4**（透過 lsfg-vk 搭配你擁有的 Lossless Scaling 使用 LSFG 4 模型）、Mako 4.6 Lossless 或 Lossless Scaling 3.1。這三個 Lossless Scaling 選項皆使用 Steam 上的 `lsfg-vk` 版本：Panel 會在需要時自動設定、等待下載，並將原本透過 Mako 使用 Lossless Scaling 4 的遊戲轉移至 lsfg-vk。Mako 5.9 使用自家模型，不依賴 Lossless Scaling。HUD 可顯示影格生成器名稱、倍率與遊戲基礎 FPS。
[OptiScaler 0.9.5 版本說明](https://github.com/optiscaler/OptiScaler/releases/tag/v0.9.5)
在 Linux 上，支援 Vulkan 遊戲方案的設定檔會在「進階（Advanced）」中提供「原生 Vulkan（Native Vulkan）」。這是使用可用 Vulkan 驅動程式的實驗性選項，關閉即可還原為 D3D12 橋接。
若你的啟動選項已啟用 GE-Proton 的 FSR 4 或影格生成，Panel 會保留這些設定，直到你確認取代為止。移除升頻器時，只要你未曾修改過，Panel 便會還原先前取代的設定。
選擇已安裝的遊戲即可設定升頻與影格生成。清單亦能辨識安裝於其他 Steam 遊戲庫資料夾中的遊戲。
在 Linux 上，若找不到遊戲資料夾，請選擇**手動選擇 .exe（Choose .exe manually）**，並在該遊戲的 Steam 遊戲庫中選取執行檔。
在 HDR 螢幕上，遊戲搭配任何影格生成器時皆會保留 HDR。若偏好 SDR，請在遊戲頁面關閉「HDR」。
若 Lossless Scaling 的安裝檔案部分遺失，「修復（Repair）」會在保留遊戲設定檔的情況下修復安裝。
Panel 使用獨立的 Lossless Scaling 複本，不會更動其他工具的設定。同時也支援 Heroic 與 Lutris 遊戲。若有其他工具修改了啟動選項，當你開啟該遊戲頁面時，Panel 會將其還原。

在採用 x86-64 Proton 的 Steam 上，Panel 會為支援版本的《Monster Hunter: World》與《Digimon Story Time Stranger》設定 FSR 4.1.2。在《Digimon》中，請透過 **Home → DigimonDLSS → Mode** 變更畫質。在《艾爾登法環（Elden Ring）》中，匯入 [ERSS 6.2.0 壓縮檔](https://www.patreon.com/huutaiii/posts/erss-v6-free-for-125972766) 即可在離線模式下使用 FSR 與影格生成，按 **F1** 開啟設定。

**Windows 版《惡靈古堡 4 重製版（Resident Evil 4 Remake）》**。請先關閉遊戲，並在啟用升頻前於遊戲頁面選擇 [UpscalerBasePlugin 1.1.2 ZIP](https://www.nexusmods.com/site/mods/502?tab=files&file_id=2293)。在遊戲內停用 FSR 2。若要變更畫質，請先關閉遊戲、在 Panel 中選擇預設檔，然後重新啟動遊戲。

**Proton 版《俠盜獵車手 IV：完全版（GTA IV: The Complete Edition）》**。在組建 14009960 中，於「升頻器」開啟 DLSS-IV。Panel de Control 會安裝 DLSS-IV 1.3.0 以及支援 FSR 與 Vulkan 的 FusionFix 5.1.2。請從乾淨的遊戲資料夾開始安裝，並保持關閉 FusionFix 的反鋸齒功能。Mako 為選用項目。

**Proton 版《MHGU Recomp》**。將 Windows 組建的 `mhgurecomp.exe` 新增為非 Steam 遊戲、透過 Proton 執行，並在其頁面開啟 FSR 4.1.2。Panel de Control 會下載 [FSR 4 模組](https://github.com/Huss3A/mhgurecomp-fsr4-module) 並告知 FSR 4 你所使用的 GPU。Linux 組建無法使用 FSR 4。同一頁面也可安裝 PixelCover 的 HD 材質包（高畫質材質與介面）：開啟該頁面並下載後，Panel 會將其放入 recomp 的 `mods` 資料夾中，無須執行其安裝程式。

**Proton 與 Windows 版《七龍珠 電光炸裂！ZERO（Sparking! ZERO）》**。在組建 26908194 中，請停用其他注入器，並從遊戲卡片下載 [DBSZ Upscaler 1.4.0 主 ZIP 檔](https://www.nexusmods.com/dragonballsparkingzero/mods/1551?tab=files&file_id=3903)。模組預設以 FSR 4 INT8 啟動。若需選用影格生成，請使用 **F5 → Enable Frame Generation**。

針對上述兩款遊戲，Panel de Control 會自動加入所需的 Steam 啟動選項，並在停用模組時僅移除自行加入的項目。若已有現成安裝，請在遊戲關閉狀態下開啟遊戲卡片。

**Proton 版《戰鎚 40K：行商浪人（Rogue Trader）》**。請先啟動遊戲一次再關閉。在組建 27392449 中，開啟 EnhancedGraphics 2.2。Panel de Control 會下載該模組與 NVIDIA DLL 並設定所選的升頻器。Prefix 必須位於遊戲的 Steam 遊戲庫中。可透過 **Ctrl+F10 → EnhancedGraphics → DLSS** 調整畫質。升頻器與模組可分別停用。

在 Radeon RX 9000 上，Panel 會優先使用 FSR 4.1.2 FP8；若失敗則可改選 INT8。若要使用 **DittoSR 0.7.1**，請選擇其 OptiScaler 項目。Panel 會等待 DittoSR 確認已處理一個影格後，才回報為啟用狀態。

在 Linux 上搭配 Mako 5.5 時，可針對每款遊戲選擇鮮豔度（Vibrance）、清晰度（Clarity）、懷舊棕（Sepia）或黑白（Black and white）。變更效果前請先關閉遊戲。

在 Linux 上，若已有其他應用程式為該遊戲建立 Mako 設定，Panel de Control 會將自己的設定分開儲存。在 Windows 上，當你選擇另一個資料夾中的執行檔時，Panel de Control 會在移除先前的 OptiScaler 安裝前先驗證新安裝。在 DLL 模式下，選擇執行檔會保留已安裝的函式庫。

在 Linux 上使用 XeFG 時，若執行時期回報的上限低於所選倍率，遊戲內檢視會顯示該上限。Windows 版《Killer Instinct》會保留其內建的 FSR 2，Panel de Control 會將替換選項交由玩家自行決定。診斷功能可辨識被拒絕的材質與遺失的動態向量。

🧹 **清理（Cleanup）。** 查看遊戲的著色器快取（Shader Cache）與 Prefix 佔用了多少空間，並在瞬間釋放儲存空間。

🌄 **環境（Ambient）。** 為首頁設定專屬背景，並內建音樂、廣播、YouTube、Twitch 與電視播放器，讓你在遊玩時持續播放。下方有更詳細的介紹。

✨ **主題（Themes）。** 直接從 Panel 安裝與更新主題，由裡到外徹底改變 Steam 的外觀。Cromo 卡片可顯示封面輪播，並說明如何開始遊戲或開啟詳細資訊。處於搶先體驗階段的主題會顯示 Early 標籤，並從其 zip 檔安裝。支援的主題可在螢幕上顯示你的掌機型號。
在支援的主題中，**遊戲詳細資訊（Game details）**整合了各遊戲頁面可顯示的內容設定。
若 Cromo 的封面切換時沒有滑動效果，或 Duo 的選單與載入畫面呈現靜止狀態，請開啟主題中的防護圖示（shield），檢查 Steam 是否偵測到減少動態效果。
Panel 可避免在透過 Decky 啟用 Duo 後返回快速存取選單時出現黑畫面。搭配 Duo 0.9.0 時，在套用外觀變更期間也能維持首頁掛載狀態。

🎮 **控制器（測試版）（Controllers (beta)）。** 透過 Handheld Daemon 與 InputPlumber 進行按鍵重新對應。在已安裝 InputPlumber 但未啟用的 Steam Deck 上，可全域或針對單一遊戲將螢幕擷取或按鍵指派給 L4、L5、R4 與 R5。若 Steam Input 已使用該按鍵，兩項動作可能會同時執行。
在 Zotac Zone 上，Panel 也能從 InputPlumber 0.78.0 與 0.79.0 的按鍵對應表中識別左側背鍵（left paddle）。
在執行 SteamOS 的 Legion Go 2 上，若 InputPlumber 在開機時遺失控制器且耗盡重試次數，Panel 可在沒有遊戲執行的手把模式下重新啟動該服務一次。

🟪 **配件（Accessories）。** 若你的 Steam Machine 裝有 JSAUX PIXEL 面板，無須安裝其他軟體即可透過 Panel 直接控制：時鐘、動態藝術、正在遊玩遊戲的封面與統計資料、所在城市的即時天氣、會對你的操作做出反應的電子寵物，以及可用控制器自行創作與製作動畫的繪圖模式。動畫會直接在顯示器上獨立運作，幾乎不佔用系統記憶體。目前為實驗性功能。

🧩 **隨心所欲（Your way）。** 重新排序與隱藏分頁、建立專屬檢視頁面，並選擇強調色。所有操作皆支援控制器，且更新會自動出現在快速存取選單中。

## 📺 環境（Ambient）

將你的照片、影片或遊戲美術圖設為首頁背景，當游標停留在某款遊戲上時播放其原聲帶或預告片，並自行決定以哪一項為主。若遊戲封面不夠清晰，可自由調整背景模糊、變暗或加上暗角效果。

若預告片播放失敗，環境功能會恢復播放可用的音樂並重試影片，無須你切換到其他遊戲。

若你先前選擇保留某個主題的背景，**仍然顯示我的背景（Show mine anyway）**可讓環境功能接管背景顯示，同時保留你原本的圖片與設定。
若首頁載入較慢，環境功能會自動重試顯示你釘選的背景。

它同時也是一款全能播放器：支援本機音樂、世界地圖上的全球網路廣播電台、YouTube、Twitch，以及透過 M3U 清單播放的電視頻道。將內容加入佇列、選擇重複或隨機播放，並透過可用手把操作的迷你播放器帶進遊戲中。若 Steam 移除了迷你播放器，手把控制權會回到 Steam，而播放仍會繼續。為了省去用十字鍵輸入網址的麻煩，只要用手機掃描 QR Code 即可從手機傳送連結。

該功能預設為關閉，因此在你開啟之前，Steam 會維持原本的樣子。這支[影片](https://youtu.be/tSKquRbJgeg)展示了實際運作效果。

## 📱 同樣支援 ARM

Panel 不僅限於 PC。透過 Armada，它也能在 ARM 主機上運作，自動辨識機型與晶片，並只顯示該硬體允許調整的項目。這支[影片](https://youtu.be/1BHufGK6nbo)有逐步的安裝教學。

電源轉盤可同步或分別調整 CPU 與 GPU：若某款遊戲較吃重顯示卡效能，你可以調低 CPU 並讓 GPU 維持高頻運作。

如果你擁有 AYN Thor，Panel 還能在你使用上方螢幕遊玩時，將下方螢幕作為觸控板使用。

## 🪟 同樣支援 Windows

Panel 正以搶先體驗版的形式登陸 Windows，提供 Xbox Game Bar 小工具與獨立應用程式兩種形式。主題功能已可在 Steam Big Picture 中運作，就跟在 Linux 上一樣無須 CSS Loader：直接從 Panel 本身安裝、啟用並微調即可。鍵盤主題可自訂 Steam 的螢幕鍵盤樣式，Windows 則保留其原有的觸控鍵盤。其餘分區會顯示裝置回報的數據，並將陸續開放更多功能。在「主題」中可挑選 Panel 本身的外觀：玻璃（Glass）、儀表（Instrument）或編輯（Editorial）。如果遇到任何不如預期的狀況，可從「設定」傳送問題回報給我。
安裝程式內含 PawnIO，用於讀取處理器感測器數據。

在 **HUD** 中，啟用疊加層並開啟編輯器即可挑選範本、變更樣式或建立自己的設計。在遊戲過程中可透過鍵盤或控制器快速鍵將其隱藏。FPS、影格時間（frame time）與 1% low 數據皆來自遊戲的 DXGI 呈現（presentations）。若要在全螢幕下看到 HUD，請使用無邊框視窗模式。

在**設定 → 更新（Settings → Updates）**中，你可以閱讀版本說明並安裝最新版本，且不會遺失個人設定。每日檢查更新為選用功能，何時安裝完全由你決定。

在 Big Picture 中使用 Cromo 時，按一下 Xbox 按鈕可開啟 Game Bar，連按兩下則開啟 Steam 選單。在遊戲中連按兩下可開啟暫停選單。

## 🕹️ 支援裝置

我在家裡擁有的機器上親自測試每項功能：**Steam Deck LCD 與 OLED、ROG Ally、ROG Ally X、ROG Xbox Ally X、Legion Go、Legion Go S、Legion Go 2 與 MSI Claw 8 AI+**，以及 ARM 裝置上的 **AYN Thor、AYN Odin 3、AYN Odin 2 Portal、Retroid Pocket 5、Retroid Pocket Nova 與 Anbernic RG Cube**。

此外還有許多裝置獲得了支援：OneXFly Apex、GPD Win 5、GPD Win Max 3、GPD Win 4、GPD Win Mini、AOKZOE A1X、ROG Xbox Ally X20、MSI Claw A8、MSI Claw 7 AI+、MSI Claw A1M、MSI Claw 8 EX AI+、Acer Predator Atlas 8、OneXPlayer X2 Mini Pro 等多款機型，甚至包含桌上型 PC、Steam Machine 與執行 Linux 的 PS5。如果你的裝置不在清單上，Panel 會自動偵測該裝置可控制的項目並顯示給你。

在 Linux 上，Panel 可辨識 **AYANEO FLIP 1S DS**，並在核心透過 `ayaneo_ec` 提供資訊時顯示風扇 RPM。全新安裝時 TDP 控制預設為啟用；更新時則會保留「設定」中儲存的偏好設定。請一次僅使用單一 TDP 管理工具。Auto-TDP 與低電量 TDP 維持（hold）擁有各自獨立的設定；當 Auto-TDP 啟用時，維持功能會暫停作用。
Panel 使用未經修改的 RyzenAdj，並在電池與插電模式下將其 STAPM、fast PPT 與 slow PPT 目標上限限制為 25 W。在接管控制權前，它會儲存讀取到的精確上限值，即使超過 25 W 也能還原。若電源來源變更或無法確認，Panel 在重新確認原始電源來源前不會寫入已儲存的上限值。此機制還原的是先前快照，而非出廠預設值。
CPU、GPU 與風扇控制權仍保留給系統或你原本使用的工具。

## 📦 安裝方式

在已安裝 [Decky Loader](https://decky.xyz/) 的情況下：

1. 從[最新版本頁面](https://github.com/Hooandee/panel-de-control/releases/latest)下載 `Panel de Control.zip`。
2. 在 Decky 中前往**開發者模式 → 從 ZIP 安裝外掛程式（Developer Mode → Install Plugin from ZIP）**並選擇該檔案。

當有新版本推出時，快速存取選單中會出現通知。選擇**稍後再說（Later）**可將通知隱藏至下次版本發布為止。你隨時都能從**設定（Settings）**進行更新。

## 💬 錯誤回報與建議

如果遇到問題或覺得缺少什麼功能，最快的方式是直接從 Panel 內的**設定 → 傳送回報（Settings → Send a report）**告訴我。你可以回報問題或提出建議，Panel 只會附上我用來釐清問題所需的裝置技術資訊，絕不包含任何個人隱私資料。你也可以直接在 GitHub 上開啟 [issue](https://github.com/Hooandee/panel-de-control/issues)。
撰寫回報時，可選擇受影響的區域，包含 **UI / 介面（UI / Interface）**。

如果你擁有我手邊沒有的裝置，你的回報將是幫助我打磨外掛的最大助力。

## 🔒 隱私權

用於調整建議的學習資料僅儲存在你的本機裝置上，你可在「設定」中關閉學習功能或清除資料。

**設定 → 使用狀況分析（Settings → Usage analytics）**預設為開啟。Panel de Control 會將功能使用情況、執行結果、錯誤訊息、裝置型號、作業系統、版本號、主題以及是否有遊戲執行中傳送至 PostHog（歐盟）。
若使用如 Duo 等主題，亦會傳送你開啟了主題的哪些部分以及變更了哪些選項，每項每日最多傳送一次。安裝識別碼（installation ID）會連結各個工作階段，讓支援團隊能將其與你提交的回報比對。在可用情況下，回報會參照自 Panel 啟動以來最後一次傳送的工作階段。遊戲名稱、回報文字與螢幕錄影皆不會傳送至 PostHog。關閉分析功能會捨棄佇列中的事件並停止傳輸。若儲存設定失敗，該次工作階段期間仍會停止傳輸；請在重新啟動前重試儲存。

在 Decky 上，分析資料包含操作耗時，以及（若可取得）TDP、啟用核心數、自動 TDP、音訊、CPU Boost 與 SMT 的先前值、要求值與實測值。
Panel de Control 會將操作記錄群組於本機 JSONL 檔案中，每 15 分鐘傳送一次批次，或在情境變更、批次達到 128 KB 或發生緊急失敗時提早傳送。
待傳送的批次在重新開機後仍會保留，確認送達後即會移除。在處理佇列期間，超過七天的批次會被捨棄，且佇列大小上限會維持在 5 MB。

若你在 JSAUX PIXEL 顯示器上啟用天氣場景，Panel 會在該場景顯示期間向 Open-Meteo 查詢你所選城市的天氣資訊。
若你在選擇城市時按下「使用我的位置（Use my location）」，Panel 會僅該次向 ipwho.is 查詢與你 IP 對應的大略城市位置。

> [!WARNING]
> Panel 以 root 權限執行，並會變更電源功耗、溫控與韌體設定。雖然設計上已力求安全容錯，但使用本工具仍須自行承擔風險，且不附帶任何擔保。

## ❤️ 致謝

Panel de Control 誕生於我使用 Aarron Lee 開發的 [SimpleDeckyTDP](https://github.com/aarron-lee/SimpleDeckyTDP) 之後。是它激勵我打造一個規模更大的作品，而自那時起，Panel 便走出了屬於自己的道路。

同時感謝掌機社群無私分享的一切，特別是
[Handheld Daemon](https://github.com/hhd-dev/hhd)、[PowerControl](https://github.com/mengmeet/PowerControl)、
[Fantastic](https://git.ngram.ca/NG-SD-Plugins/Fantastic)、[PowerTools](https://git.ngni.us/NG-SD-Plugins/PowerTools)、
[RyzenAdj](https://github.com/FlyGoat/RyzenAdj)、[decky-steamgriddb](https://github.com/SteamGridDB/decky-steamgriddb)
以及承載這一切運作的 [Decky Loader](https://decky.xyz/)。授權詳情請參閱 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 授權條款

[GPL-3.0](LICENSE) © Hooandee。如果你發現安全性漏洞，請依照[安全性政策（security policy）](SECURITY.md)私下通知我。
