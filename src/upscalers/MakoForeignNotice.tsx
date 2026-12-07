import type { FC } from "react";
import { LuArrowLeftRight, LuTriangleAlert } from "react-icons/lu";
import { useI18n } from "../i18n";
import { Notice } from "./parts";

export const MakoForeignNotice: FC<{ hdr?: boolean }> = ({ hdr }) => {
  const { t } = useI18n();
  return <Notice icon={hdr ? <LuTriangleAlert size={16} /> : <LuArrowLeftRight size={16} />} tone={hdr ? "warn" : undefined}>
    {t("up.mako.foreign") + (hdr ? " " + t("up.mako.foreignHdr") : "")}
  </Notice>;
};
