"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import gsap from "gsap";
import {
  ArrowRight,
  Compass,
  Eye,
  FlaskConical,
  Globe,
  Layers,
  Minus,
  Plus,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import {
  OverviewHeroMoon,
  type HeroMoonMotionState,
  type OverviewHeroMoonHandle,
} from "@/components/overview/OverviewHeroMoon";
import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Primitives";
import { useActiveSession } from "@/hooks/useActiveSession";
import {
  useBoulderSpatialQuery,
  useDatasetMetadataQuery,
  useDatasetsQuery,
  useHazardSummaryQuery,
  useHealthQuery,
  useReadinessQuery,
} from "@/hooks/useLunarisQueries";
import { getBoulderDiameterM } from "@/lib/hazards/boulderAnalytics";
import { useWorkspaceStore } from "@/stores/workspaceStore";

const IntroOverlay = dynamic(() => import("@/components/landing/IntroOverlay"), {
  ssr: false,
});

// Tracks whether the initial cinematic IntroOverlay has already run in this browser page load
// (resets on full browser refresh; persists across client-side Overview <-> route navigation).
let hasPlayedIntroThisLoad = false;

export default function OverviewPage() {
  const router = useRouter();
  const { analyses, activeAnalysis, isLoadingAnalyses } = useActiveSession();
  const {
    setActiveDatasetId,
    setActiveAnalysisId,
    setRenderView,
    setGlobeMode,
    reducedMotionPref,
  } = useWorkspaceStore();

  const health = useHealthQuery();
  const readiness = useReadinessQuery();
  const datasets = useDatasetsQuery();

  const apolloAnalysis =
    analyses.find((a) => a.dataset_id === "apollo17" && a.is_demonstration) ??
    analyses.find((a) => a.dataset_id === "apollo17") ??
    null;

  const recentTarget = activeAnalysis ?? analyses[0] ?? null;
  const primaryAnalysis = recentTarget ?? apolloAnalysis;
  const primaryAnalysisId = primaryAnalysis?.analysis_id ?? null;
  const primaryDatasetId = primaryAnalysis?.dataset_id ?? "apollo17";

  const apolloHazard = useHazardSummaryQuery(apolloAnalysis?.analysis_id ?? null);
  const apolloBoulders = useBoulderSpatialQuery(
    apolloAnalysis?.analysis_id ?? null,
    { minConfidence: null, minDiameterM: null, geometryMode: "centroid" },
    Boolean(apolloAnalysis?.analysis_id)
  );

  const hasPrimaryDataset = Boolean(datasets.data?.some((d) => d.dataset_id === primaryDatasetId));
  const primaryDatasetMeta = useDatasetMetadataQuery(hasPrimaryDataset ? primaryDatasetId : null);
  const primaryBoulders = useBoulderSpatialQuery(
    primaryAnalysisId,
    { minConfidence: null, minDiameterM: null, geometryMode: "centroid" },
    Boolean(primaryAnalysisId)
  );

  const [introState, setIntroState] = useState<{
    checked: boolean;
    open: boolean;
    seekTime: number | null;
    run: number;
  }>({
    checked: false,
    open: false,
    seekTime: null,
    run: 0,
  });
  const introStartedRef = useRef(false);
  const reducedRef = useRef(reducedMotionPref);
  reducedRef.current = reducedMotionPref;

  useEffect(() => {
    const open = (seekTime: number | null) =>
      setIntroState((s) => ({ checked: true, open: true, seekTime, run: s.run + 1 }));

    if (!introStartedRef.current) {
      introStartedRef.current = true;
      try {
        const params = new URLSearchParams(window.location.search);
        const skipIntro = params.get("intro") === "0";
        const forced = params.get("intro") === "1";
        const devSeekRaw = process.env.NODE_ENV !== "production" ? params.get("introT") : null;
        const devSeekNum = devSeekRaw !== null && devSeekRaw.trim() !== "" ? Number(devSeekRaw) : null;
        const seekTime =
          devSeekNum !== null && Number.isFinite(devSeekNum) && devSeekNum >= 0 ? devSeekNum : null;
        const prefersReduced =
          window.matchMedia("(prefers-reduced-motion: reduce)").matches ||
          document.documentElement.getAttribute("data-reduced-motion") === "reduce" ||
          reducedRef.current === "reduce";
        const shouldPlayIntro = forced || seekTime !== null || !hasPlayedIntroThisLoad;
        if (!skipIntro && shouldPlayIntro && (!prefersReduced || forced || seekTime !== null)) {
          hasPlayedIntroThisLoad = true;
          if (forced) {
            window.history.replaceState(null, "", window.location.pathname);
          }
          open(seekTime);
        } else {
          hasPlayedIntroThisLoad = true;
          setIntroState((s) => ({ ...s, checked: true, open: false }));
        }
      } catch {
        hasPlayedIntroThisLoad = true;
        setIntroState((s) => ({ ...s, checked: true, open: false }));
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

  const rootRef = useRef<HTMLDivElement | null>(null);
  const heroMoonRef = useRef<OverviewHeroMoonHandle | null>(null);
  const compassNeedleRef = useRef<HTMLSpanElement | null>(null);
  const moonMotionRef = useRef<HeroMoonMotionState>({
    riseY: 0,
    moonOpacity: 1,
    rimIntensity: 0.9,
  });

  // Orchestrated GSAP load sequence once Overview is visible (< 2.1 s, StrictMode-safe)
  useEffect(() => {
    if (!introState.checked || introState.open) return;

    if (reduceMotion) {
      moonMotionRef.current = { riseY: 0, moonOpacity: 1, rimIntensity: 0.9 };
      return;
    }

    const scopeEl = rootRef.current;
    if (!scopeEl) return;

    moonMotionRef.current.riseY = -0.75;
    moonMotionRef.current.moonOpacity = 0;
    moonMotionRef.current.rimIntensity = 0;

    const ctx = gsap.context(() => {
      const tl = gsap.timeline({ defaults: { overwrite: "auto" } });

      // 1. Moon rises and settles (~1.15 s, expo out)
      tl.to(
        moonMotionRef.current,
        {
          riseY: 0,
          moonOpacity: 1,
          duration: 1.15,
          ease: "expo.out",
        },
        0
      );

      // 2. Cool-blue limb rim brightens
      tl.to(
        moonMotionRef.current,
        {
          rimIntensity: 0.92,
          duration: 0.75,
          ease: "power2.out",
        },
        0.5
      );

      // 3. Floating callout leader line draws in + badge settles (ends ~2.05 s)
      const leader = scopeEl.querySelector(".overview-callout-line") as SVGGeometryElement | null;
      if (leader && typeof leader.getTotalLength === "function") {
        const len = leader.getTotalLength();
        tl.fromTo(
          leader,
          { strokeDasharray: len, strokeDashoffset: len },
          { strokeDashoffset: 0, duration: 0.55, ease: "expo.out" },
          1.25
        );
      }

      const calloutCard = scopeEl.querySelector(".overview-callout-card");
      if (calloutCard) {
        tl.fromTo(
          calloutCard,
          { opacity: 0, y: 6 },
          { opacity: 1, y: 0, duration: 0.45, ease: "power3.out" },
          1.45
        );
      }
    }, scopeEl);

    return () => {
      ctx.revert();
      // Ensure Moon remains visible if StrictMode or fast navigation unmounts mid-tween
      moonMotionRef.current = { riseY: 0, moonOpacity: 1, rimIntensity: 0.9 };
    };
  }, [introState.checked, introState.open, reduceMotion]);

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

  const primaryFeatures = useMemo(
    () => primaryBoulders.data?.features ?? [],
    [primaryBoulders.data?.features]
  );

  // Largest real boulder for the Hero floating callout
  const peakBoulder = useMemo(() => {
    let best: { id: string; diamM: number } | null = null;
    for (const feat of primaryFeatures) {
      const d = getBoulderDiameterM(feat);
      if (d !== null && (!best || d > best.diamM)) {
        best = { id: feat.properties.boulder_id, diamM: d };
      }
    }
    return best;
  }, [primaryFeatures]);

  const areaStats = (apolloHazard.data?.area_stats ?? {}) as Record<
    string,
    { pct_of_observed?: number; pct_of_grid?: number; fraction_of_valid_pct?: number }
  >;
  const getApolloPct = (key: string): number | undefined => {
    const entry = areaStats[key];
    if (!entry) return undefined;
    const val = entry.pct_of_observed ?? entry.fraction_of_valid_pct ?? entry.pct_of_grid;
    return typeof val === "number" && Number.isFinite(val) ? val : undefined;
  };
  const lowPct = getApolloPct("LOW_MAPPED_HAZARD");
  const cautionPct = getApolloPct("CAUTION");
  const highPct = getApolloPct("HIGH_MAPPED_HAZARD");
  const unknownPct = getApolloPct("UNKNOWN");

  const workflowStages = [
    {
      step: "01",
      title: "Observe",
      desc: "Ingest lunar GeoTIFF or regional imagery at native scale.",
      href: "/analysis",
      icon: Eye,
    },
    {
      step: "02",
      title: "Detect",
      desc: "Segment boulders across Quick, Regional, or Precision profiles.",
      href: "/explorer",
      icon: Sparkles,
    },
    {
      step: "03",
      title: "Understand",
      desc: "Tune hazard thresholds while preserving unknown-terrain flags.",
      href: "/hazards",
      icon: Layers,
    },
    {
      step: "04",
      title: "Plan",
      desc: "Screen landing sites, rover traverses, and Monte Carlo exposure.",
      href: "/mission",
      icon: Compass,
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
          onClose={() => setIntroState((s) => ({ ...s, checked: true, open: false, seekTime: null }))}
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
          <div ref={rootRef} className="mx-auto max-w-[1440px] space-y-5 pb-6">
            {/* Full-Width Mission Control Hero with Large Cropped 3D Moon */}
            <section
              aria-label="Lunar Mission Control Hero"
              className="lunaris-hero-shell relative flex min-h-[500px] w-full flex-col justify-between overflow-hidden border border-[var(--border-subtle)] p-6 text-[#E6EDF3] sm:min-h-[560px] sm:p-8 lg:min-h-[600px]"
            >
              {/* Mount 3D Hero Moon only once IntroOverlay is closed so WebGL contexts never collide */}
              {introState.checked && !introState.open && (
                <OverviewHeroMoon
                  ref={heroMoonRef}
                  motionStateRef={moonMotionRef}
                  reducedMotion={reduceMotion}
                  onRotationDeg={(deg) => {
                    if (compassNeedleRef.current) {
                      compassNeedleRef.current.style.transform = `rotate(${deg.toFixed(1)}deg)`;
                    }
                  }}
                />
              )}

              {/* Subtle top-left readability scrim over bright limb */}
              <div
                aria-hidden="true"
                className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_68%_65%_at_18%_25%,rgba(6,9,15,0.78)_0%,rgba(6,9,15,0.30)_52%,transparent_100%)]"
              />

              {/* Left Headline & CTAs */}
              <div className="relative z-10 max-w-xl min-[560px]:pr-44 sm:pr-12">
                <div className="lunaris-hero-glass inline-flex items-center gap-2 rounded-full px-3 py-1 font-mono-tech text-[10px] tracking-[0.08em] text-[#cbd5e1] uppercase">
                  <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent-live)] lunaris-live-pulse" />
                  <span>
                    {primaryDatasetId} · {primaryAnalysis?.active_revision_id ?? "rev_0000_ai_baseline"}
                  </span>
                </div>

                <h2 className="font-display mt-4 text-3xl font-bold leading-[1.08] tracking-tight text-white sm:text-4xl lg:text-[44px]">
                  Beyond the visible.
                  <br />
                  <span className="lunaris-headline-gradient">Into the measurable.</span>
                </h2>

                <p className="mt-3.5 max-w-md text-sm leading-relaxed text-[#9aa6b5]">
                  Transform lunar orbital imagery into georeferenced boulder maps, metric hazard
                  surfaces, and spacecraft mission screening.
                </p>

                <div className="mt-6 flex flex-wrap items-center gap-2.5">
                  <Button
                    variant="primary"
                    size="md"
                    onClick={openApollo17Explorer}
                    className="rounded-full px-5 active:scale-[0.97] transition-transform duration-100"
                  >
                    Explore Apollo 17
                    <ArrowRight className="h-4 w-4" />
                  </Button>
                  <Button
                    variant="secondary"
                    size="md"
                    onClick={() => router.push("/analysis?step=upload")}
                    className="lunaris-hero-glass rounded-full border-white/15 px-4 text-[#e2e8f0] hover:bg-white/10 active:scale-[0.97] transition-transform duration-100"
                  >
                    <FlaskConical className="h-4 w-4" />
                    Start New Analysis
                  </Button>
                  {recentTarget && (
                    <Button
                      variant="ghost"
                      size="md"
                      onClick={() => openRecentAnalysis(recentTarget.analysis_id, recentTarget.dataset_id)}
                      className="rounded-full text-[#cbd5e1] hover:bg-white/10 hover:text-white active:scale-[0.97] transition-transform duration-100"
                    >
                      Continue {recentTarget.analysis_id}
                    </Button>
                  )}
                </div>
              </div>

              {/* Floating Glass Callout + Leader Line anchored to sunlit upper-right limb (hidden < 560px) */}
              <div className="pointer-events-none absolute right-6 top-8 z-20 hidden min-[560px]:block sm:right-10 sm:top-12">
                <div className="relative flex flex-col items-end">
                  <Link
                    href="/hazards"
                    className="overview-callout-card lunaris-hero-glass pointer-events-auto flex max-w-[245px] flex-col gap-0.5 rounded-xl px-3.5 py-2 transition-colors hover:border-[#38bdf8]/55"
                  >
                    <div className="flex items-center gap-1.5 font-mono-tech text-[10px] font-semibold text-[#e2e8f0]">
                      <ShieldAlert className="h-3 w-3 shrink-0 text-[#38bdf8]" />
                      <span className="truncate">
                        {peakBoulder
                          ? `Boulder Peak · ${peakBoulder.id}`
                          : `${primaryDatasetMeta.data?.name ?? "Apollo 17 Baseline"}`}
                      </span>
                    </div>
                    <div className="font-mono-tech text-[10px] text-[#94a3b8]">
                      {peakBoulder
                        ? `Max equiv. Ø ${peakBoulder.diamM.toFixed(1)} m · ${primaryFeatures.length} mapped`
                        : primaryDatasetMeta.data?.gsd_m_per_px
                          ? `${primaryDatasetMeta.data.gsd_m_per_px.toFixed(2)} m/px LROC NAC`
                          : "Taurus-Littrow 0.60 m/px NAC"}
                    </div>
                  </Link>

                  <svg
                    width="120"
                    height="78"
                    viewBox="0 0 120 78"
                    className="-mt-0.5 mr-32 overflow-visible"
                    aria-hidden="true"
                  >
                    <polyline
                      points="106,2 64,2 14,66"
                      fill="none"
                      stroke="#38bdf8"
                      strokeOpacity="0.78"
                      strokeWidth="1.25"
                      className="overview-callout-line"
                    />
                    <circle cx="14" cy="66" r="5" fill="#00f5d4" fillOpacity="0.22" />
                    <circle cx="14" cy="66" r="2.3" fill="#00f5d4" />
                  </svg>
                </div>
              </div>

              {/* Bottom Controls Row: Centered Compass & Zoom */}
              <div className="relative z-20 mt-8 flex items-end justify-center">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => heroMoonRef.current?.zoomOut()}
                    title="Zoom out hero Moon"
                    aria-label="Zoom out hero Moon"
                    className="lunaris-hero-glass flex h-7 w-7 items-center justify-center rounded-full text-[#cbd5e1] transition-transform duration-100 hover:text-white active:scale-95"
                  >
                    <Minus className="h-3.5 w-3.5" />
                  </button>

                  <button
                    type="button"
                    onClick={() => heroMoonRef.current?.resetView()}
                    title="Reset Moon view"
                    aria-label="Lunar orientation compass"
                    className="lunaris-hero-glass relative flex h-10 w-10 items-center justify-center rounded-full transition-transform duration-100 active:scale-95"
                  >
                    <span
                      ref={compassNeedleRef}
                      className="absolute inset-1 rounded-full border border-transparent border-t-[#00f5d4] transition-transform duration-75"
                    />
                    <span className="h-1.5 w-1.5 rounded-full bg-[#38bdf8]" />
                  </button>

                  <button
                    type="button"
                    onClick={() => heroMoonRef.current?.zoomIn()}
                    title="Zoom in hero Moon"
                    aria-label="Zoom in hero Moon"
                    className="lunaris-hero-glass flex h-7 w-7 items-center justify-center rounded-full text-[#cbd5e1] transition-transform duration-100 hover:text-white active:scale-95"
                  >
                    <Plus className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            </section>

            {/* 4-Stage Scientific Workflow (Preserved & Restyled) */}
            <section aria-labelledby="workflow-heading">
              <div className="mb-3 flex items-baseline justify-between">
                <h3
                  id="workflow-heading"
                  className="font-display text-xs font-semibold uppercase tracking-[0.05em] text-[var(--text-secondary)]"
                >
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
                      className="lunaris-bento-card group p-4"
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

            {/* Signature Apollo 17 Baseline + Recent Persisted Analyses (Preserved & Restyled) */}
            <section className="grid gap-4 lg:grid-cols-[1.1fr_1.2fr]">
              <div className="lunaris-bento-card p-5">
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
                  <div className="lunaris-slot-well rounded-xl border border-[var(--border-subtle)] p-2.5">
                    <div className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">Profile</div>
                    <div className="font-mono-tech mt-1 text-xs font-semibold text-[var(--text-primary)]">
                      {apolloAnalysis?.inference_profile ?? "regional_scan"}
                    </div>
                  </div>
                  <div className="lunaris-slot-well rounded-xl border border-[var(--border-subtle)] p-2.5">
                    <div className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">Revision</div>
                    <div className="font-mono-tech mt-1 text-xs font-semibold text-[var(--accent-primary)]">
                      {apolloAnalysis?.active_revision_id ?? "rev_0000"}
                    </div>
                  </div>
                  <div className="lunaris-slot-well rounded-xl border border-[var(--border-subtle)] p-2.5">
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
                  <Button
                    size="sm"
                    variant="primary"
                    onClick={openApollo17Explorer}
                    className="rounded-full px-4 active:scale-[0.97] transition-transform duration-100"
                  >
                    <Globe className="h-3.5 w-3.5" />
                    Inspect in Lunar Explorer
                  </Button>
                  <Link href="/hazards">
                    <Button
                      size="sm"
                      variant="secondary"
                      className="rounded-full px-4 active:scale-[0.97] transition-transform duration-100"
                    >
                      Open Hazard Intelligence
                    </Button>
                  </Link>
                </div>
              </div>

              <div className="lunaris-bento-card p-5">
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
                          className="rounded-full px-3 active:scale-[0.97] transition-transform duration-100"
                        >
                          Open
                        </Button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </section>

            {/* Restrained Scientific Status Footer */}
            <footer className="lunaris-bento-card flex flex-wrap items-center justify-between gap-3 px-5 py-2.5 text-[11px] text-[var(--text-secondary)]">
              <div className="flex items-center gap-2">
                <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-amber-400" aria-hidden="true" />
                <span className="font-mono-tech text-[var(--status-amber-text)]">
                  G1 · {readiness.data?.g1_detector_passed ? "Passed" : "Provisional"}
                </span>
                <span className="text-[var(--text-muted)]">·</span>
                <span>Research screening only</span>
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
