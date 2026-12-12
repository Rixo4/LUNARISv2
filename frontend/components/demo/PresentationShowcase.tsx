"use client";

import React, { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  ExternalLink,
  Layers,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/Primitives";
import { useWorkspaceStore } from "@/stores/workspaceStore";

export interface PresentationScene {
  index: number;
  code: string;
  title: string;
  subtitle: string;
  route: string;
  headlineMetric: string;
  metricLabel: string;
  summary: string;
  provenanceNote: string;
}

export const PRESENTATION_SCENES: PresentationScene[] = [
  {
    index: 0,
    code: "01",
    title: "The Moon — Apollo 17 Taurus–Littrow",
    subtitle: "Georeferenced Planetary Coordinate Foundation",
    route: "/",
    headlineMetric: "1,737,400 m",
    metricLabel: "IAU_2015:30100 Lunar Sphere Radius",
    summary:
      "LUNARIS anchors all measurements in an authentic lunar projected CRS across a 504 × 504 m Taurus–Littrow operational region.",
    provenanceNote: "Cached Apollo 17 baseline · Offline localhost mode",
  },
  {
    index: 1,
    code: "02",
    title: "High-Resolution Orthomosaic & DEM",
    subtitle: "0.6 m/px LROC NAC Imagery + 2.0 m/px Terrain",
    route: "/explorer?mode=regional2d",
    headlineMetric: "0.6 m / px",
    metricLabel: "Native Orthomosaic Resolution",
    summary:
      "Dual-resolution planetary layers keep native imagery (840 × 840 px) and DEM elevation/slope (252 × 252 px) strictly registered without upsampling.",
    provenanceNote: "Immutable source GeoTIFFs · Zero external requests",
  },
  {
    index: 2,
    code: "03",
    title: "AI Boulder Segmentation (EXP-C)",
    subtitle: "Checkpoint-Agnostic Perception Engine",
    route: "/analysis",
    headlineMetric: "237",
    metricLabel: "Mapped Boulder Candidates (Regional Scan)",
    summary:
      "Overlapping native-resolution tiled segmentation detects boulder footprints while preserving inference profile provenance and G1 gate transparency.",
    provenanceNote: "EXP-C YOLO26s-seg · Provisional fallback (G1 NOT_PASSED)",
  },
  {
    index: 3,
    code: "04",
    title: "Physical Measurements & Null Honesty",
    subtitle: "Metric Diameters, Area & Missing Height Abstention",
    route: "/analysis?tab=catalogue",
    headlineMetric: "height_m = null",
    metricLabel: "Strict Scientific Abstention",
    summary:
      "Projected polygon area and equivalent diameter are computed in metres, while individual boulder heights remain null where acquisition solar geometry is absent.",
    provenanceNote: "Zero fabricated 3D heights · Explicit missing-input reporting",
  },
  {
    index: 4,
    code: "05",
    title: "Dynamic Lunar Hazard Mapping",
    subtitle: "Moving-Window Density, Abundance & Clearance",
    route: "/hazards",
    headlineMetric: "10 × 10 m",
    metricLabel: "Moving-Window Analysis Grid",
    summary:
      "Separates LOW, MODERATE, and HIGH mapped hazards from UNKNOWN terrain where coverage or illumination is insufficient — never conflating unmapped with safe.",
    provenanceNote: "Polygon-union rock abundance · Cached Stage 03C engine",
  },
  {
    index: 5,
    code: "06",
    title: "Quantitative Uncertainty Intelligence",
    subtitle: "Visibility, Detectability & Evidence Gates",
    route: "/hazards?tab=uncertainty",
    headlineMetric: "4 Layers",
    metricLabel: "Coverage · Visibility · Detectability · Gate",
    summary:
      "Every map cell carries independent evidence availability, shadow/visibility proxy classification, and empirical detectability limits.",
    provenanceNote: "G1/G2 gate status preserved across all downstream panels",
  },
  {
    index: 6,
    code: "07",
    title: "SE(2) Footprint Landing Screening",
    subtitle: "Exact Body + Landing-Foot + Clearance Geometry",
    route: "/mission?tab=landing",
    headlineMetric: "SE(2) 15°",
    metricLabel: "Rotational Footprint Screening",
    summary:
      "Evaluates exact Shapely spacecraft body, footpad, and safety-margin polygons across orientations instead of naive centre-point heuristics.",
    provenanceNote: "Illustrative engineering profiles · Not flight certified",
  },
  {
    index: 7,
    code: "08",
    title: "Rover A* Terrain Navigation",
    subtitle: "Continuous Segment & Slope Validation",
    route: "/mission?tab=rover",
    headlineMetric: "A* + Segments",
    metricLabel: "Clearance & Slope Constrained",
    summary:
      "Plans continuous rover traverses around inflated boulder obstacles and slope constraints while flagging unvalidated or unknown terrain segments.",
    provenanceNote: "Interactive map pickers · Real segment slope telemetry",
  },
  {
    index: 8,
    code: "09",
    title: "Scientific Deliverables & Sealed Exports",
    subtitle: "Reproducible Manifests & SHA-256 Bundles",
    route: "/reports",
    headlineMetric: "SHA-256",
    metricLabel: "Tamper-Evident Export Manifest",
    summary:
      "Audited scientific deliverables, hazard rasters, and reproducible mission-analysis ZIP bundles packaged with backend SHA-256 checksums.",
    provenanceNote: "LUNARIS V3.1 Finals Edition · Team CYBERPUNK",
  },
];

export function PresentationShowcase() {
  const router = useRouter();
  const pathname = usePathname();
  const {
    experienceLevel,
    presentationMode,
    setPresentationMode,
    setExperienceLevel,
  } = useWorkspaceStore();

  const isActive = presentationMode || experienceLevel === "presentation";
  const [sceneIdx, setSceneIdx] = useState(0);

  const exitPresentation = () => {
    setPresentationMode(false);
    if (experienceLevel === "presentation") {
      setExperienceLevel("professional");
    }
  };

  useEffect(() => {
    if (!isActive) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "ArrowRight") {
        e.preventDefault();
        setSceneIdx((i) => Math.min(PRESENTATION_SCENES.length - 1, i + 1));
      } else if (e.key === "ArrowLeft") {
        e.preventDefault();
        setSceneIdx((i) => Math.max(0, i - 1));
      } else if (e.key === "Escape") {
        e.preventDefault();
        setPresentationMode(false);
        setExperienceLevel("professional");
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isActive, setPresentationMode, setExperienceLevel]);

  if (!isActive || pathname === "/hazards") return null;

  const scene = PRESENTATION_SCENES[sceneIdx] ?? PRESENTATION_SCENES[0];

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="LUNARIS Presentation Mode"
      className="fixed inset-0 z-50 flex flex-col justify-between bg-[var(--bg-canvas)]/95 p-6 text-[var(--text-primary)] backdrop-blur-xl sm:p-10"
    >
      {/* Top Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--accent-primary)]/40 bg-[var(--accent-primary)]/12 px-3 py-1 font-mono-tech text-[11px] text-[var(--accent-primary)]">
            <Sparkles className="h-3.5 w-3.5" />
            STARFORGE FINALS SHOWCASE · SCENE {scene.code} / {String(PRESENTATION_SCENES.length).padStart(2, "0")}
          </span>
          <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/35 bg-amber-500/10 px-2.5 py-1 font-mono-tech text-[10px] text-[var(--status-amber-text)]">
            <ShieldAlert className="h-3 w-3" />
            CACHED DEMO · G1/G2 UNPASSED
          </span>
        </div>

        <div className="flex items-center gap-2">
          <Button size="xs" variant="ghost" onClick={() => setSceneIdx(0)}>
            <RotateCcw className="h-3.5 w-3.5" />
            Restart
          </Button>
          <Button size="xs" variant="secondary" onClick={exitPresentation}>
            <X className="h-3.5 w-3.5" />
            Exit (Esc)
          </Button>
        </div>
      </div>

      {/* Center Stage */}
      <div className="mx-auto my-auto grid w-full max-w-5xl gap-8 lg:grid-cols-12 lg:items-center">
        <div className="space-y-4 lg:col-span-7">
          <div className="font-mono-tech text-xs uppercase tracking-[0.2em] text-[var(--accent-primary)]">
            {scene.subtitle}
          </div>
          <h1 className="font-display text-3xl font-semibold tracking-tight text-[var(--text-primary)] sm:text-4xl">
            {scene.title}
          </h1>
          <p className="text-sm leading-relaxed text-[var(--text-secondary)] sm:text-base">{scene.summary}</p>
          <div className="flex flex-wrap items-center gap-3 pt-2">
            <Button
              size="sm"
              variant="primary"
              onClick={() => {
                exitPresentation();
                router.push(scene.route);
              }}
            >
              <ExternalLink className="h-3.5 w-3.5" />
              Inspect Live View ({scene.route})
            </Button>
            <span className="font-mono-tech text-[11px] text-[var(--text-muted)]">{scene.provenanceNote}</span>
          </div>
        </div>

        <div className="rounded-md border border-[var(--border-strong)] bg-[var(--bg-surface)] p-6 lg:col-span-5">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span>Key Scientific Signal</span>
            <Layers className="h-4 w-4 text-[var(--accent-secondary)]" />
          </div>
          <div className="mt-4 font-mono-tech text-3xl font-semibold text-[var(--accent-primary)] sm:text-4xl">
            {scene.headlineMetric}
          </div>
          <div className="mt-1 text-xs font-medium text-[var(--text-secondary)]">{scene.metricLabel}</div>
          <div className="mt-6 border-t border-[var(--border-subtle)] pt-4 text-[11px] leading-relaxed text-[var(--text-muted)]">
            Presentation Mode uses cached Apollo 17 baseline records to keep walkthroughs deterministic without triggering heavy inference reruns.
          </div>
        </div>
      </div>

      {/* Bottom Controls & 10-Scene Strip */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-t border-[var(--border-subtle)] pt-4">
        <div className="flex flex-wrap gap-1.5">
          {PRESENTATION_SCENES.map((s) => (
            <button
              key={s.code}
              type="button"
              onClick={() => setSceneIdx(s.index)}
              className={`rounded-[3px] border px-2.5 py-1 font-mono-tech text-[11px] transition-colors ${
                s.index === sceneIdx
                  ? "border-transparent bg-[var(--accent-primary)] font-semibold text-white"
                  : "border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
              title={s.title}
            >
              {s.code}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          <Button
            size="xs"
            variant="secondary"
            disabled={sceneIdx === 0}
            onClick={() => setSceneIdx((i) => Math.max(0, i - 1))}
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Previous
          </Button>
          <Button
            size="xs"
            variant="primary"
            disabled={sceneIdx === PRESENTATION_SCENES.length - 1}
            onClick={() => setSceneIdx((i) => Math.min(PRESENTATION_SCENES.length - 1, i + 1))}
          >
            Next
            <ArrowRight className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>
    </div>
  );
}
