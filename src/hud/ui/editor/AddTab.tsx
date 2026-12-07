import { FC } from "react";
import { LuType } from "react-icons/lu";

import { InspectorGroup, ListRow, RowList } from "../../../components/editor";
import { useI18n } from "../../../i18n";
import { theme } from "../../../theme";
import { METRIC_GROUPS } from "../../core/catalog";
import type { Capabilities, MetricId } from "../../core/types";
import { METRIC_ICON } from "./metricIcons";

/** Metrics by kind, one per row with its glyph. Used to add a piece and, with `current`, to change what a piece shows. */
export const MetricPicker: FC<{ capabilities: Capabilities; full?: boolean; current?: MetricId; onPick: (metric: MetricId) => void; onText?: () => void }> = ({ capabilities, full, current, onPick, onText }) => {
  const { t } = useI18n();
  const reasonFor = (metric: MetricId) => (capabilities[metric] === false ? t("hud2.editor.add.unavailable") : full && !current ? t("hud2.editor.add.full") : undefined);
  return (
    <>
      {METRIC_GROUPS.map((group) => (
        <InspectorGroup key={group.id} label={t(`hud2.editor.add.${group.id}`)}>
          <RowList>
            {group.metrics.map((metric) => (
              <ListRow key={metric} label={t(`hud2.metric.${metric}`)} leading={METRIC_ICON[metric]} active={metric === current} reason={reasonFor(metric)} onPick={() => onPick(metric)} />
            ))}
          </RowList>
        </InspectorGroup>
      ))}
      {onText && (
        <InspectorGroup label={t("hud2.editor.add.text")}>
          <RowList>
            <ListRow label={t("hud2.editor.add.textPiece")} leading={<LuType />} reason={full ? t("hud2.editor.add.full") : undefined} onPick={onText} />
          </RowList>
        </InspectorGroup>
      )}
    </>
  );
};

export const AddTab: FC<{ capabilities: Capabilities; full: boolean; onAdd: (metric: MetricId) => void; onText: () => void }> = ({ capabilities, full, onAdd, onText }) => (
  <div style={{ display: "flex", flexDirection: "column", gap: theme.space.lg }}>
    <MetricPicker capabilities={capabilities} full={full} onPick={onAdd} onText={onText} />
  </div>
);
