import {
  FC,
  PropsWithChildren,
  ReactNode,
  useLayoutEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";

import {
  claimQamSurface,
  getActiveQamSurface,
  subscribeActiveQamSurface,
} from "./qamSurfaceLease";

interface QamPanelCapabilities {
  ResizeObserver?: unknown;
  IntersectionObserver?: unknown;
}

interface QamPanelGateProps extends PropsWithChildren {
  lifecycle: AbortSignal;
  fallback?: ReactNode;
  surfaceId?: string;
}

// Ancestor overflow can suppress IntersectionObserver updates after vertical clipping.
const RETAINED_TAB_CHECK_MS = 100;
// Fractional Steam UI scales snap the scroll clip and the host to different subpixels.
const SETTLED_EDGE_TOLERANCE_PX = 1;
const SETTLE_THRESHOLDS = [0, 0.99, 0.995, 0.999, 1];

interface HorizontalBounds {
  left: number;
  right: number;
}

function overlapsHorizontally(rect: DOMRect, bounds: HorizontalBounds): boolean {
  return rect.left < bounds.right && rect.right > bounds.left;
}

function settledHorizontally(entry: IntersectionObserverEntry): boolean {
  return entry.isIntersecting
    && entry.intersectionRect.width > 0
    && entry.intersectionRect.width
      >= entry.boundingClientRect.width - SETTLED_EDGE_TOLERANCE_PX;
}

export function canGateQamPanel(host: QamPanelCapabilities = window): boolean {
  return typeof host.ResizeObserver === "function"
    && typeof host.IntersectionObserver === "function";
}

export const QamPanelGate: FC<QamPanelGateProps> = ({
  children,
  lifecycle,
  fallback = null,
  surfaceId = "pdc:panel",
}) => {
  const hostRef = useRef<HTMLDivElement>(null);
  const surfaceToken = useRef(Symbol(surfaceId));
  const [mode, setMode] = useState<"hidden" | "content" | "fallback">("hidden");
  const activeSurface = useSyncExternalStore(
    subscribeActiveQamSurface,
    getActiveQamSurface,
    getActiveQamSurface,
  );
  const wantsLease = mode === "content" || (mode === "fallback" && fallback !== null);

  useLayoutEffect(() => {
    if (!wantsLease) return;
    return claimQamSurface(surfaceId, surfaceToken.current);
  }, [surfaceId, wantsLease]);

  useLayoutEffect(() => {
    const host = hostRef.current;
    const doc = host?.ownerDocument;
    if (!host || !doc) {
      setMode("hidden");
      return;
    }

    let resize: ResizeObserver | null = null;
    let intersection: IntersectionObserver | null = null;
    let settled = false;
    let intersectionReported = false;
    let retainedDuringScroll = false;
    let visibleHorizontalBounds: HorizontalBounds | null = null;
    let retentionPoll: number | null = null;
    let retentionFrame: number | null = null;
    let retentionRead: number | null = null;
    let gated = false;
    let stopped = false;
    const stopRetentionPoll = () => {
      const view = doc.defaultView;
      if (retentionPoll !== null) view?.clearInterval(retentionPoll);
      if (retentionFrame !== null) view?.cancelAnimationFrame(retentionFrame);
      if (retentionRead !== null) view?.clearTimeout(retentionRead);
      retentionPoll = null;
      retentionFrame = null;
      retentionRead = null;
    };
    const canRetainAtCurrentPosition = () => {
      const rect = host.getBoundingClientRect();
      return visibleHorizontalBounds !== null
        && rect.width > 0
        && rect.height > 0
        && overlapsHorizontally(rect, visibleHorizontalBounds);
    };
    const visibleFromLayout = () => {
      const rect = host.getBoundingClientRect();
      const width = doc.documentElement.clientWidth || doc.defaultView?.innerWidth || 0;
      return width > 0
        && rect.width > 0
        && rect.height > 0
        && overlapsHorizontally(rect, { left: 0, right: width });
    };
    const refresh = () => {
      if (stopped) return;
      if (lifecycle.aborted || doc.visibilityState !== "visible") {
        retainedDuringScroll = false;
        stopRetentionPoll();
        setMode("hidden");
        return;
      }
      if (!gated) {
        setMode("fallback");
        return;
      }
      const rect = host.getBoundingClientRect();
      setMode(
        (settled || retainedDuringScroll) && rect.width > 0 && rect.height > 0
          ? "content"
          : "hidden",
      );
    };
    const pollRetainedPosition = () => {
      const nextRetained = canRetainAtCurrentPosition();
      if (nextRetained === retainedDuringScroll) return;
      retainedDuringScroll = nextRetained;
      if (!nextRetained) stopRetentionPoll();
      refresh();
    };
    // Reading geometry mid-update forces a layout while Steam mounts a QAM tab; read after the frame lays out.
    const readAfterFrame = () => {
      const view = doc.defaultView;
      if (!view || retentionFrame !== null || retentionRead !== null) return;
      retentionFrame = view.requestAnimationFrame(() => {
        retentionFrame = null;
        retentionRead = view.setTimeout(() => {
          retentionRead = null;
          pollRetainedPosition();
        }, 0);
      });
    };
    const startRetentionPoll = () => {
      const view = doc.defaultView;
      if (retentionPoll !== null || !view) return;
      retentionPoll = view.setInterval(readAfterFrame, RETAINED_TAB_CHECK_MS);
    };
    const disconnect = () => {
      intersection?.disconnect();
      resize?.disconnect();
      stopRetentionPoll();
      intersection = null;
      resize = null;
    };
    const teardown = (updateState: boolean) => {
      if (stopped) return;
      stopped = true;
      lifecycle.removeEventListener("abort", onAbort);
      doc.removeEventListener("visibilitychange", refresh);
      disconnect();
      if (updateState) setMode("hidden");
    };
    const onAbort = () => teardown(true);

    lifecycle.addEventListener("abort", onAbort);
    doc.addEventListener("visibilitychange", refresh);
    if (lifecycle.aborted) {
      teardown(true);
      return () => teardown(false);
    }

    const Resize = doc.defaultView?.ResizeObserver;
    const Intersection = doc.defaultView?.IntersectionObserver;
    if (!Resize || !Intersection) {
      refresh();
      return () => teardown(false);
    }

    try {
      resize = new Resize(() => {
        if (!intersectionReported && visibleFromLayout()) settled = true;
        if (retainedDuringScroll) {
          retainedDuringScroll = canRetainAtCurrentPosition();
          if (!retainedDuringScroll) stopRetentionPoll();
        }
        refresh();
      });
      intersection = new Intersection((entries) => {
        const entry = entries.find((candidate) => candidate.target === host);
        intersectionReported = !!entry;
        settled = !!entry && settledHorizontally(entry);
        if (settled && entry) {
          retainedDuringScroll = false;
          visibleHorizontalBounds = {
            left: entry.boundingClientRect.left,
            right: entry.boundingClientRect.right,
          };
          stopRetentionPoll();
        } else {
          retainedDuringScroll = !!entry && canRetainAtCurrentPosition();
          if (retainedDuringScroll) startRetentionPoll();
          else stopRetentionPoll();
        }
        refresh();
      }, { threshold: SETTLE_THRESHOLDS });
      gated = true;
      resize.observe(host);
      intersection.observe(host);
      settled = visibleFromLayout();
      refresh();
    } catch {
      disconnect();
      gated = false;
      refresh();
    }

    return () => teardown(false);
  }, [lifecycle]);

  let content: ReactNode = null;
  if (activeSurface === surfaceToken.current) {
    if (mode === "content") content = children;
    if (mode === "fallback") content = fallback;
  }

  return (
    <div ref={hostRef} data-testid="qam-panel-gate" style={{ minHeight: 1, width: "100%" }}>
      {content}
    </div>
  );
};
