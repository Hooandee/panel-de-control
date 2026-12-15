import { FC, ReactNode } from "react";

import { theme } from "../theme";
import { QamAction } from "./QamAction";
import { segmentItemStyle } from "./segmented";

interface Props {
  label: string;
  icon: ReactNode;
  onPress: () => void;
  part?: string;
  dimmed?: boolean;
}

/** A full-width secondary action drawn as an outlined row, for an action that starts something away from the menu. */
export const OutlineAction: FC<Props> = ({ label, icon, onPress, part, dimmed = false }) => (
  <QamAction onPress={onPress} label={label} part={part}
    style={{ ...segmentItemStyle(false), gap: theme.space.sm, padding: `${theme.space.sm}px ${theme.space.md}px`, boxShadow: `inset 0 0 0 1px ${theme.color.outline}`, color: theme.color.textPrimary, opacity: dimmed ? 0.4 : 1 }}>
    {icon}
    {label}
  </QamAction>
);
