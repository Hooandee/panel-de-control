import { FC } from "react";
import { DeviceInfo, isUnvalidated } from "../api";
import { useI18n } from "../i18n";
import { theme } from "../theme";

const DESKTOP_PC_KEY = "desktop_pc";

const hintKey = (device: DeviceInfo): string => {
  if (device.key === DESKTOP_PC_KEY) return "device.desktop.hint";
  return device.is_generic ? "device.generic.hint" : "device.experimental.hint";
};

export const DeviceHeader: FC<{
  device: DeviceInfo;
  presentation?: "full" | "compact";
  fullWidth?: boolean;
}> = ({ device, presentation = "full", fullWidth = false }) => {
  const { t } = useI18n();
  return (
    <div
      data-testid="device-pill"
      data-pdc-part="device-pill"
      style={{
        display: "inline-flex",
        alignItems: "center",
        alignSelf: "flex-start",
        gap: 6,
        width: fullWidth ? "100%" : "fit-content",
        maxWidth: "100%",
        minHeight: 24,
        padding: "3px 8px",
        borderRadius: theme.shape.chip,
        background: "rgba(255,255,255,0.04)",
        boxShadow: `inset 0 0 0 1px ${theme.color.outline}`,
        boxSizing: "border-box",
      }}
    >
      <span
        style={{
          minWidth: 0,
          color: theme.color.textPrimary,
          fontSize: theme.font.caption,
          fontWeight: 650,
          whiteSpace: "nowrap",
          overflow: "hidden",
          textOverflow: "ellipsis",
        }}
      >
        {t("device.detected", {
          name: device.key === DESKTOP_PC_KEY ? t("device.desktop.name") : device.display_name,
        })}
      </span>
      {presentation === "full" ? (
        <>
          <span aria-hidden="true" style={{ color: theme.color.textMuted, fontSize: 9 }}>•</span>
          <span
            style={{
              flexShrink: 0,
              color: theme.color.textMuted,
              fontSize: 9,
              fontWeight: 650,
              letterSpacing: "0.05em",
              textTransform: "uppercase",
              whiteSpace: "nowrap",
            }}
          >
            {device.chip}
          </span>
        </>
      ) : null}
      {isUnvalidated(device) && (
        <span
          role="img"
          aria-label={t(hintKey(device))}
          title={t(hintKey(device))}
          style={{
            width: 6,
            height: 6,
            flexShrink: 0,
            borderRadius: theme.shape.round,
            background: theme.color.warn,
          }}
        />
      )}
    </div>
  );
};
