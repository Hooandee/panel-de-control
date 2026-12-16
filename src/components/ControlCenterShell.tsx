import { ErrorBoundary, Focusable, NavEntryPositionPreferences, PanelSection, PanelSectionRow } from "@decky/ui";
import { createThemeNavigationAccess } from "../themes/runtime/navigationAccess";

import { ReportingBoundary } from "./ReportingBoundary";
import { useEffect, useLayoutEffect, useRef, useState } from "react";

import type { DeviceInfo, LearningStatus, UpdateInfo } from "../api";
import { PINNED_TAB } from "../customize/manifest";
import { isViewTabId } from "../customize/views";
import { useI18n } from "../i18n";
import { focusState } from "../navigation/refocusWhenRemoved";
import { resolveShellState } from "../sections/shellNavigation";
import { setShellMode, type ShellMode, useShellMode } from "../sections/shellMode";
import { trackProductEvent } from "../system/productAnalytics";
import type { SectionDef } from "../sections/types";
import { useShoulderNav } from "../sections/useShoulderNav";
import { theme } from "../theme";
import { UpdateNotice } from "../updater/UpdateNotice";
import type { UpdateStatus } from "../updater/useUpdate";
import { AlertDot } from "../updater/AlertDot";
import { Dashboard } from "./Dashboard";
import { DeviceHeader } from "./DeviceHeader";
import { FocusRoot } from "./FocusRoot";
import { LearningBanner } from "./LearningBanner";
import { ShellHeader } from "./ShellHeader";
import { SectionBackContext, type SectionBackOverride } from "./sectionBack";
import { TabsModeHeader } from "./TabsModeHeader";

export interface ControlCenterShellProps {
  device: DeviceInfo;
  gameName: string | null;
  learning: LearningStatus | null;
  sections: SectionDef[];
  activeId: string;
  showHome: boolean;
  showDeviceHeader: boolean;
  hasUpdate: boolean;
  updateInfo?: UpdateInfo | null;
  updateStatus?: UpdateStatus;
  initialMode?: ShellMode;
  onSelectSection: (id: string) => void;
  onViewChange?: (mode: ShellMode, activeId: string | null) => void;
}

function resetNearestVerticalScroller(element: HTMLElement | null): void {
  if (!element) return;
  const qamViewport = element.closest<HTMLElement>("[id^='quickaccess_content_']");
  if (qamViewport) {
    qamViewport.scrollTop = 0;
    return;
  }
  const view = element.ownerDocument.defaultView;
  for (let current = element.parentElement; current; current = current.parentElement) {
    const overflowY = view?.getComputedStyle(current).overflowY || current.style.overflowY;
    const canScroll = current.scrollTop > 0 || current.scrollHeight > current.clientHeight;
    if ((overflowY === "auto" || overflowY === "scroll" || overflowY === "overlay") && canScroll) {
      current.scrollTop = 0;
      return;
    }
  }
}

const gamepadNavigation = createThemeNavigationAccess();
const ENTRY_FOCUS_FALLBACK_MS = [60, 160, 400] as const;

function focusShellDestination(surface: HTMLElement, mode: ShellMode, activeId: string | null): void {
  const controls = 'button,input,select,textarea,[role="button"],[tabindex="0"]';
  const eligible = (element: HTMLElement) => element.getClientRects().length > 0
    && !element.closest('[hidden],[aria-hidden="true"],[aria-disabled="true"],:disabled')
    && (!element.matches('[tabindex="0"]') || element.matches('button,input,select,textarea,[role="button"]') || !element.querySelector(controls));
  const cards = Array.from(surface.querySelectorAll<HTMLElement>('[data-testid="dashboard-card"]')).filter(eligible);
  const body = surface.querySelector('[data-testid="section-body"]');
  const firstControl = (root: Element | null) => Array.from(root?.querySelectorAll<HTMLElement>(controls) ?? []).find(eligible);
  const target = mode === "home"
    ? cards.find((card) => card.dataset.sectionId === activeId) ?? cards[0]
    : firstControl(body) ?? firstControl(surface);
  if (target) gamepadNavigation.focus(target);
}

export function ControlCenterShell({
  device,
  gameName,
  learning,
  sections,
  activeId,
  showHome,
  showDeviceHeader,
  hasUpdate,
  updateInfo = null,
  updateStatus = "idle",
  initialMode,
  onViewChange,
  onSelectSection,
}: ControlCenterShellProps) {
  const { t, lang } = useI18n();
  const shellSurface = useRef<HTMLDivElement>(null);
  const pendingFocus = useRef<{ mode: ShellMode; previousFocus: Element | null } | null>(null);
  const shellMounted = useRef(false);
  const storedMode = useShellMode();
  const [entryMode, setEntryMode] = useState<ShellMode | undefined>(initialMode);
  const [dashboardOrigin, setDashboardOrigin] = useState<string | null>(null);
  const [backOverride, setBackOverride] = useState<SectionBackOverride | null>(null);
  const ids = sections.map((section) => section.id);
  const resolved = resolveShellState(entryMode ?? storedMode, activeId, ids, showHome);
  const active = resolved.activeId
    ? sections.find((section) => section.id === resolved.activeId)
    : undefined;
  const Active = active?.Component;
  const learningScope = resolved.mode === "home" ? [] : active?.learningTags ?? [];

  useLayoutEffect(() => {
    if (!entryMode) return;
    if (storedMode !== entryMode) setShellMode(entryMode);
    setEntryMode(undefined);
  }, [entryMode, storedMode]);

  useEffect(() => {
    if (storedMode !== resolved.mode) setShellMode(resolved.mode);
    if (resolved.activeId && resolved.activeId !== activeId) {
      onSelectSection(resolved.activeId);
    }
  }, [activeId, onSelectSection, resolved.activeId, resolved.mode, storedMode]);

  useEffect(() => {
    onViewChange?.(resolved.mode, resolved.activeId);
  }, [onViewChange, resolved.mode, resolved.activeId]);

  const viewed = resolved.mode === "home" ? "home" : resolved.activeId;
  useEffect(() => {
    if (viewed) trackProductEvent("section_viewed", isViewTabId(viewed) ? "custom" : viewed);
  }, [viewed]);

  const sectionViewKey = resolved.mode === "home"
    ? null
    : `${resolved.mode}:${resolved.activeId ?? ""}`;

  useLayoutEffect(() => {
    const mounting = !shellMounted.current;
    shellMounted.current = true;
    const request = pendingFocus.current?.mode === resolved.mode ? pendingFocus.current : null;
    pendingFocus.current = null;
    const surface = shellSurface.current;
    const doc = surface?.ownerDocument;
    const view = doc?.defaultView;
    if (!surface || !doc || !view) return;
    const reset = () => {
      if (sectionViewKey && surface.isConnected) resetNearestVerticalScroller(surface);
    };
    // Mounting happens while Steam builds the QAM tab: the frame below resets before paint
    // without forcing a layout in the middle of that work.
    if (!mounting) reset();
    let cancelled = false;
    let entryFocus: Element | null = null;
    const frame = view.requestAnimationFrame(() => {
      if (cancelled || !surface.isConnected) return;
      reset();
      if (!request || doc.visibilityState === "hidden") return;
      const currentFocus = doc.querySelector(".gpfocus");
      if (currentFocus && currentFocus !== request.previousFocus && !surface.contains(currentFocus)) return;
      focusShellDestination(surface, resolved.mode, dashboardOrigin);
    });
    // Steam assigns entry focus itself; opening straight into a remembered section can
    // leave it with none, and then the section takes it.
    const recoverEntry = (allowMissing: boolean) => {
      if (cancelled || !surface.isConnected || doc.visibilityState === "hidden") return;
      const state = focusState(doc);
      if (state === "ghost" || (allowMissing && sectionViewKey && state === "none")) {
        focusShellDestination(surface, resolved.mode, dashboardOrigin);
      }
    };
    // Entering from the sidebar can focus Decky's hidden back button long after mount.
    const deckyPanel = surface.closest(".pdc-root")?.parentElement?.closest(".Focusable");
    const back = deckyPanel?.querySelector(":scope > .Focusable > button.DialogButton");
    let sidebarFallback: number | undefined;
    const observer = back && new view.MutationObserver(() => {
      view.clearTimeout(sidebarFallback);
      // Give a closing modal the same chance to restore its opener as on initial entry.
      if (back.classList.contains("gpfocus")) {
        sidebarFallback = view.setTimeout(() => recoverEntry(false), ENTRY_FOCUS_FALLBACK_MS[0]);
      }
    });
    if (back && observer) observer.observe(back, { attributes: true, attributeFilter: ["class"] });
    // Early checks leave a missing focus to Steam, which may still assign it.
    const fallbacks: number[] = [];
    // Late cards can push the initial slider below the QAM without a focus change.
    const viewport = sectionViewKey && surface.closest<HTMLElement>("[id^='quickaccess_content_']");
    const checkLayout = () => {
      if (!viewport || cancelled || doc.visibilityState === "hidden") return;
      const current = doc.querySelector(".gpfocus");
      if (!entryFocus && current && surface.contains(current)) entryFocus = current;
      if (!entryFocus || current !== entryFocus || viewport.scrollTop) return;
      const bounds = viewport.getBoundingClientRect();
      if (bounds.height && entryFocus.getBoundingClientRect().top >= bounds.bottom) {
        focusShellDestination(surface, resolved.mode, dashboardOrigin);
      }
    };
    const resize = viewport && view.ResizeObserver ? new view.ResizeObserver(checkLayout) : null;
    if (resize) {
      resize.observe(surface);
      fallbacks.push(view.setTimeout(() => resize.disconnect(), 2000));
    }
    if (viewport || !request) {
      ENTRY_FOCUS_FALLBACK_MS.forEach((delay, index) => {
        fallbacks.push(view.setTimeout(() => {
          if (!request) recoverEntry(index === ENTRY_FOCUS_FALLBACK_MS.length - 1);
          checkLayout();
        }, delay));
      });
    }
    return () => {
      cancelled = true;
      resize?.disconnect();
      observer?.disconnect();
      view.clearTimeout(sidebarFallback);
      view.cancelAnimationFrame(frame);
      fallbacks.forEach((timer) => view.clearTimeout(timer));
    };
  }, [sectionViewKey, resolved.mode, resolved.activeId]);

  useShoulderNav(
    resolved.mode === "home" ? [] : ids,
    resolved.activeId ?? "",
    onSelectSection,
  );

  const navigate = (mode: ShellMode) => {
    pendingFocus.current = { mode, previousFocus: shellSurface.current?.ownerDocument.querySelector(".gpfocus") ?? null };
    setShellMode(mode);
  };
  const goHome = () => {
    setDashboardOrigin(resolved.activeId);
    navigate("home");
  };
  const leaveDetail = () => {
    setDashboardOrigin(resolved.activeId);
    navigate(showHome ? "home" : "tabs");
  };
  const openDetail = (id: string) => {
    onSelectSection(id);
    navigate("detail");
  };
  const openSettings = () => {
    onSelectSection(PINNED_TAB);
    if (resolved.mode === "home") navigate("detail");
  };
  const tabsModeItems = sections.map((section) => ({
    id: section.id,
    icon: section.icon(section.id === resolved.activeId ? 17 : 13),
    label: section.label || t(section.labelKey),
    accent: section.accent,
    badge: section.id === PINNED_TAB ? <AlertDot show={hasUpdate} /> : undefined,
  }));

  return (
    <SectionBackContext.Provider value={{ shown: resolved.mode === "detail", set: setBackOverride }}>
    <PanelSection>
      <FocusRoot publishDocument>
        <Focusable
          ref={shellSurface}
          data-testid="shell-surface"
          data-pdc-view={resolved.mode === "home" ? "home" : active?.id}
          onCancel={resolved.mode === "detail" || (showHome && resolved.mode === "tabs") ? (event) => {
            event.stopPropagation();
            if (backOverride && resolved.mode === "detail") backOverride.onBack();
            else leaveDetail();
          } : undefined}
        >
          <PanelSectionRow>
            <div
              style={{
                display: "flex",
                flexDirection: "column",
                gap: theme.space.section,
                marginBottom: theme.space.card,
              }}
            >
              {showDeviceHeader && resolved.mode === "home" ? <DeviceHeader device={device} /> : null}
              {resolved.mode === "tabs" ? (
                <TabsModeHeader
                  items={tabsModeItems}
                  activeId={resolved.activeId ?? activeId}
                  showBack={showHome}
                  onBack={goHome}
                  onSelect={onSelectSection}
                  trailing={showDeviceHeader ? <DeviceHeader device={device} presentation={showHome ? "compact" : "full"} fullWidth={!showHome} /> : undefined}
                />
              ) : null}
              {resolved.mode === "detail" ? (
                <ShellHeader
                  onBack={backOverride?.onBack ?? leaveDetail}
                  backLabel={backOverride?.label ?? (showHome ? undefined : t("customize.home.tabs"))}
                  trailing={showDeviceHeader ? <DeviceHeader device={device} presentation="compact" /> : undefined}
                />
              ) : null}
              <LearningBanner
                gameName={gameName}
                status={learning}
                onOpenSettings={openSettings}
                scope={learningScope}
              />
              {resolved.mode !== "home" ? <UpdateNotice lang={lang} info={updateInfo} status={updateStatus} /> : null}
              {resolved.mode === "home" ? (
                <div data-testid="dashboard">
                  <Dashboard
                    sections={sections}
                    activeId={dashboardOrigin}
                    settingsBadge={<AlertDot show={hasUpdate} />}
                    onOpenSection={openDetail}
                  />
                </div>
              ) : null}
              {resolved.mode === "home" ? <UpdateNotice lang={lang} info={updateInfo} status={updateStatus} /> : null}
            </div>
          </PanelSectionRow>
          {resolved.mode !== "home" && active && Active ? (
            <ErrorBoundary key={active.id}>
              <ReportingBoundary where={`section:${active.id}`}>
                <Focusable
                  data-testid="section-body"
                  navEntryPreferPosition={NavEntryPositionPreferences.FIRST}
                  style={{ paddingBottom: theme.space.lg }}
                >
                  <Active />
                </Focusable>
              </ReportingBoundary>
            </ErrorBoundary>
          ) : null}
        </Focusable>
      </FocusRoot>
    </PanelSection>
    </SectionBackContext.Provider>
  );
}
