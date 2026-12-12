"use client";

import React, { Component, useCallback, useEffect, useRef, useState } from "react";
import { HudLayer, type IntroTelemetryData } from "./HudLayer";
import { IntroScene3D } from "./IntroScene3D";
import { useIntroTimeline } from "./useIntroTimeline";

const SESSION_SEEN_KEY = "lunaris.intro.seen";
const VISIT_COUNT_KEY = "lunaris.intro.cycle";

interface ErrorBoundaryProps {
  onFail: () => void;
  children: React.ReactNode;
}

class IntroErrorBoundary extends Component<ErrorBoundaryProps, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch() {
    this.props.onFail();
  }

  render() {
    if (this.state.failed) return null;
    return this.props.children;
  }
}

export interface IntroOverlayProps {
  telemetry: IntroTelemetryData;
  /** Dev-only seek timestamp (?introT=T). Always null in production builds. */
  seekTime: number | null;
  onClose: () => void;
}

function IntroOverlayInner({ telemetry, seekTime, onClose }: IntroOverlayProps) {
  const [closing, setClosing] = useState(false);
  const [visitCount] = useState<number>(() => {
    try {
      const prev = Number(window.localStorage.getItem(VISIT_COUNT_KEY) ?? "0");
      const next = Number.isFinite(prev) && prev >= 0 ? prev + 1 : 1;
      window.localStorage.setItem(VISIT_COUNT_KEY, String(next));
      return next;
    } catch {
      return 1;
    }
  });

  const skipBtnRef = useRef<HTMLButtonElement | null>(null);
  const enterBtnRef = useRef<HTMLButtonElement | null>(null);
  const closedRef = useRef(false);
  const [ready, setReady] = useState(false);

  // Start at t=0 once the Moon texture is ready; never wait more than 1.5 s.
  useEffect(() => {
    const id = window.setTimeout(() => setReady(true), 1500);
    return () => window.clearTimeout(id);
  }, []);

  const { scene3DRef, hud } = useIntroTimeline({ seekTime, playing: ready });

  const markSeen = useCallback(() => {
    try {
      window.sessionStorage.setItem(SESSION_SEEN_KEY, "1");
    } catch {
      // Storage unavailable (private mode / sandbox)
    }
  }, []);

  const triggerClose = useCallback(() => {
    if (closedRef.current) return;
    closedRef.current = true;
    markSeen();
    setClosing(true);
    window.setTimeout(() => {
      onClose();
    }, 400);
  }, [markSeen, onClose]);

  const handleFatal = useCallback(() => {
    if (closedRef.current) return;
    closedRef.current = true;
    markSeen();
    onClose();
  }, [markSeen, onClose]);

  // Mark session seen on mount so refreshing doesn't trap the user
  useEffect(() => {
    markSeen();
  }, [markSeen]);

  // Focus trap on SKIP-INTRO / ENTER-LUNARIS + keyboard skip (Esc or any non-modifier key)
  useEffect(() => {
    if (seekTime === null) {
      skipBtnRef.current?.focus();
    }

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Tab") {
        e.preventDefault();
        if (document.activeElement === skipBtnRef.current) {
          enterBtnRef.current?.focus();
        } else {
          skipBtnRef.current?.focus();
        }
        return;
      }

      if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        triggerClose();
        return;
      }

      // Allow Enter/Space on focused buttons to trigger their click handler cleanly
      if (
        (e.key === "Enter" || e.key === " ") &&
        (document.activeElement === skipBtnRef.current ||
          document.activeElement === enterBtnRef.current)
      ) {
        return;
      }

      // Ignore pure modifier keys so Ctrl/Alt/Shift combos don't misfire
      if (
        e.key === "Shift" ||
        e.key === "Control" ||
        e.key === "Alt" ||
        e.key === "Meta"
      ) {
        return;
      }

      // Any other key skips the intro
      e.preventDefault();
      e.stopPropagation();
      triggerClose();
    };

    window.addEventListener("keydown", onKeyDown, true);
    return () => window.removeEventListener("keydown", onKeyDown, true);
  }, [seekTime, triggerClose]);

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="LUNARIS cinematic introduction"
      data-testid="lunaris-intro-overlay"
      className="fixed inset-0 z-[60] overflow-hidden bg-black transition-opacity duration-400 ease-out"
      style={{ opacity: closing ? 0 : 1 }}
    >
      <div
        className="relative h-full w-full transition-opacity duration-200 ease-out"
        style={{ opacity: closing ? 0 : 1 }}
      >
        <IntroScene3D stateRef={scene3DRef} onFatalError={handleFatal} onReady={() => setReady(true)} />
        <HudLayer
          hud={hud}
          telemetry={telemetry}
          visitCount={visitCount}
          onSkip={triggerClose}
          onEnter={triggerClose}
          skipButtonRef={skipBtnRef}
          enterButtonRef={enterBtnRef}
        />
      </div>
    </div>
  );
}

export default function IntroOverlay(props: IntroOverlayProps) {
  return (
    <IntroErrorBoundary onFail={props.onClose}>
      <IntroOverlayInner {...props} />
    </IntroErrorBoundary>
  );
}
