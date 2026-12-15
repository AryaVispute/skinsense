"use client";

/*
  HangingFootnote: an inline footnote marker. Hover, focus or tap it and the note drops on a thread with a
  little bounce, then hangs from the marker like a pendulum: move the mouse and it swings, then settles.
  Self-contained: React only.
*/

import { useCallback, useEffect, useId, useRef, useState, type CSSProperties, type ReactNode } from "react";

export type HangingFootnoteProps = {
  /** The marker, e.g. "1" or "*". */
  children: ReactNode;
  /** The note itself. */
  note: ReactNode;
  /** Thread length in px. */
  length?: number;
  /** Card width in px. */
  width?: number;
  /** How much mouse movement swings the card. */
  swing?: number;
  cardStyle?: CSSProperties;
  threadColor?: string;
  markerStyle?: CSSProperties;
};

export function HangingFootnote({
  children,
  note,
  length = 46,
  width = 260,
  swing = 1,
  cardStyle,
  threadColor = "currentColor",
  markerStyle,
}: HangingFootnoteProps) {
  const id = useId();
  const [mounted, setMounted] = useState(false);
  const arm = useRef<HTMLSpanElement>(null);
  const thread = useRef<HTMLSpanElement>(null);
  const card = useRef<HTMLSpanElement>(null);
  const s = useRef({ th: 0, om: 0, len: 0, lv: 0, target: 0, raf: 0, last: 0, mx: NaN, calm: false });
  const leave = useRef<ReturnType<typeof setTimeout>>(undefined);

  const loop = useCallback(() => {
    const st = s.current;
    const now = performance.now();
    const dt = Math.min(0.032, (now - st.last) / 1000 || 0.016);
    st.last = now;
    if (st.calm) {
      st.len = st.target;
      st.lv = 0;
      st.th = 0;
      st.om = 0;
    } else {
      // Thread length: an underdamped spring, so the card bounces when it drops.
      st.lv += (320 * (st.target - st.len) - 15 * st.lv) * dt;
      st.len += st.lv * dt;
      // Pendulum: gravity pulls back to vertical, air drag calms it.
      st.om += (-22 * Math.sin(st.th) - 2.4 * st.om) * dt;
      st.th += st.om * dt;
    }
    const len = Math.max(0, st.len);
    const shown = Math.min(1, len / Math.max(1, length * 0.6));
    if (arm.current) arm.current.style.transform = `rotate(${st.th}rad)`;
    if (thread.current) thread.current.style.height = `${len}px`;
    if (card.current) {
      card.current.style.transform = `translate(-50%, ${len}px) rotate(${-st.th * 0.25}rad) scale(${0.85 + 0.15 * shown})`;
      card.current.style.opacity = String(shown);
    }
    const resting = Math.abs(st.target - st.len) < 0.2 && Math.abs(st.lv) < 0.5 && Math.abs(st.th) < 0.0015 && Math.abs(st.om) < 0.004;
    if (st.target === 0 && st.len < 1.5 && Math.abs(st.lv) < 20) {
      setMounted(false);
      st.raf = 0;
      return;
    }
    st.raf = resting ? 0 : requestAnimationFrame(loop);
  }, [length]);

  const kick = useCallback(() => {
    const st = s.current;
    if (!st.raf) {
      st.last = performance.now();
      st.raf = requestAnimationFrame(loop);
    }
  }, [loop]);

  const open = useCallback(() => {
    clearTimeout(leave.current);
    const st = s.current;
    st.calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (st.target !== length) {
      st.target = length;
      if (st.len < 1) st.om = (Math.random() - 0.5) * 2.4; // a small sway as it drops
      setMounted(true);
    }
  }, [length]);

  const close = useCallback(() => {
    clearTimeout(leave.current);
    leave.current = setTimeout(() => {
      s.current.target = 0;
      kick();
    }, 140);
  }, [kick]);

  // Start the loop once the hanging parts exist.
  useEffect(() => {
    if (mounted) kick();
  }, [mounted, kick]);

  // Mouse movement swings the card (it lags behind the pointer).
  useEffect(() => {
    if (!mounted) return;
    const st = s.current;
    st.mx = NaN;
    const onMove = (e: PointerEvent) => {
      if (!Number.isNaN(st.mx) && !st.calm) {
        st.om -= Math.max(-40, Math.min(40, e.clientX - st.mx)) * 0.045 * swing;
        kick();
      }
      st.mx = e.clientX;
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        st.target = 0;
        kick();
      }
    };
    addEventListener("pointermove", onMove, { passive: true });
    addEventListener("keydown", onKey);
    return () => {
      removeEventListener("pointermove", onMove);
      removeEventListener("keydown", onKey);
    };
  }, [mounted, kick, swing]);

  useEffect(() => () => {
    cancelAnimationFrame(s.current.raf);
    clearTimeout(leave.current);
  }, []);

  return (
    <span style={{ position: "relative", display: "inline-block" }} onPointerEnter={open} onPointerLeave={close}>
      <button
        type="button"
        aria-describedby={id}
        aria-expanded={mounted}
        onFocus={open}
        onBlur={close}
        onClick={() => (s.current.target ? close() : open())}
        style={{
          font: "inherit",
          fontSize: "0.7em",
          fontWeight: 700,
          lineHeight: 1,
          verticalAlign: "super",
          padding: "0.1em 0.35em",
          margin: "0 0.1em",
          border: "1px solid currentColor",
          borderRadius: 999,
          background: "transparent",
          color: "inherit",
          cursor: "pointer",
          ...markerStyle,
        }}
      >
        {children}
      </button>
      {/* For screen readers the note is always there; the hanging card is decoration. */}
      <span id={id} style={{ position: "absolute", width: 1, height: 1, overflow: "hidden", clip: "rect(0 0 0 0)", whiteSpace: "nowrap" }}>
        {note}
      </span>
      {mounted ? (
        <span aria-hidden style={{ position: "absolute", left: "50%", top: "100%", width: 0, height: 0, zIndex: 30 }}>
          <span ref={arm} style={{ position: "absolute", left: 0, top: 0, transformOrigin: "0 0" }}>
            <span ref={thread} style={{ position: "absolute", left: -0.5, top: 0, width: 1, height: 0, background: threadColor, opacity: 0.55 }} />
            <span style={{ position: "absolute", left: -2.5, top: -2.5, width: 5, height: 5, borderRadius: 9, background: threadColor }} />
            <span
              ref={card}
              style={{
                position: "absolute",
                left: 0,
                top: 0,
                width,
                transformOrigin: "50% 0",
                padding: "14px 16px",
                borderRadius: 12,
                background: "#111",
                color: "#eee",
                fontSize: 14,
                lineHeight: 1.5,
                fontWeight: 400,
                letterSpacing: 0,
                textAlign: "left",
                whiteSpace: "normal",
                boxShadow: "0 18px 40px -12px rgba(0,0,0,.45)",
                opacity: 0,
                ...cardStyle,
              }}
            >
              {note}
            </span>
          </span>
        </span>
      ) : null}
    </span>
  );
}
