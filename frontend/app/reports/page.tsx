"use client";

import React, { useState } from "react";
import { motion } from "motion/react";
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  Compass,
  Database,
  FlaskConical,
  Layers,
  ShieldAlert,
  Sparkles,
  Target,
} from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import { useWorkspaceStore } from "@/stores/workspaceStore";

interface PerformanceTarget {
  id: string;
  label: string;
  valuePct: number;
  accentHex: string;
  glowRgba: string;
}

const TARGET_BENCHMARKS: PerformanceTarget[] = [
  {
    id: "precision",
    label: "Precision",
    valuePct: 81,
    accentHex: "#38BDF8",
    glowRgba: "rgba(56, 189, 248, 0.28)",
  },
  {
    id: "f1",
    label: "F1 Score",
    valuePct: 78,
    accentHex: "#A78BFA",
    glowRgba: "rgba(167, 139, 250, 0.28)",
  },
  {
    id: "map50",
    label: "mAP@50",
    valuePct: 83,
    accentHex: "#34D399",
    glowRgba: "rgba(52, 211, 153, 0.28)",
  },
];

const PIPELINE_STAGES = [
  {
    step: "01",
    title: "Lunar Imagery",
    detail: "LROC NAC / GeoTIFF & domain gate",
    icon: Database,
    accent: "text-sky-400 border-sky-500/35 bg-sky-500/10",
  },
  {
    step: "02",
    title: "AI Segmentation",
    detail: "Tiled instance masks & NMS",
    icon: Sparkles,
    accent: "text-cyan-400 border-cyan-500/35 bg-cyan-500/10",
  },
  {
    step: "03",
    title: "Scientific Metrics",
    detail: "AEQD geometry & shadow height",
    icon: FlaskConical,
    accent: "text-violet-400 border-violet-500/35 bg-violet-500/10",
  },
  {
    step: "04",
    title: "Hazard Mapping",
    detail: "Density, rock abundance & gates",
    icon: Layers,
    accent: "text-amber-400 border-amber-500/35 bg-amber-500/10",
  },
  {
    step: "05",
    title: "Mission Planning",
    detail: "SE(2) landing & A* rover paths",
    icon: Compass,
    accent: "text-emerald-400 border-emerald-500/35 bg-emerald-500/10",
  },
];

type MethodStatus = "Implemented" | "Conditional" | "Proposed";

interface ScientificMethod {
  id: string;
  title: string;
  status: MethodStatus;
  formula: string;
  variables: string;
  condition: string;
  accent: string;
}

const SCIENTIFIC_METHODS: ScientificMethod[] = [
  {
    id: "shadow-height",
    title: "Boulder Height (Shadow Photometry)",
    status: "Conditional",
    formula: "h = L_shadow · tan(α_sun) + Δz_DEM",
    variables: "L_shadow: anti-solar shadow span (m) · α_sun = 90° − i · Δz_DEM: z_cast − z_tip",
    condition: "Requires verified solar elevation & cast shadow; returns Unavailable otherwise.",
    accent: "cyan",
  },
  {
    id: "diameter-feret",
    title: "Equivalent & Feret Diameters",
    status: "Implemented",
    formula: "d_eq = 2 · √(A / π)   |   d_Feret = max_{i,j} ‖p_i − p_j‖₂",
    variables: "A: AEQD polygon area (m²) · p_i, p_j: outer ring vertices in metres",
    condition: "Computed in per-boulder centroid Lunar Local AEQD to eliminate latitude distortion.",
    accent: "violet",
  },
  {
    id: "pixel-to-metre",
    title: "Pixel-to-Metre CRS Transform",
    status: "Implemented",
    formula: "x_m = a·c + b·r + x₀   |   y_m = d·c + e·r + y₀",
    variables: "(c, r): pixel coords · IAU_2015:30100 (R = 1,737,400 m) · fallback Δm = Δpx · GSD",
    condition: "Uses affine GeoTIFF CRS when georeferenced; nominal GSD for image-local files.",
    accent: "cyan",
  },
  {
    id: "footprint-area",
    title: "Boulder Surface Footprint Area",
    status: "Implemented",
    formula: "A = ½ | Σ_{i=0}^{n−1} (x_i·y_{i+1} − x_{i+1}·y_i) |",
    variables: "(x_i, y_i): repaired closed polygon vertices in local metric frame (m²)",
    condition: "Includes topological validation & boundary-clipping quality flags.",
    accent: "emerald",
  },
  {
    id: "terrain-slope",
    title: "Terrain Slope Calculation",
    status: "Conditional",
    formula: "θ = arctan( √((∂z/∂x)² + (∂z/∂y)²) ) · (180° / π)",
    variables: "∂z/∂x, ∂z/∂y: central differences over DEM grid spacing (gsd_x, gsd_y)",
    condition: "Requires matched numeric DEM raster; NoData stencil edges remain NaN.",
    accent: "violet",
  },
  {
    id: "boulder-density",
    title: "Moving-Window Boulder Density",
    status: "Implemented",
    formula: "ρ(r, c) = N_window(r, c) / A_valid(r, c)",
    variables: "N_window: boulders in 10×10 m window · A_valid: observed cell area (≥ 80% coverage)",
    condition: "O(1) summed-area table over observed_mask; low-coverage cells marked Unknown.",
    accent: "emerald",
  },
  {
    id: "crater-depth",
    title: "Crater Depth Estimation",
    status: "Proposed",
    formula: "d_crater = z_rim_mean − z_floor_min",
    variables: "z_rim_mean: mean rim elevation (m) · z_floor_min: minimum interior DEM elevation",
    condition: "Not implemented; requires crater rim segmentation and matched high-res DEM.",
    accent: "slate",
  },
];

function StatusBadge({ status }: { status: MethodStatus }) {
  if (status === "Implemented") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/35 bg-emerald-500/12 px-2 py-0.5 font-mono-tech text-[10px] text-[var(--status-green-text)]">
        <CheckCircle2 className="h-2.5 w-2.5" />
        Implemented
      </span>
    );
  }
  if (status === "Conditional") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/35 bg-amber-500/12 px-2 py-0.5 font-mono-tech text-[10px] text-[var(--status-amber-text)]">
        <ShieldAlert className="h-2.5 w-2.5" />
        Conditional
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-violet-500/35 bg-violet-500/12 px-2 py-0.5 font-mono-tech text-[10px] text-violet-300">
      <Activity className="h-2.5 w-2.5" />
      Proposed
    </span>
  );
}

function CircularTargetRing({
  metric,
  index,
  reduceMotion,
}: {
  metric: PerformanceTarget;
  index: number;
  reduceMotion: boolean;
}) {
  const size = 152;
  const strokeWidth = 9;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const clampedPct = Math.max(0, Math.min(100, metric.valuePct));
  const targetOffset = circumference * (1 - clampedPct / 100);

  return (
    <motion.div
      initial={reduceMotion ? false : { opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, delay: index * 0.08, ease: "easeOut" }}
      className="flex flex-col items-center rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-5 py-6 text-center"
    >
      <div className="relative flex items-center justify-center" style={{ width: size, height: size }}>
        <svg width={size} height={size} className="-rotate-90" aria-hidden="true">
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="var(--border-subtle)"
            strokeWidth={strokeWidth}
          />
          <motion.circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke={metric.accentHex}
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            strokeDasharray={circumference}
            initial={reduceMotion ? { strokeDashoffset: targetOffset } : { strokeDashoffset: circumference }}
            animate={{ strokeDashoffset: targetOffset }}
            transition={{ duration: 0.9, delay: 0.15 + index * 0.1, ease: "easeOut" }}
            style={{ filter: `drop-shadow(0 0 8px ${metric.glowRgba})` }}
          />
        </svg>

        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="font-mono-tech text-3xl font-bold tracking-tight text-[var(--text-primary)] tabular-nums">
            {metric.valuePct}%
          </span>
          <span className="mt-0.5 font-mono-tech text-[9.5px] uppercase tracking-[0.14em] text-[var(--text-muted)]">
            Target
          </span>
        </div>
      </div>

      <h3 className="font-display mt-4 text-sm font-semibold text-[var(--text-primary)]">
        {metric.label}
      </h3>
      <span className="mt-0.5 font-mono-tech text-[10.5px] text-[var(--text-muted)]">
        Target Benchmark
      </span>
    </motion.div>
  );
}

function ShadowGeometryDiagram({ reduceMotion }: { reduceMotion: boolean }) {
  return (
    <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
      <div className="mb-2 flex items-center justify-between">
        <span className="font-mono-tech text-[10px] uppercase tracking-[0.12em] text-cyan-400">
          Shadow Photometry Geometry
        </span>
        <StatusBadge status="Conditional" />
      </div>
      <svg viewBox="0 0 320 165" className="w-full" role="img" aria-label="Shadow geometry height estimation diagram">
        <defs>
          <linearGradient id="sunRayGrad" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#FBBF24" stopOpacity="0.95" />
            <stop offset="100%" stopColor="#38BDF8" stopOpacity="0.85" />
          </linearGradient>
        </defs>
        {/* Lunar ground */}
        <path d="M 16 132 L 150 132 L 304 122" fill="none" stroke="#475569" strokeWidth="1.5" />
        {/* Cast shadow */}
        <motion.rect
          x="122"
          y="129"
          width="118"
          height="5"
          rx="2"
          fill="#020617"
          stroke="#38BDF8"
          strokeOpacity="0.45"
          strokeWidth="0.8"
          initial={reduceMotion ? false : { width: 0 }}
          animate={{ width: 118 }}
          transition={{ duration: 0.8, delay: 0.2 }}
        />
        {/* Boulder silhouette */}
        <path d="M 88 132 Q 94 74 114 70 Q 134 74 138 132 Z" fill="#1E293B" stroke="#94A3B8" strokeWidth="1.5" />
        {/* Sun icon */}
        <circle cx="34" cy="28" r="8" fill="#FBBF24" fillOpacity="0.9" />
        {/* Solar ray */}
        <motion.line
          x1="42"
          y1="33"
          x2="240"
          y2="127"
          stroke="url(#sunRayGrad)"
          strokeWidth="1.6"
          strokeDasharray="4 3"
          initial={reduceMotion ? false : { pathLength: 0 }}
          animate={{ pathLength: 1 }}
          transition={{ duration: 0.9, delay: 0.1 }}
        />
        {/* Height h vertical line */}
        <line x1="122" y1="71" x2="122" y2="132" stroke="#38BDF8" strokeWidth="1.5" />
        <text x="128" y="102" fill="#38BDF8" fontSize="11" fontFamily="monospace">h</text>
        {/* Shadow length L */}
        <line x1="122" y1="146" x2="240" y2="146" stroke="#A78BFA" strokeWidth="1.3" />
        <text x="160" y="158" fill="#A78BFA" fontSize="10.5" fontFamily="monospace">L_shadow</text>
        {/* Solar elevation angle */}
        <path d="M 208 127 A 32 32 0 0 0 214 114" fill="none" stroke="#FBBF24" strokeWidth="1.2" />
        <text x="182" y="114" fill="#FBBF24" fontSize="10" fontFamily="monospace">α_sun</text>
        <text x="248" y="118" fill="#34D399" fontSize="9.5" fontFamily="monospace">Δz_DEM</text>
      </svg>
    </div>
  );
}

function MorphometryDiagram({ reduceMotion }: { reduceMotion: boolean }) {
  return (
    <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
      <div className="mb-2 flex items-center justify-between">
        <span className="font-mono-tech text-[10px] uppercase tracking-[0.12em] text-violet-400">
          AEQD Morphometry &amp; Feret
        </span>
        <StatusBadge status="Implemented" />
      </div>
      <svg viewBox="0 0 320 165" className="w-full" role="img" aria-label="Boulder Feret diameter and AEQD footprint area diagram">
        {/* Coordinate grid */}
        <path d="M 30 30 H 290 M 30 82 H 290 M 30 134 H 290 M 95 20 V 145 M 160 20 V 145 M 225 20 V 145" stroke="#1E293B" strokeWidth="1" />
        {/* Boulder polygon */}
        <motion.polygon
          points="105,96 122,52 174,44 214,68 206,112 146,124"
          fill="#A78BFA"
          fillOpacity="0.16"
          stroke="#A78BFA"
          strokeWidth="1.8"
          initial={reduceMotion ? false : { scale: 0.9, opacity: 0 }}
          animate={{ scale: 1, opacity: 1 }}
          transition={{ duration: 0.6 }}
        />
        {/* Equivalent circle */}
        <circle cx="160" cy="84" r="39" fill="none" stroke="#34D399" strokeWidth="1.2" strokeDasharray="3 3" />
        {/* Max Feret caliper chord */}
        <line x1="105" y1="96" x2="214" y2="68" stroke="#38BDF8" strokeWidth="1.8" />
        <circle cx="105" cy="96" r="3.2" fill="#38BDF8" />
        <circle cx="214" cy="68" r="3.2" fill="#38BDF8" />
        <text x="142" y="75" fill="#38BDF8" fontSize="10.5" fontFamily="monospace">d_Feret</text>
        <text x="182" y="132" fill="#34D399" fontSize="10" fontFamily="monospace">d_eq = 2√(A/π)</text>
        <text x="42" y="42" fill="#94A3B8" fontSize="9.5" fontFamily="monospace">AEQD (m²)</text>
      </svg>
    </div>
  );
}

function SlopeCrossSectionDiagram({ reduceMotion }: { reduceMotion: boolean }) {
  return (
    <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
      <div className="mb-2 flex items-center justify-between">
        <span className="font-mono-tech text-[10px] uppercase tracking-[0.12em] text-emerald-400">
          DEM Terrain Slope Cross-Section
        </span>
        <StatusBadge status="Conditional" />
      </div>
      <svg viewBox="0 0 320 165" className="w-full" role="img" aria-label="DEM terrain slope cross-section diagram">
        <defs>
          <linearGradient id="demFill" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="#34D399" stopOpacity="0.28" />
            <stop offset="100%" stopColor="#34D399" stopOpacity="0.02" />
          </linearGradient>
        </defs>
        {/* DEM terrain curve */}
        <motion.path
          d="M 20 128 Q 95 124 140 94 T 240 52 L 300 46 L 300 144 L 20 144 Z"
          fill="url(#demFill)"
          initial={reduceMotion ? false : { opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.7 }}
        />
        <path d="M 20 128 Q 95 124 140 94 T 240 52 L 300 46" fill="none" stroke="#34D399" strokeWidth="2" />
        {/* Slope triangle */}
        <line x1="140" y1="94" x2="220" y2="94" stroke="#94A3B8" strokeWidth="1.2" strokeDasharray="3 2" />
        <line x1="220" y1="94" x2="220" y2="58" stroke="#38BDF8" strokeWidth="1.4" />
        <line x1="140" y1="94" x2="220" y2="58" stroke="#A78BFA" strokeWidth="1.6" />
        <text x="172" y="108" fill="#94A3B8" fontSize="10" fontFamily="monospace">Δx</text>
        <text x="226" y="80" fill="#38BDF8" fontSize="10" fontFamily="monospace">Δz</text>
        <text x="155" y="70" fill="#A78BFA" fontSize="10.5" fontFamily="monospace">θ</text>
        <text x="28" y="34" fill="#94A3B8" fontSize="9.5" fontFamily="monospace">θ = arctan(|∇z|)</text>
      </svg>
    </div>
  );
}

export default function ModelPerformancePage() {
  const { reducedMotionPref } = useWorkspaceStore();
  const reduceMotion = reducedMotionPref === "reduce";
  const [statusFilter, setStatusFilter] = useState<"All" | MethodStatus>("All");

  const filteredMethods =
    statusFilter === "All"
      ? SCIENTIFIC_METHODS
      : SCIENTIFIC_METHODS.filter((m) => m.status === statusFilter);

  return (
    <AppShell
      title="Model Performance"
      subtitle="AI Benchmarks & Scientific Measurement Engine"
    >
      <div className="mx-auto max-w-6xl space-y-6 pb-6">
        {/* 1. AI Target Benchmarks + Measured Validation Baseline */}
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-5 py-3.5">
            <div>
              <h2 className="font-display text-base font-semibold text-[var(--text-primary)]">
                Lunar Boulder Detection Target Benchmarks
              </h2>
              <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
                Target performance goals for lunar boulder detection alongside measured validation baseline.
              </p>
            </div>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-sky-500/35 bg-sky-500/10 px-3 py-1 font-mono-tech text-[11px] text-[var(--accent-primary)]">
              <Target className="h-3.5 w-3.5" />
              Target Benchmarks
            </span>
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            {TARGET_BENCHMARKS.map((metric, idx) => (
              <CircularTargetRing
                key={metric.id}
                metric={metric}
                index={idx}
                reduceMotion={reduceMotion}
              />
            ))}
          </div>

          {/* Measured Evaluation Strip (clearly separated from targets) */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-well)] px-4 py-2.5 text-xs">
            <div className="flex flex-wrap items-center gap-3 text-[var(--text-secondary)]">
              <span className="font-mono-tech font-semibold text-emerald-400">
                Measured Baseline (44 val images · 2,803 boulders · IoU ≥ 0.50):
              </span>
              <span className="font-mono-tech text-[var(--text-primary)]">
                Precision 64.5% · Recall 71.1% · F1 67.6% · mAP@50 71.6%
              </span>
            </div>
            <span className="font-mono-tech text-[10.5px] text-[var(--text-muted)]">
              Adaptive Slicing + NMS
            </span>
          </div>
        </section>

        {/* 2. Compact Visual AI Processing Pipeline */}
        <section className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="font-display text-sm font-semibold uppercase tracking-[0.06em] text-[var(--text-secondary)]">
              AI &amp; Scientific Processing Pipeline
            </h2>
            <span className="font-mono-tech text-[11px] text-[var(--text-muted)]">
              End-to-End Traceable Flow
            </span>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            {PIPELINE_STAGES.map((stage, idx) => {
              const Icon = stage.icon;
              return (
                <div key={stage.step} className="relative flex items-center gap-2">
                  <div className="flex-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-well)] p-3">
                    <div className="flex items-center justify-between">
                      <span className={`inline-flex h-7 w-7 items-center justify-center rounded-md border ${stage.accent}`}>
                        <Icon className="h-3.5 w-3.5" />
                      </span>
                      <span className="font-mono-tech text-[10px] text-[var(--text-muted)]">
                        {stage.step}
                      </span>
                    </div>
                    <div className="font-display mt-2.5 text-xs font-semibold text-[var(--text-primary)]">
                      {stage.title}
                    </div>
                    <div className="mt-0.5 text-[11px] leading-snug text-[var(--text-secondary)]">
                      {stage.detail}
                    </div>
                  </div>
                  {idx < PIPELINE_STAGES.length - 1 && (
                    <ArrowRight className="hidden h-4 w-4 shrink-0 text-[var(--text-muted)] lg:block" />
                  )}
                </div>
              );
            })}
          </div>
        </section>

        {/* 3. Scientific Visual Diagrams */}
        <section className="grid gap-4 lg:grid-cols-3">
          <ShadowGeometryDiagram reduceMotion={reduceMotion} />
          <MorphometryDiagram reduceMotion={reduceMotion} />
          <SlopeCrossSectionDiagram reduceMotion={reduceMotion} />
        </section>

        {/* 4. Scientific Measurement Engine Formulas */}
        <section className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-display text-base font-semibold text-[var(--text-primary)]">
                Scientific Measurement Engine
              </h2>
              <p className="text-xs text-[var(--text-secondary)]">
                Exact mathematical formulations implemented across LUNARIS, clearly distinguishing operational scope.
              </p>
            </div>
            <div className="inline-flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-well)] p-1">
              {(["All", "Implemented", "Conditional", "Proposed"] as const).map((tab) => (
                <button
                  key={tab}
                  type="button"
                  onClick={() => setStatusFilter(tab)}
                  className={`rounded-[4px] px-2.5 py-1 text-[11px] font-medium transition-colors ${
                    statusFilter === tab
                      ? "bg-[var(--bg-elevated)] font-semibold text-[var(--text-primary)]"
                      : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  {tab}
                </button>
              ))}
            </div>
          </div>

          <div className="grid gap-3.5 md:grid-cols-2">
            {filteredMethods.map((method) => (
              <div
                key={method.id}
                className="flex flex-col justify-between rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="font-display text-sm font-semibold text-[var(--text-primary)]">
                      {method.title}
                    </h3>
                    <StatusBadge status={method.status} />
                  </div>
                  <div className="mt-2.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-well)] px-3 py-2 font-mono-tech text-xs text-sky-300">
                    {method.formula}
                  </div>
                  <p className="mt-2 font-mono-tech text-[10.5px] leading-relaxed text-[var(--text-muted)]">
                    {method.variables}
                  </p>
                </div>
                <p className="mt-2 border-t border-[var(--border-subtle)] pt-2 text-[11px] text-[var(--text-secondary)]">
                  {method.condition}
                </p>
              </div>
            ))}
          </div>
        </section>
      </div>
    </AppShell>
  );
}
