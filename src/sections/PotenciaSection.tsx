import { FC } from "react";

import { SectionView } from "../customize/blocks";
import { useDesktopState } from "../desktop/useDesktop";
import { desktopUiActive } from "../desktop/presentation";
import { PotenciaProviderMount } from "./providerMounts";

const CORE_BLOCK = ["tdp"];

export const PotenciaSection: FC = () => {
  const desktopMode = desktopUiActive(useDesktopState().state);
  return (
    <PotenciaProviderMount>
      <SectionView sectionId="power" desktopMode={desktopMode} lead={desktopMode ? undefined : CORE_BLOCK} />
    </PotenciaProviderMount>
  );
};
