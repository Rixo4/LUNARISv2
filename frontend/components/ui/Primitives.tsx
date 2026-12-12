"use client";

import React from "react";
import { AlertTriangle, CheckCircle2, HelpCircle, ShieldAlert, XOctagon } from "lucide-react";
import { cn } from "@/lib/utilities/cn";
import type { AvailabilityStatus, HazardClass } from "@/types/lunaris";

export function PanelCard({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-primary)]",
        className
      )}
    >
      {children}
    </div>
  );
}

export function SectionHeader({
  title,
  subtitle,
  action,
}: {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex items-start justify-between gap-2 border-b border-[var(--border-subtle)] px-3 py-2">
      <div>
        <h3 className="font-display text-[11px] font-semibold uppercase tracking-[0.05em] text-[var(--text-primary)]">
          {title}
        </h3>
        {subtitle && <p className="mt-0.5 text-[11px] text-[var(--text-secondary)]">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

export function Button({
  children,
  variant = "secondary",
  size = "sm",
  className,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "xs" | "sm" | "md";
}) {
  const variants: Record<string, string> = {
    primary: cn(
      "bg-[var(--accent-primary)] text-white hover:brightness-110 border border-transparent font-semibold",
      size === "md" && "shadow-[0_0_12px_rgba(59,130,246,0.35)]"
    ),
    secondary:
      "bg-[var(--bg-elevated)] text-[var(--text-primary)] border border-[var(--border-subtle)] hover:border-[var(--border-strong)] hover:bg-[var(--bg-hover)]",
    ghost:
      "bg-transparent text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] border border-transparent",
    danger: "bg-[#d62828]/15 text-[#ff8585] border border-[#d62828]/50 hover:bg-[#d62828]/25",
  };
  const sizes: Record<string, string> = {
    xs: "min-h-[28px] px-2 py-1 text-[11px] rounded-[3px]",
    sm: "min-h-[30px] px-2.5 py-1 text-[12px] rounded-[4px]",
    md: "min-h-[34px] px-3.5 py-1.5 text-[12px] rounded-[4px]",
  };
  return (
    <button
      {...props}
      className={cn(
        "inline-flex items-center justify-center gap-1.5 transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-45",
        variants[variant],
        sizes[size],
        className
      )}
    >
      {children}
    </button>
  );
}

/** Never depends on color alone: includes explicit shape/icon + text code. */
export function HazardClassBadge({ hazardClass }: { hazardClass: HazardClass | string }) {
  const norm = String(hazardClass || "UNKNOWN").toUpperCase();
  if (norm === "LOW_MAPPED_HAZARD") {
    return (
      <span className="inline-flex items-center gap-1 rounded-[3px] border border-[#2a9d8f]/50 bg-[#2a9d8f]/15 px-2 py-0.5 text-[11px] font-medium text-[var(--status-green-text)]">
        <CheckCircle2 className="h-3 w-3 shrink-0" />
        LOW MAPPED
      </span>
    );
  }
  if (norm === "CAUTION") {
    return (
      <span className="inline-flex items-center gap-1 rounded-[3px] border border-[#e9c46a]/50 bg-[#e9c46a]/15 px-2 py-0.5 text-[11px] font-medium text-[var(--status-amber-text)]">
        <AlertTriangle className="h-3 w-3 shrink-0" />
        CAUTION
      </span>
    );
  }
  if (norm === "HIGH_MAPPED_HAZARD") {
    return (
      <span className="inline-flex items-center gap-1 rounded-[3px] border border-[#d62828]/60 bg-[#d62828]/20 px-2 py-0.5 text-[11px] font-medium text-[var(--status-red-text)]">
        <ShieldAlert className="h-3 w-3 shrink-0" />
        HIGH HAZARD
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-[3px] border border-[#6c757d]/60 bg-[#6c757d]/20 px-2 py-0.5 text-[11px] font-medium text-[var(--text-secondary)]">
      <HelpCircle className="h-3 w-3 shrink-0" />
      UNKNOWN
    </span>
  );
}

export function AvailabilityBadge({ status }: { status: AvailabilityStatus | string }) {
  const s = String(status).toUpperCase();
  const tone =
    s === "AVAILABLE"
      ? "border-[#2a9d8f]/50 bg-[#2a9d8f]/15 text-[var(--status-green-text)]"
      : s === "AVAILABLE_WITH_LIMITATIONS" || s === "EXPERIMENTAL"
        ? "border-[#e9c46a]/55 bg-[#e9c46a]/15 text-[var(--status-amber-text)]"
        : "border-[#6c757d]/50 bg-[#6c757d]/15 text-[var(--text-secondary)]";
  return (
    <span className={cn("inline-flex items-center rounded-[3px] border px-1.5 py-0.5 font-mono-tech text-[10px]", tone)}>
      {s.replace(/_/g, " ")}
    </span>
  );
}

export function ErrorBanner({
  title,
  detail,
  onRetry,
}: {
  title: string;
  detail: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex items-start justify-between gap-2 rounded-md border border-[#d62828]/50 bg-[#d62828]/12 p-2.5 text-xs text-[#ffb0b0]"
    >
      <div className="flex items-start gap-2">
        <XOctagon className="mt-0.5 h-4 w-4 shrink-0 text-[#ff6b6b]" />
        <div>
          <p className="font-semibold">{title}</p>
          <p className="mt-0.5 text-[11px] opacity-90">{detail}</p>
        </div>
      </div>
      {onRetry && (
        <Button size="xs" variant="danger" onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  );
}

export function MetricRow({
  label,
  value,
  mono = true,
  muted = false,
}: {
  label: string;
  value: React.ReactNode;
  mono?: boolean;
  muted?: boolean;
}) {
  return (
    <div className="flex items-baseline justify-between gap-2 border-b border-[var(--border-subtle)]/60 py-1.5 text-xs last:border-b-0">
      <span className="text-[var(--text-secondary)]">{label}</span>
      <span
        className={cn(
          "text-right tabular-nums",
          mono && "font-mono-tech text-[11px]",
          muted ? "italic text-[var(--text-secondary)]" : "text-[var(--text-primary)]"
        )}
      >
        {value}
      </span>
    </div>
  );
}

export function StatTile({
  label,
  value,
  hint,
  tone = "default",
  mono = false,
}: {
  label: string;
  value: React.ReactNode;
  hint?: string;
  tone?: "default" | "cyan" | "green" | "amber" | "red";
  mono?: boolean;
}) {
  const toneClass: Record<string, string> = {
    default: "text-[var(--text-primary)]",
    cyan: "text-[var(--accent-primary)]",
    green: "text-[var(--status-green-text)]",
    amber: "text-[var(--status-amber-text)]",
    red: "text-[var(--status-red-text)]",
  };
  return (
    <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3.5">
      <div className="text-[10px] font-semibold uppercase tracking-[0.05em] text-[var(--text-secondary)]">
        {label}
      </div>
      <div
        className={cn(
          "mt-1 text-[19px] font-bold leading-tight tabular-nums",
          mono ? "font-mono-tech" : "font-display",
          toneClass[tone]
        )}
      >
        {value}
      </div>
      {hint && <div className="mt-1 text-[11px] text-[var(--text-muted)]">{hint}</div>}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-md border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] px-5 py-8 text-center">
      <div className="font-display text-sm font-semibold text-[var(--text-primary)]">{title}</div>
      <p className="mt-1.5 max-w-md text-xs leading-relaxed text-[var(--text-secondary)]">
        {description}
      </p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
