"use client";

import React from "react";
import { AlertTriangle, CheckCircle2, Eye, HelpCircle, Microscope, ShieldAlert } from "lucide-react";
import { EPISTEMIC_STATUS_META, type EpistemicStatus } from "@/lib/hazards/hazardIntelligenceModel";

const TONE_CLASS: Record<"green" | "amber" | "red" | "neutral" | "blue", string> = {
  green: "border-[var(--hazard-low)]/45 bg-[var(--hazard-low)]/12 text-[var(--status-green-text)]",
  amber: "border-[var(--hazard-caution)]/45 bg-[var(--hazard-caution)]/12 text-[var(--status-amber-text)]",
  red: "border-[var(--hazard-high)]/45 bg-[var(--hazard-high)]/12 text-[var(--status-red-text)]",
  neutral: "border-[var(--hazard-unknown)]/45 bg-[var(--hazard-unknown)]/12 text-[var(--text-secondary)]",
  blue: "border-[var(--accent-primary)]/45 bg-[var(--accent-primary)]/12 text-[var(--accent-primary)]",
};

const ICON_MAP: Record<EpistemicStatus, React.ComponentType<{ className?: string }>> = {
  NO_HAZARD_DETECTED: CheckCircle2,
  NO_HAZARD_OBSERVED_IN_AVAILABLE_EVIDENCE: Eye,
  INSUFFICIENT_EVIDENCE: AlertTriangle,
  UNCLASSIFIED_TERRAIN: HelpCircle,
  POTENTIAL_HAZARD_IDENTIFIED: ShieldAlert,
  VALIDATED_MEASUREMENT: Microscope,
};

export function EpistemicPill({
  status,
  compact = false,
}: {
  status: EpistemicStatus;
  compact?: boolean;
}) {
  const meta = EPISTEMIC_STATUS_META[status];
  const Icon = ICON_MAP[status];
  return (
    <span
      title={meta.description}
      className={`inline-flex items-center gap-1 rounded-[3px] border px-2 py-0.5 font-mono-tech text-[10px] font-medium ${TONE_CLASS[meta.tone]}`}
    >
      <Icon className="h-3 w-3 shrink-0" />
      <span>{compact ? meta.shortLabel : meta.label}</span>
    </span>
  );
}
