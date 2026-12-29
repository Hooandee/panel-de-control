import type { FC } from "react";
import { createPortal } from "react-dom";

import { useQamSideHost } from "../../platform/useQamSideHost";
import { useI18n } from "../../i18n";
import { NowPlaying } from "./NowPlaying";
import { useAmbient } from "./useAmbient";

const HOST_ID = "pdc-ambient-qam-player";
const WIDTH_PX = 300;

/** Mini player beside the QAM. */
export const QamSidePlayer: FC = () => {
  const { runtime, snapshot } = useAmbient();
  const { t } = useI18n();
  const { host, right } = useQamSideHost(HOST_ID, WIDTH_PX);

  const settings = snapshot?.state?.settings;
  const player = snapshot?.player;
  const show = !!runtime && !!host && right !== null && settings?.music.qamPlayer !== false && !!player?.track && !(player.video && !snapshot?.videoCollapsed) && !snapshot?.pageOpen;
  if (!show || !runtime || !player || !host || right === null) return null;
  const busy = player.status === "playing" || player.status === "loading" || player.status === "retrying";

  return createPortal(
    <div style={{ position: "fixed", zIndex: 2147483000, bottom: 18, right, width: WIDTH_PX }}>
      <NowPlaying
        compact
        touchOnly
        inGame={!!snapshot?.inGame}
        player={player}
        onToggle={() => (busy ? runtime.pauseMusic() : runtime.resumeMusic())}
        onNext={() => runtime.nextTrack()}
        onPrevious={() => runtime.previousTrack()}
        onVolume={(v) => runtime.setVolume(v)}
        onSeek={(f) => runtime.seekFraction(f)}
        favorite={runtime.isFavoriteTrack()}
        onFavorite={runtime.canFavoriteTrack() ? () => runtime.toggleFavoriteTrack() : undefined}
        videoShown={player.video && !snapshot?.videoCollapsed}
        onVideo={runtime.canShowVideo() ? () => runtime.toggleVideo() : undefined}
      />
      <div
        role="button"
        onClick={() => runtime.startOverlayControl()}
        style={{ marginTop: -4, textAlign: "right", fontSize: 11, fontWeight: 600, color: "rgba(255,255,255,0.8)", textShadow: "0 1px 6px rgba(0,0,0,0.6)", cursor: "pointer" }}
      >
        {t("ambient.overlay.leftHint")}
      </div>
    </div>,
    host,
  );
};
