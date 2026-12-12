"use client";

import React from "react";
import { ChevronLeft, ChevronRight, Compass, Pause, Play, SkipForward, X } from "lucide-react";
import { Button } from "@/components/ui/Primitives";

export interface GuidedStepSpec {
  id: number;
  title: string;
  narrative: string;
  highlightNote: string;
  onEnter: () => void;
}

export function GuidedDemoOverlay({
  active,
  paused,
  stepIndex,
  steps,
  onPrev,
  onNext,
  onTogglePause,
  onExit,
}: {
  active: boolean;
  paused: boolean;
  stepIndex: number;
  steps: GuidedStepSpec[];
  onPrev: () => void;
  onNext: () => void;
  onTogglePause: () => void;
  onExit: () => void;
}) {
  if (!active || steps.length === 0) return null;
  const safeIdx = Math.max(0, Math.min(steps.length - 1, stepIndex));
  const step = steps[safeIdx];

  return (
    <aside
      role="region"
      aria-label="Guided Apollo 17 Scientific Demonstration"
      className="pointer-events-auto fixed bottom-16 left-1/2 z-40 w-[min(92vw,560px)] -translate-x-1/2 rounded-lg border border-[var(--accent-primary)]/60 bg-[var(--bg-surface)]/96 p-3.5 text-xs text-[var(--text-primary)] shadow-2xl"
    >
      <div className="flex items-start justify-between gap-2 border-b border-[var(--border-subtle)] pb-2">
        <div className="flex items-center gap-2">
          <Compass className="h-4 w-4 text-[var(--accent-primary)]" />
          <div>
            <span className="font-mono-tech text-[10px] text-[var(--accent-primary)]">
              APOLLO 17 GUIDED TOUR • STEP {safeIdx + 1} / {steps.length}
              {paused ? " (PAUSED)" : ""}
            </span>
            <h3 className="font-display text-sm font-semibold">{step.title}</h3>
          </div>
        </div>
        <button
          type="button"
          aria-label="Exit guided demonstration"
          onClick={onExit}
          className="rounded p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <p className="mt-2 leading-relaxed text-[var(--text-primary)]">{step.narrative}</p>
      <p className="mt-1 rounded bg-[var(--bg-elevated)] px-2 py-1 font-mono-tech text-[10px] text-[var(--text-secondary)]">
        {step.highlightNote}
      </p>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <Button size="xs" variant="secondary" disabled={safeIdx === 0} onClick={onPrev}>
            <ChevronLeft className="h-3.5 w-3.5" />
            Back
          </Button>
          <Button size="xs" variant="secondary" onClick={onTogglePause}>
            {paused ? <Play className="h-3 w-3" /> : <Pause className="h-3 w-3" />}
            {paused ? "Resume" : "Pause"}
          </Button>
        </div>

        <div className="flex items-center gap-1.5">
          {safeIdx < steps.length - 1 ? (
            <>
              <Button size="xs" variant="ghost" onClick={onNext}>
                <SkipForward className="h-3 w-3" />
                Skip
              </Button>
              <Button size="xs" variant="primary" onClick={onNext}>
                Next Step
                <ChevronRight className="h-3.5 w-3.5" />
              </Button>
            </>
          ) : (
            <Button size="xs" variant="primary" onClick={onExit}>
              Complete Tour
            </Button>
          )}
        </div>
      </div>
    </aside>
  );
}
