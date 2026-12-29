import { CSSProperties, FC, useEffect, useRef } from "react";

interface MarqueeTextProps {
  text: string;
  alignWhenFits?: CSSProperties["textAlign"];
}

type MarqueeStyle = "textAlign" | "maxWidth" | "overflow" | "textOverflow";

// Several marquees measure in the same observer pass: an unchanged write would force the next one to lay out again.
function setStyle(element: HTMLElement, property: MarqueeStyle, value: string): void {
  if (element.style[property] !== value) element.style[property] = value;
}

export const MarqueeText: FC<MarqueeTextProps> = ({ text, alignWhenFits = "left" }) => {
  const boxRef = useRef<HTMLDivElement>(null);
  const txtRef = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    const box = boxRef.current;
    const txt = txtRef.current;
    if (!box || !txt) return;
    const motion = globalThis.matchMedia?.("(prefers-reduced-motion: reduce)");
    let animation: Animation | null = null;
    let measured: string | null = null;

    const reconcile = () => {
      const amount = txt.scrollWidth - box.clientWidth;
      const overflowing = amount > 2;
      const staticOverflow = overflowing && Boolean(motion?.matches);
      const state = `${overflowing ? amount : 0}:${staticOverflow}`;
      if (state === measured) return;
      measured = state;
      animation?.cancel();
      animation = null;
      setStyle(box, "textAlign", overflowing ? "left" : alignWhenFits);
      setStyle(txt, "maxWidth", staticOverflow ? "100%" : "");
      setStyle(txt, "overflow", staticOverflow ? "hidden" : "");
      setStyle(txt, "textOverflow", staticOverflow ? "ellipsis" : "");

      if (!overflowing || staticOverflow) return;
      animation = txt.animate(
        [
          { transform: "translateX(0)", offset: 0 },
          { transform: "translateX(0)", offset: 0.15 },
          { transform: `translateX(-${amount}px)`, offset: 0.5 },
          { transform: `translateX(-${amount}px)`, offset: 0.65 },
          { transform: "translateX(0)", offset: 1 },
        ],
        { duration: Math.max(4000, amount * 55 + 2500), iterations: Infinity, easing: "ease-in-out" },
      );
    };

    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(reconcile);
    // The observer's first report arrives once layout is done; measuring here as well would force it early.
    if (observer) {
      observer.observe(box);
      observer.observe(txt);
    } else {
      reconcile();
    }
    const onMotion = () => {
      measured = null;
      reconcile();
    };
    motion?.addEventListener?.("change", onMotion);
    return () => {
      observer?.disconnect();
      motion?.removeEventListener?.("change", onMotion);
      animation?.cancel();
    };
  }, [alignWhenFits, text]);

  return (
    <div ref={boxRef} style={{ flex: 1, minWidth: 0, overflow: "hidden", textAlign: alignWhenFits }}>
      <span ref={txtRef} style={{ display: "inline-block", whiteSpace: "nowrap" }}>
        {text}
      </span>
    </div>
  );
};
