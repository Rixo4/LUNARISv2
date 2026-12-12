"use client";

import React, { useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { motion } from "motion/react";
import {
  ArrowRight,
  Compass,
  Eye,
  FlaskConical,
  Globe,
  Layers,
  Navigation,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Primitives";
import { useActiveSession } from "@/hooks/useActiveSession";
import {
  useBoulderSpatialQuery,
  useDatasetsQuery,
  useHazardSummaryQuery,
  useHealthQuery,
  useReadinessQuery,
} from "@/hooks/useLunarisQueries";
import { useWorkspaceStore } from "@/stores/workspaceStore";

const IntroOverlay = dynamic(() => import("@/components/landing/IntroOverlay"), {
  ssr: false,
});


export default function OverviewPage() {
  const router = useRouter();
  const { analyses, activeAnalysis, isLoadingAnalyses } = useActiveSession();
  const {
    setActiveDatasetId,
    setActiveAnalysisId,
    setRenderView,
    setGlobeMode,
    reducedMotionPref,
    experienceLevel,
  } = useWorkspaceStore();

  const health = useHealthQuery();
  const readiness = useReadinessQuery();
  const datasets = useDatasetsQuery();

  const apolloAnalysis =
    analyses.find((a) => a.dataset_id === "apollo17" && a.is_demonstration) ??
    analyses.find((a) => a.dataset_id === "apollo17") ??
    null;

  const recentTarget = activeAnalysis ?? analyses[0] ?? null;
  const apolloHazard = useHazardSummaryQuery(apolloAnalysis?.analysis_id ?? null);
  const apolloBoulders = useBoulderSpatialQuery(
    apolloAnalysis?.analysis_id ?? null,
    { minConfidence: null, minDiameterM: null, geometryMode: "centroid" },
    Boolean(apolloAnalysis?.analysis_id)
  );

  const [introState, setIntroState] = useState<{ open: boolean; seekTime: number | null; run: number }>({
    open: false,
    seekTime: null,
    run: 0,
  });
  const introStartedRef = useRef(false);
  const reducedRef = useRef(reducedMotionPref);
  reducedRef.current = reducedMotionPref;

  // Play on every page load / refresh (once per mount), and on every logo click.
  useEffect(() => {
    const open = (seekTime: number | null) =>
      setIntroState((s) => ({ open: true, seekTime, run: s.run + 1 }));

    if (!introStartedRef.current) {
      introStartedRef.current = true;
      try {
        const params = new URLSearchParams(window.location.search);
        const forced = params.get("intro") === "1";
        const devSeekRaw = process.env.NODE_ENV !== "production" ? params.get("introT") : null;
        const devSeekNum = devSeekRaw !== null && devSeekRaw.trim() !== "" ? Number(devSeekRaw) : null;
        const seekTime =
          devSeekNum !== null && Number.isFinite(devSeekNum) && devSeekNum >= 0 ? devSeekNum : null;
        const prefersReduced =
          window.matchMedia("(prefers-reduced-motion: reduce)").matches ||
          document.documentElement.getAttribute("data-reduced-motion") === "reduce" ||
          reducedRef.current === "reduce";
        if (!prefersReduced || forced || seekTime !== null) open(seekTime);
      } catch {
        // Fail silently straight to Overview
      }
    }

    const onReplay = () => open(null);
    window.addEventListener("lunaris:intro:replay", onReplay);
    return () => window.removeEventListener("lunaris:intro:replay", onReplay);
  }, []);

  const reduceMotion =
    reducedMotionPref === "reduce" ||
    (reducedMotionPref === "system" &&
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  const openApollo17Explorer = () => {
    setActiveDatasetId("apollo17");
    if (apolloAnalysis) {
      setActiveAnalysisId(apolloAnalysis.analysis_id);
    }
    setGlobeMode("discovery");
    setRenderView("regional2d");
    router.push("/explorer");
  };

  const openRecentAnalysis = (analysisId: string, datasetId: string) => {
    setActiveDatasetId(datasetId);
    setActiveAnalysisId(analysisId);
    setRenderView("regional2d");
    router.push("/explorer");
  };

  const areaStats = (apolloHazard.data?.area_stats ?? {}) as Record<string, { fraction_of_valid_pct?: number }>;
  const lowPct = areaStats.LOW_MAPPED_HAZARD?.fraction_of_valid_pct;
  const cautionPct = areaStats.CAUTION?.fraction_of_valid_pct;
  const highPct = areaStats.HIGH_MAPPED_HAZARD?.fraction_of_valid_pct;
  const unknownPct = areaStats.UNKNOWN?.fraction_of_valid_pct;

  const workflowStages = [
    {
      step: "01",
      title: "Observe",
      desc: "Ingest IAU_2015:30100 lunar GeoTIFFs or calibrated regional imagery with native GSD fidelity.",
      href: "/analysis",
      icon: Eye,
    },
    {
      step: "02",
      title: "Detect",
      desc: "Run checkpoint-agnostic YOLO boulder segmentation across Quick, Regional, or Precision scan profiles.",
      href: "/explorer",
      icon: Sparkles,
    },
    {
      step: "03",
      title: "Understand",
      desc: "Tune physical diameter, density, and DEM slope cutoffs in real time while preserving unknown flags.",
      href: "/hazards",
      icon: Layers,
    },
    {
      step: "04",
      title: "Plan",
      desc: "Screen SE(2) lander footprints, compute A* rover routes, and evaluate Monte Carlo exposure.",
      href: "/mission",
      icon: Compass,
    },
  ];

  const capabilityCards = [
    {
      title: "Hazard Intelligence",
      desc: "Dynamic threshold tuning, DEM terrain roughness, visibility masks & model evidence.",
      href: "/hazards",
      icon: ShieldAlert,
    },
    {
      title: "Landing Planning",
      desc: "Exact Shapely SE(2) footprint screening across 1.0 m / 15° candidate grids.",
      href: "/mission",
      icon: Compass,
    },
    {
      title: "Rover Navigation",
      desc: "Admissible A* traverse planning with obstacle inflation and unknown-terrain blocking.",
      href: "/mission",
      icon: Navigation,
    },
  ];

  const backendReady = health.data?.status === "ok" || health.data?.status === "healthy";
  const introTelemetry = {
    hazardPct: {
      low: typeof lowPct === "number" ? lowPct : null,
      caution: typeof cautionPct === "number" ? cautionPct : null,
      high: typeof highPct === "number" ? highPct : null,
      unknown: typeof unknownPct === "number" ? unknownPct : null,
    },
    boulderCount:
      typeof apolloBoulders.data?.total_matched === "number"
        ? apolloBoulders.data.total_matched
        : null,
    backendStatus: health.data ? (backendReady ? ("ONLINE" as const) : ("OFFLINE" as const)) : null,
  };

  return (
    <>
      {introState.open && (
        <IntroOverlay
          key={introState.run}
          telemetry={introTelemetry}
          seekTime={introState.seekTime}
          onClose={() => setIntroState((s) => ({ ...s, open: false, seekTime: null }))}
        />
      )}
      <div
        aria-hidden={introState.open || undefined}
        inert={introState.open ? true : undefined}
      >
      <AppShell
      title="Overview"
      subtitle="Planetary Intelligence Entry"
      topBarActions={
        <Link href="/workspace" className="text-[11px] text-[var(--text-muted)] hover:text-[var(--text-primary)]">
          Legacy Workspace
        </Link>
      }
    >
      <div className="mx-auto max-w-6xl space-y-6 pb-6">
        {/* Cinematic Hero */}
        <motion.section
          initial={reduceMotion ? false : { opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.28, ease: "easeOut" }}
          className="relative overflow-hidden rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 lg:p-7"
        >
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -top-24 -right-24 h-80 w-80 rounded-full bg-[var(--accent-primary)]/5 blur-3xl"
          />
          <div className="relative grid items-center gap-8 lg:grid-cols-[1.25fr_1fr]">
            <div>
              <div className="font-mono-tech inline-flex items-center gap-2 rounded-full border border-[var(--accent-primary)]/30 bg-[var(--accent-primary)]/8 px-3 py-1 text-[11px] tracking-wider text-[var(--accent-primary)]">
                IAU_2015:30100 · LUNAR SURFACE INTELLIGENCE
              </div>
              <h2 className="font-display mt-4 text-3xl font-bold leading-[1.1] tracking-tight text-[var(--text-primary)] sm:text-4xl">
                Beyond the visible.
                <br />
                Into the measurable.
              </h2>
              <p className="mt-4 max-w-xl text-sm leading-relaxed text-[var(--text-secondary)]">
                LUNARIS transforms high-resolution orbital imagery into georeferenced boulder outlines,
                metric hazard surfaces, explicit uncertainty layers, and spacecraft-specific mission screening.
              </p>

              <div className="mt-6 flex flex-wrap items-center gap-3">
                <Button variant="primary" size="md" onClick={openApollo17Explorer}>
                  Explore Apollo 17
                  <ArrowRight className="h-4 w-4" />
                </Button>
                <Button variant="secondary" size="md" onClick={() => router.push("/analysis?step=upload")}>
                  <FlaskConical className="h-4 w-4" />
                  Start New Analysis
                </Button>
                {recentTarget && (
                  <Button
                    variant="ghost"
                    size="md"
                    onClick={() => openRecentAnalysis(recentTarget.analysis_id, recentTarget.dataset_id)}
                  >
                    Continue {recentTarget.analysis_id}
                  </Button>
                )}
              </div>

              {experienceLevel === "guided" && (
                <p className="mt-4 text-xs text-[var(--text-muted)]">
                  Guided Mode active: start with <strong>Explore Apollo 17</strong> to inspect mapped boulders on the 0.6 m/px LROC NAC orthomosaic.
                </p>
              )}
            </div>

            {/* Signature Real Lunar Imagery Frame */}
            <div className="relative overflow-hidden rounded-md border border-[var(--border-strong)] bg-[#06080d]">
              <img
                src="/assets/apollo17-preview.png"
                alt="Apollo 17 Taurus-Littrow 0.6 m/px LROC NAC orthomosaic"
                className="h-64 w-full object-cover sm:h-72"
              />
              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-subtle)] bg-[var(--bg-well)]/95 px-3.5 py-2 text-[11px] text-[#e8edf5]">
                <span className="font-mono-tech">Apollo 17 · 504×504 m · 0.60 m/px NAC</span>
                <span className="font-mono-tech text-[var(--accent-primary)]">
                  {apolloAnalysis ? "Cached Baseline" : "Demo Reference"}
                </span>
              </div>
            </div>
          </div>
        </motion.section>

        {/* 4-Stage Product Workflow */}
        <section aria-labelledby="workflow-heading">
          <div className="mb-3 flex items-baseline justify-between">
            <h3 id="workflow-heading" className="font-display text-xs font-semibold uppercase tracking-[0.05em] text-[var(--text-secondary)]">
              Scientific Workflow
            </h3>
            <span className="text-xs text-[var(--text-muted)]">Click any stage to enter directly</span>
          </div>
          <div className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
            {workflowStages.map((st) => {
              const Icon = st.icon;
              return (
                <Link
                  key={st.step}
                  href={st.href}
                  className="group rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 transition-colors duration-150 hover:border-[var(--border-strong)] hover:bg-[var(--bg-hover)]"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono-tech text-xs font-semibold text-[var(--accent-primary)]">
                      {st.step}
                    </span>
                    <Icon className="h-4 w-4 text-[var(--text-muted)] transition-colors group-hover:text-[var(--accent-primary)]" />
                  </div>
                  <div className="font-display mt-3 text-base font-semibold text-[var(--text-primary)]">
                    {st.title}
                  </div>
                  <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-secondary)]">
                    {st.desc}
                  </p>
                </Link>
              );
            })}
          </div>
        </section>

        {/* Signature Apollo 17 Preview + Recent Analyses */}
        <section className="grid gap-4 lg:grid-cols-[1.1fr_1.2fr]">
          <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <div className="flex items-center justify-between">
              <h3 className="font-display text-sm font-semibold text-[var(--text-primary)]">
                Signature Scientific Baseline — Apollo 17
              </h3>
              <span className="font-mono-tech text-[11px] text-[var(--text-muted)]">
                {apolloAnalysis?.analysis_id ?? "Demo Ready"}
              </span>
            </div>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">
              Cached Taurus-Littrow baseline combining 0.60 m/px orthomosaic detections with native 2.0 m/px DEM slope.
            </p>

            <div className="mt-3.5 grid grid-cols-3 gap-2.5">
              <div className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-2.5">
                <div className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">Profile</div>
                <div className="font-mono-tech mt-1 text-xs font-semibold text-[var(--text-primary)]">
                  {apolloAnalysis?.inference_profile ?? "regional_scan"}
                </div>
              </div>
              <div className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-2.5">
                <div className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">Revision</div>
                <div className="font-mono-tech mt-1 text-xs font-semibold text-[var(--accent-primary)]">
                  {apolloAnalysis?.active_revision_id ?? "rev_0000"}
                </div>
              </div>
              <div className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-2.5">
                <div className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">Heights</div>
                <div className="font-mono-tech mt-1 text-xs font-semibold text-[var(--text-secondary)]">
                  null (unavailable)
                </div>
              </div>
            </div>

            {apolloHazard.data && (
              <div className="mt-4">
                <div className="mb-1.5 flex items-center justify-between text-[11px] text-[var(--text-secondary)]">
                  <span>Valid Classified Area Distribution (v{apolloHazard.data.hazard_version})</span>
                  <span className="font-mono-tech">10×10 m window</span>
                </div>
                <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-[var(--bg-elevated)]">
                  {typeof lowPct === "number" && (
                    <div style={{ width: `${lowPct}%` }} className="bg-[var(--hazard-low)]" title={`Low: ${lowPct.toFixed(1)}%`} />
                  )}
                  {typeof cautionPct === "number" && (
                    <div style={{ width: `${cautionPct}%` }} className="bg-[var(--hazard-caution)]" title={`Caution: ${cautionPct.toFixed(1)}%`} />
                  )}
                  {typeof highPct === "number" && (
                    <div style={{ width: `${highPct}%` }} className="bg-[var(--hazard-high)]" title={`High: ${highPct.toFixed(1)}%`} />
                  )}
                  {typeof unknownPct === "number" && (
                    <div style={{ width: `${unknownPct}%` }} className="bg-[var(--hazard-unknown)]" title={`Unknown: ${unknownPct.toFixed(1)}%`} />
                  )}
                </div>
                <div className="font-mono-tech mt-2 flex flex-wrap gap-4 text-[11px] text-[var(--text-secondary)]">
                  <span>Low {lowPct?.toFixed(1) ?? "—"}%</span>
                  <span>Caution {cautionPct?.toFixed(1) ?? "—"}%</span>
                  <span>High {highPct?.toFixed(1) ?? "—"}%</span>
                  <span>Unknown {unknownPct?.toFixed(1) ?? "—"}%</span>
                </div>
              </div>
            )}

            <div className="mt-5 flex flex-wrap gap-2">
              <Button size="sm" variant="primary" onClick={openApollo17Explorer}>
                <Globe className="h-3.5 w-3.5" />
                Inspect in Lunar Explorer
              </Button>
              <Link href="/hazards">
                <Button size="sm" variant="secondary">
                  Open Hazard Intelligence
                </Button>
              </Link>
            </div>
          </div>

          <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <div className="flex items-center justify-between">
              <h3 className="font-display text-sm font-semibold text-[var(--text-primary)]">
                Recent Persisted Analyses
              </h3>
              <Link href="/analysis" className="text-xs font-medium text-[var(--accent-primary)] hover:underline">
                View All →
              </Link>
            </div>

            {isLoadingAnalyses ? (
              <div className="mt-4 space-y-2">
                <div className="h-10 animate-pulse rounded bg-[var(--bg-elevated)]" />
                <div className="h-10 animate-pulse rounded bg-[var(--bg-elevated)]" />
              </div>
            ) : analyses.length === 0 ? (
              <p className="mt-4 text-xs text-[var(--text-secondary)]">
                No persisted analysis sessions yet. Click <strong>Start New Analysis</strong> or <strong>Explore Apollo 17</strong> to begin.
              </p>
            ) : (
              <div className="mt-3 divide-y divide-[var(--border-subtle)]">
                {analyses.slice(0, 5).map((an) => (
                  <div key={an.analysis_id} className="flex items-center justify-between gap-3 py-2.5">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono-tech truncate text-xs font-medium text-[var(--text-primary)]">
                          {an.analysis_id}
                        </span>
                        <span className="rounded-[3px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-1.5 py-0.5 font-mono-tech text-[10px] text-[var(--text-secondary)]">
                          {an.dataset_id}
                        </span>
                      </div>
                      <div className="mt-0.5 text-[11px] text-[var(--text-muted)]">
                        {an.inference_profile} · {an.model_id} · {an.execution_state}
                      </div>
                    </div>
                    <Button
                      size="xs"
                      variant="secondary"
                      onClick={() => openRecentAnalysis(an.analysis_id, an.dataset_id)}
                    >
                      Open
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>

        {/* Mission Capabilities Strip */}
        <section>
          <h3 className="font-display mb-3 text-xs font-semibold uppercase tracking-[0.05em] text-[var(--text-secondary)]">
            Mission Capabilities
          </h3>
          <div className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
            {capabilityCards.map((c) => {
              const Icon = c.icon;
              return (
                <Link
                  key={c.title}
                  href={c.href}
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 transition-colors duration-150 hover:border-[var(--border-strong)] hover:bg-[var(--bg-hover)]"
                >
                  <Icon className="h-4 w-4 text-[var(--accent-secondary)]" />
                  <div className="font-display mt-2.5 text-sm font-semibold text-[var(--text-primary)]">
                    {c.title}
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">{c.desc}</p>
                </Link>
              );
            })}
          </div>
        </section>

        {/* Restrained Scientific Status Footer */}
        <footer className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-2.5 text-[11px] text-[var(--text-secondary)]">
          <div>
            <strong>Provisional Scientific Notice:</strong> Fallback detector{" "}
            <span className="font-mono-tech">EXP-C (yolo26s-seg)</span> is active for research screening; Gates G1 &amp; G2 remain{" "}
            <span className="font-mono-tech text-[var(--status-amber-text)]">
              {readiness.data?.g1_detector_passed ? "PASSED" : "NOT_PASSED"}
            </span>
            . Outputs are not flight certification.
          </div>
          <div className="font-mono-tech text-[10px] text-[var(--text-muted)]">
            {backendReady ? "API Ready" : "API Checking"} · {datasets.data?.length ?? 0} dataset(s) · Offline Mode
          </div>
        </footer>
      </div>
    </AppShell>
      </div>
    </>
  );
}
