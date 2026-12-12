"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import {
  HUD_LABELS,
  INTRO_HEADER,
  INTRO_TAGLINE,
  LUNAR_EVENTS,
  SCENE1_CHART,
  TASK_LOG_ROWS,
} from "./landingContent";
import { createRoverRig, type RoverRig } from "./RoverModel";
import type { HudTimelineState } from "./useIntroTimeline";

export interface IntroTelemetryData {
  /** Real Apollo 17 hazard distribution percentages (null when backend offline) */
  hazardPct: {
    low: number | null;
    caution: number | null;
    high: number | null;
    unknown: number | null;
  };
  /** Real Apollo 17 mapped boulder count (null when backend offline) */
  boulderCount: number | null;
  /** Real backend health status string (null when unknown/offline) */
  backendStatus: "ONLINE" | "OFFLINE" | null;
}

interface HudLayerProps {
  hud: HudTimelineState;
  telemetry: IntroTelemetryData;
  visitCount: number;
  onSkip: () => void;
  onEnter: () => void;
  skipButtonRef: React.RefObject<HTMLButtonElement | null>;
  enterButtonRef: React.RefObject<HTMLButtonElement | null>;
}

/** Format live clock matching reference: MM/DD/YYYY HH:MM:SS AM/PM */
function formatClock(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  const mm = pad(d.getMonth() + 1);
  const dd = pad(d.getDate());
  const yyyy = d.getFullYear();
  let h = d.getHours();
  const ampm = h >= 12 ? "PM" : "AM";
  h = h % 12 || 12;
  return `${mm}/${dd}/${yyyy} ${pad(h)}:${pad(d.getMinutes())}:${pad(d.getSeconds())} ${ampm}`;
}

/** Format integer with leading zeros in 000,000,000 style */
function formatZeroPaddedCount(n: number): string {
  const clamped = Math.max(0, Math.min(999_999_999, Math.round(n)));
  const s = String(clamped).padStart(9, "0");
  return `${s.slice(0, 3)},${s.slice(3, 6)},${s.slice(6, 9)}`;
}

/**
 * Evaluate a piecewise cubic Bezier SVG path ("M x0 y0 C ... C ... C ...")
 * at normalized t in [0, 1] without DOM layout reads.
 */
function sampleOrbitPath(d: string, tRaw: number): { x: number; y: number } {
  const nums = d.match(/-?\d+(\.\d+)?/g)?.map(Number) ?? [];
  if (nums.length < 8) return { x: 768, y: 660 };

  const segs: Array<[number, number, number, number, number, number, number, number]> = [];
  let cx = nums[0];
  let cy = nums[1];
  for (let i = 2; i + 5 < nums.length; i += 6) {
    segs.push([cx, cy, nums[i], nums[i + 1], nums[i + 2], nums[i + 3], nums[i + 4], nums[i + 5]]);
    cx = nums[i + 4];
    cy = nums[i + 5];
  }
  if (segs.length === 0) return { x: nums[0], y: nums[1] };

  const t = Math.max(0, Math.min(1, tRaw));
  const scaled = t * segs.length;
  const idx = Math.min(segs.length - 1, Math.floor(scaled));
  const u = scaled - idx;
  const [x0, y0, x1, y1, x2, y2, x3, y3] = segs[idx];
  const mu = 1 - u;
  const x =
    mu * mu * mu * x0 +
    3 * mu * mu * u * x1 +
    3 * mu * u * u * x2 +
    u * u * u * x3;
  const y =
    mu * mu * mu * y0 +
    3 * mu * mu * u * y1 +
    3 * mu * u * u * y2 +
    u * u * u * y3;
  return { x, y };
}

/**
 * Tiny isolated WebGL viewport inside the Scene 6-7 callout card showing a live
 * procedural 6-wheel rover. Pure function of timeline time `t` (scrub-safe).
 */
function RoverCardCanvas({ timeSec, edgeFade }: { timeSec: number; edgeFade: number }) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const ctxRef = useRef<{
    renderer: THREE.WebGLRenderer;
    scene: THREE.Scene;
    camera: THREE.PerspectiveCamera;
    rig: RoverRig;
    lost: boolean;
  } | null>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    // Create a fresh <canvas> per mount so forceContextLoss() on unmount never
    // poisons React StrictMode's remount on the same DOM node.
    const canvas = document.createElement("canvas");
    canvas.style.display = "block";
    canvas.style.width = "100%";
    canvas.style.height = "100%";
    container.appendChild(canvas);

    let renderer: THREE.WebGLRenderer | null = null;
    try {
      renderer = new THREE.WebGLRenderer({
        canvas,
        alpha: true,
        antialias: true,
        powerPreference: "low-power",
      });
    } catch {
      canvas.remove();
      return;
    }

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(194, 114, false);
    renderer.setClearColor(0x000000, 0);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(34, 194 / 114, 0.1, 20);
    const rig = createRoverRig();
    scene.add(rig.group);

    const state = { renderer, scene, camera, rig, lost: false };
    ctxRef.current = state;

    const onContextLost = (e: Event) => {
      e.preventDefault();
      state.lost = true;
    };
    const onContextRestored = () => {
      state.lost = false;
    };
    canvas.addEventListener("webglcontextlost", onContextLost);
    canvas.addEventListener("webglcontextrestored", onContextRestored);

    return () => {
      canvas.removeEventListener("webglcontextlost", onContextLost);
      canvas.removeEventListener("webglcontextrestored", onContextRestored);
      ctxRef.current = null;
      rig.dispose();
      renderer?.dispose();
      renderer?.forceContextLoss();
      canvas.remove();
    };
  }, []);

  useEffect(() => {
    const c = ctxRef.current;
    if (!c || c.lost) return;
    c.rig.update(timeSec, c.camera, edgeFade);
    c.renderer.render(c.scene, c.camera);
  }, [timeSec, edgeFade]);

  return <div ref={containerRef} className="h-full w-full" aria-hidden="true" />;
}

const SCENE1_Y_TICKS = [9, 8, 7, 6, 5, 4, 3, 2, 1, 0, -1, -2, -3, -4, -5, -6];

export function HudLayer({
  hud,
  telemetry,
  visitCount,
  onSkip,
  onEnter,
  skipButtonRef,
  enterButtonRef,
}: HudLayerProps) {
  const [clockText, setClockText] = useState<string>(() => formatClock(new Date()));

  useEffect(() => {
    const id = window.setInterval(() => {
      setClockText(formatClock(new Date()));
    }, 1000);
    return () => window.clearInterval(id);
  }, []);

  const activeEvent = LUNAR_EVENTS[hud.eventIndex] ?? LUNAR_EVENTS[0];

  // Precompute Scene 1 bottom chart SVG polyline from real lunarMissions.json (1950..2026)
  const scene1Polyline = useMemo(() => {
    const minY = SCENE1_CHART.minYear;
    const maxY = SCENE1_CHART.maxYear;
    const maxVal = 30;
    const leftX = 140;
    const rightX = 1380;
    const topY = 22;
    const botY = 128;

    const toX = (yr: number) => leftX + ((yr - minY) / (maxY - minY)) * (rightX - leftX);
    const toY = (v: number) => botY - (Math.min(maxVal, v) / maxVal) * (botY - topY);

    const post1959 = SCENE1_CHART.series.filter((p) => p.year >= 1959);
    const stepX = toX(1959);
    const pts = [`${stepX.toFixed(1)},${botY.toFixed(1)}`];
    for (const p of post1959) {
      pts.push(`${toX(p.year).toFixed(1)},${toY(p.cumulative).toFixed(1)}`);
    }
    return {
      baselineEndX: stepX,
      leftX,
      rightX,
      botY,
      points: pts.join(" "),
      toX,
    };
  }, []);

  // Precompute bottom HUD sparkline points (680 x 56 SVG coordinate space)
  const sparkline = useMemo(() => {
    const minY = SCENE1_CHART.minYear;
    const maxY = SCENE1_CHART.maxYear;
    const maxVal = 30;
    const W = 680;
    const H = 56;
    const padX = 8;
    const padY = 6;
    const toX = (yr: number) => padX + ((yr - minY) / (maxY - minY)) * (W - padX * 2);
    const toY = (v: number) => H - padY - (Math.min(maxVal, v) / maxVal) * (H - padY * 2);

    const pts = SCENE1_CHART.series
      .map((p) => `${toX(p.year).toFixed(1)},${toY(p.cumulative).toFixed(1)}`)
      .join(" ");

    return { W, H, pts, toX, toY };
  }, []);

  const currentMissionVal = useMemo(() => {
    let val = 0;
    for (const p of SCENE1_CHART.series) {
      if (p.year <= activeEvent.year) val = p.cumulative;
    }
    return val;
  }, [activeEvent.year]);

  // Event orbit dot + callout card coordinates (1536x1096 reference space)
  const dotT =
    activeEvent.dotStartT +
    (activeEvent.dotEndT - activeEvent.dotStartT) * hud.eventDotSlide;
  const dotPos = useMemo(
    () => sampleOrbitPath(activeEvent.orbitPath, dotT),
    [activeEvent.orbitPath, dotT]
  );

  // Format hazard percentages strictly from real Apollo 17 data (never hard-coded)
  const formatHazardPct = (val: number | null) => {
    if (val === null || !Number.isFinite(val)) return "—";
    const animated = Math.round(val * hud.hudHazardProgress);
    return `${animated}%`;
  };

  // Format boulder counter strictly from real Apollo 17 total_matched
  const boulderDisplay =
    telemetry.boulderCount !== null && Number.isFinite(telemetry.boulderCount)
      ? formatZeroPaddedCount(telemetry.boulderCount * hud.boulderCounterProgress)
      : "—";

  // Active event typed strings
  const monthText = activeEvent.monthYear.slice(
    0,
    Math.round(activeEvent.monthYear.length * Math.min(1, hud.eventTextProgress * 1.45))
  );
  const titleProgress = Math.max(0, Math.min(1, (hud.eventTextProgress - 0.15) / 0.55));
  const titleText = activeEvent.title.slice(0, Math.round(activeEvent.title.length * titleProgress));
  const bodyProgress = Math.max(0, Math.min(1, (hud.eventTextProgress - 0.35) / 0.65));
  const bodyText = activeEvent.body.slice(0, Math.round(activeEvent.body.length * bodyProgress));
  const cardLabelText = activeEvent.objectLabel.slice(
    0,
    Math.round(activeEvent.objectLabel.length * hud.eventCardLabelProgress)
  );

  return (
    <div
      style={{ fontVariantNumeric: "tabular-nums", fontFeatureSettings: '"zero"' }}
      className="font-mono-tech pointer-events-none absolute inset-0 select-none overflow-hidden uppercase tracking-[0.04em] text-[#C9C9C9]"
    >
      {/* === PERSISTENT HEADER (t=0..end, never re-animates) === */}
      <header className="pointer-events-auto absolute top-0 right-[2.5%] left-[2.5%] z-30 flex h-[8.8%] items-center justify-between text-[clamp(11px,0.82vw,13px)] leading-[1.45]">
        {/* Left 2-line metadata block */}
        <div className="min-w-0">
          <div className="flex items-center gap-6 sm:gap-10">
            <span className="truncate text-[#D8D8D8]">{INTRO_HEADER.brandTitle}</span>
            <span className="hidden text-[#B5B5B5] sm:inline">{INTRO_HEADER.versionTag}</span>
          </div>
          <div className="mt-0.5 flex flex-wrap items-center gap-x-4 text-[#B5B5B5] sm:gap-x-6">
            <span>
              <span className="text-[#8E8E8E]">CYCLE</span>{" "}
              <span className="ml-2 text-[#D0D0D0]">• {visitCount}</span>
            </span>
            <span className="hidden sm:inline">
              <span className="text-[#8E8E8E]">TIME</span>{" "}
              <span className="ml-2 tabular-nums text-[#D0D0D0]">• {clockText}</span>
            </span>
          </div>
        </div>

        {/* Center LUNARIS wordmark (~72px width, replaces NASA insignia) */}
        <div
          aria-label="LUNARIS"
          className="font-display pointer-events-none absolute left-1/2 -translate-x-1/2 text-[clamp(13px,1.18vw,18px)] font-bold tracking-[0.22em] text-[#E6E6E6]"
        >
          {INTRO_HEADER.wordmark}
        </div>

        {/* Right SKIP-INTRO / ENTER-LUNARIS controls */}
        <nav aria-label="Intro navigation" className="flex items-center gap-2 text-[#C9C9C9]">
          <button
            ref={skipButtonRef}
            type="button"
            onClick={onSkip}
            className="cursor-pointer bg-transparent px-1 py-0.5 text-inherit uppercase tracking-[0.04em] transition-colors hover:text-white focus:outline-1 focus:outline-[#D8382A]"
          >
            {INTRO_HEADER.skipLabel}
          </button>
          <span aria-hidden="true" className="text-[#8A8A8A]">
            /
          </span>
          <button
            ref={enterButtonRef}
            type="button"
            onClick={onEnter}
            style={
              hud.endPulseTriggered
                ? { animation: "lunaris-enter-pulse 2.4s ease-in-out 1" }
                : undefined
            }
            className="cursor-pointer bg-transparent px-1 py-0.5 text-inherit uppercase tracking-[0.04em] transition-colors hover:text-white focus:outline-1 focus:outline-[#D8382A]"
          >
            {INTRO_HEADER.enterLabel}
          </button>
        </nav>
      </header>

      {/* === SCENE 1: ORBIT SCHEMATIC (0.0 - 4.6s) === */}
      {hud.scene1Opacity > 0.005 && (
        <div
          style={{ opacity: hud.scene1Opacity }}
          className="pointer-events-none absolute top-[8.8%] right-[2.5%] bottom-[1.6%] left-[2.5%] z-10 border border-[#4F4F4F]"
        >
          {/* Upper plot area (81% of frame height) */}
          <div className="relative h-[81%] w-full overflow-hidden">
            {/* Background 1px grid (radially masked ~1.25x Moon radius so lines don't cut across the Moon) */}
            <div
              aria-hidden="true"
              className="absolute inset-0"
              style={{
                backgroundImage:
                  "linear-gradient(to right, #1D1D1D 1px, transparent 1px), linear-gradient(to bottom, #1D1D1D 1px, transparent 1px)",
                backgroundSize: "5.4% 6.25%",
                ...(hud.scene1RevealProgress > 0.02
                  ? {
                      maskImage:
                        "radial-gradient(circle at 50% 47%, transparent 0%, transparent 11.5%, black 18%)",
                      WebkitMaskImage:
                        "radial-gradient(circle at 50% 47%, transparent 0%, transparent 11.5%, black 18%)",
                    }
                  : {}),
              }}
            />

            {/* Left Y-axis ticks: 9 .. -6 */}
            <div className="absolute top-[2%] bottom-[5%] left-[0.8%] flex flex-col justify-between text-[clamp(11px,0.72vw,11px)] text-[#ADADAD]">
              {SCENE1_Y_TICKS.map((tick) => (
                <div key={tick} className="flex items-center gap-1.5 leading-none">
                  <span className="inline-block h-px w-1.5 bg-[#4F4F4F]" />
                  <span className="tabular-nums">{tick}</span>
                </div>
              ))}
            </div>

            {/* Illustrative red lunar orbit arcs over wireframe sphere */}
            <svg
              viewBox="0 0 1460 790"
              preserveAspectRatio="xMidYMid meet"
              className="absolute inset-0 h-full w-full"
              aria-hidden="true"
            >
              <defs>
                {/* Dim red orbit arcs to ~35% opacity over the Moon's disc */}
                <mask id="scene1-moon-dim">
                  <rect x="0" y="0" width="1460" height="790" fill="white" />
                  <circle cx="730" cy="378" r="106" fill="#595959" />
                </mask>
              </defs>

              {/* Optional thin red reveal ring shrinking 1.7x -> 1.08x Moon radius over 0.7..2.1s */}
              {hud.scene1RevealProgress > 0.01 && hud.scene1RevealProgress < 0.99 && (
                <circle
                  cx="730"
                  cy="378"
                  r={104 * (1.7 - 0.62 * (1 - Math.pow(1 - hud.scene1RevealProgress, 2)))}
                  fill="none"
                  stroke="#D8382A"
                  strokeWidth="1"
                  opacity={(1 - hud.scene1RevealProgress) * 0.75}
                />
              )}

              <g mask={hud.scene1RevealProgress > 0.05 ? "url(#scene1-moon-dim)" : undefined}>
              {/* Arc 1 (bottom-left to upper-right) */}
              <path
                d="M 380 560 C 370 675, 575 720, 810 470 C 920 350, 990 250, 1025 140"
                fill="none"
                stroke="#D8382A"
                strokeWidth="1.2"
                pathLength={1}
                strokeDasharray="1"
                strokeDashoffset={1 - Math.min(1, hud.scene1OrbitsProgress * 1.4)}
              />
              <circle cx="380" cy="560" r="3" fill="#D8382A" opacity={hud.scene1OrbitsProgress > 0.05 ? 1 : 0} />

              {/* Arc 2 (wide equatorial sweep) */}
              <path
                d="M 1090 265 C 1380 290, 1410 385, 1020 420 C 560 460, 110 435, 130 335 C 145 275, 290 245, 455 265"
                fill="none"
                stroke="#D8382A"
                strokeWidth="1.1"
                pathLength={1}
                strokeDasharray="1"
                strokeDashoffset={1 - Math.max(0, Math.min(1, (hud.scene1OrbitsProgress - 0.2) * 1.5))}
              />
              {hud.scene1OrbitsProgress > 0.45 && (
                <>
                  <circle cx="405" cy="422" r="3" fill="#D8382A" />
                  <text x="415" y="438" fill="#D8382A" fontSize="11" opacity="0.85">
                    LLO
                  </text>
                </>
              )}

              {/* Arc 3 (diagonal upper-left to lower-right) */}
              <path
                d="M 315 110 C 170 70, 185 170, 480 355 C 760 530, 1140 695, 1215 625 C 1255 588, 1200 500, 1125 460"
                fill="none"
                stroke="#D8382A"
                strokeWidth="1.1"
                pathLength={1}
                strokeDasharray="1"
                strokeDashoffset={1 - Math.max(0, Math.min(1, (hud.scene1OrbitsProgress - 0.35) * 1.6))}
              />
              {hud.scene1OrbitsProgress > 0.65 && (
                <>
                  <circle cx="535" cy="378" r="3" fill="#D8382A" />
                  <text x="546" y="374" fill="#D8382A" fontSize="11" opacity="0.85">
                    NRHO
                  </text>
                  <circle cx="980" cy="295" r="3" fill="#D8382A" />
                  <text x="988" y="280" fill="#D8382A" fontSize="11" opacity="0.85">
                    DRO
                  </text>
                </>
              )}
              </g>
            </svg>

            {/* Bottom-left plot caption right above divider */}
            <div className="absolute bottom-[1.4%] left-[0.8%] flex items-center gap-6 text-[clamp(11px,0.78vw,12px)] text-[#ADADAD]">
              <span>{SCENE1_CHART.axisLabelLeft}</span>
              <span>{SCENE1_CHART.axisLabelRight}</span>
            </div>
          </div>

          {/* Bottom Chart Panel (real cumulative lunar missions 1950-2026, no projection) */}
          <div className="relative h-[19%] w-full border-t border-[#4F4F4F] bg-black/95">
            <svg
              viewBox="0 0 1460 165"
              preserveAspectRatio="none"
              className="h-full w-full"
              aria-label="Cumulative lunar surface missions 1950 to 2026"
            >
              {/* Subtle vertical grid lines aligned to x-ticks */}
              {SCENE1_CHART.xTicks.map((yr) => {
                const x = scene1Polyline.toX(yr);
                return (
                  <g key={yr}>
                    <line x1={x} y1="0" x2={x} y2="128" stroke="#1E1E1E" strokeWidth="1" />
                    <line x1={x} y1="154" x2={x} y2="165" stroke="#4F4F4F" strokeWidth="1" />
                    <text
                      x={x}
                      y="148"
                      textAnchor="middle"
                      fill="#ADADAD"
                      fontSize="12"
                      fontFamily="var(--font-mono)"
                    >
                      {yr}
                    </text>
                  </g>
                );
              })}

              {/* Y ticks: 30, 20, 10, 0 */}
              {SCENE1_CHART.yTicks.map((val, idx) => {
                const y = 26 + idx * 34;
                return (
                  <text
                    key={val}
                    x="14"
                    y={y}
                    fill="#ADADAD"
                    fontSize="12"
                    fontFamily="var(--font-mono)"
                  >
                    {val}
                  </text>
                );
              })}

              {/* Dotted baseline 1950..1959 */}
              <line
                x1={scene1Polyline.leftX}
                y1={scene1Polyline.botY}
                x2={scene1Polyline.baselineEndX}
                y2={scene1Polyline.botY}
                stroke="#656565"
                strokeWidth="1.2"
                strokeDasharray="3 4"
              />

              {/* Real cumulative lunar surface mission curve (1959..2026, stops at today) */}
              <polyline
                points={scene1Polyline.points}
                fill="none"
                stroke="#D8D8D8"
                strokeWidth="1.35"
              />
            </svg>
          </div>
        </div>
      )}

      {/* === SCENE 2: TASK LOG (4.8 - 10.5s) === */}
      {hud.scene2Visible && (
        <div className="pointer-events-none absolute top-[8.8%] right-[2.5%] bottom-[1.6%] left-[2.5%] z-20 flex flex-col border border-[#4F4F4F] bg-black">
          {Array.from({ length: 30 }, (_, i) => {
            const rowNum = i + 1;
            const def = TASK_LOG_ROWS.find((r) => r.index === rowNum);
            const elapsed = hud.scene2Elapsed;

            let typedLabel = "";
            let pct = 0;
            let statusText = "";
            let isDone = false;
            let isBrightRed = false;

            if (def && elapsed >= def.startOffset) {
              const local = elapsed - def.startOffset;
              const typeFrac = Math.min(1, local / 0.45);
              typedLabel = def.label.slice(0, Math.round(def.label.length * typeFrac));

              const fillFrac = Math.min(1, local / def.fillDuration);
              pct = Math.round(fillFrac * 100);
              isDone = fillFrac >= 1;

              if (!isDone) {
                const pendingStr = "PENDING";
                statusText = pendingStr.slice(0, Math.max(1, Math.round(pendingStr.length * Math.min(1, local / 0.35))));
              } else {
                if (def.index === 29 && telemetry.backendStatus) {
                  statusText = telemetry.backendStatus;
                } else {
                  statusText = "ACTIVE";
                }
                const sinceDone = local - def.fillDuration;
                // Flash bright red on completion, then settle to bright or dim matching reference
                if (sinceDone < 0.75) {
                  isBrightRed = true;
                } else {
                  isBrightRed = def.finalBright;
                }
              }
            }

            return (
              <div
                key={rowNum}
                className="flex flex-1 items-center justify-between border-b border-[#1A1A1A] px-3 text-[clamp(11px,0.78vw,12px)] leading-none last:border-b-0"
              >
                <div className="flex min-w-0 items-center gap-6">
                  <span className="w-5 text-left tabular-nums text-[#8A8A8A]">{rowNum}</span>
                  <span className="truncate text-[#C9C9C9]">
                    {typedLabel}
                    {def && typedLabel.length > 0 && typedLabel.length < def.label.length && (
                      <span aria-hidden="true" className="ml-0.5 inline-block h-[13px] w-[7px] align-[-2px] bg-[#C9C9C9]" />
                    )}
                  </span>
                </div>

                {def && elapsed >= def.startOffset && (
                  <div className="flex shrink-0 items-center gap-8 tabular-nums">
                    <span className="w-10 text-right text-[#C9C9C9]">{pct}%</span>
                    <span className="flex w-20 items-center justify-end gap-1.5">
                      <span
                        className={
                          isDone
                            ? isBrightRed
                              ? "text-[#D8382A]"
                              : "text-[#4D2220]"
                            : "text-[#8A8A8A]"
                        }
                      >
                        {statusText}
                      </span>
                      {isDone && (
                        <span
                          aria-hidden="true"
                          className={`inline-block h-2.5 w-1.5 ${
                            isBrightRed ? "bg-[#D8382A]" : "bg-[#4D2220]"
                          }`}
                        />
                      )}
                    </span>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* === SCENE 3: TAGLINE (10.6 - 14.35s) === */}
      {hud.taglineChars > 0 && (
        <div className="pointer-events-none absolute inset-0 z-20 flex items-center justify-center px-6">
          <p className="text-center text-[clamp(14px,1.45vw,21px)] tracking-[0.08em] text-[#D8D8D8]">
            {INTRO_TAGLINE.slice(0, hud.taglineChars)}
            {hud.taglineChars < INTRO_TAGLINE.length && (
              <span aria-hidden="true" className="ml-0.5 inline-block h-[13px] w-[7px] align-[-1px] bg-[#D8D8D8]" />
            )}
          </p>
        </div>
      )}

      {/* === SCENE 4: SUBTLE NEUTRAL-WHITE DIAGONAL LIGHT SWEEP (no blue) === */}
      {hud.sweepOpacity > 0.005 && (
        <div
          aria-hidden="true"
          style={{
            opacity: hud.sweepOpacity,
            background:
              "radial-gradient(ellipse 32% 28% at 3% 12%, rgba(255,255,255,0.38) 0%, rgba(235,235,235,0.12) 38%, rgba(0,0,0,0) 75%)",
          }}
          className="pointer-events-none absolute inset-0 z-10"
        />
      )}

      {/* === SCENES 6 & 7: HUD OVERLAY (18.0s+) === */}
      {hud.hudLeftOpacity > 0.005 && (
        <>
          {/* Top-Left Block: KEY LUNAR EVENTS */}
          <aside
            style={{ opacity: hud.hudLeftOpacity }}
            className="pointer-events-none absolute top-[9.4%] left-[2.5%] z-20 w-[min(34vw,470px)] max-sm:w-[90vw]"
          >
            <div className="h-px w-full bg-[#4F4F4F]" />
            <div
              style={{ textShadow: "0 0 10px rgba(255,255,255,0.22)" }}
              className="mt-4 text-[clamp(11px,0.85vw,13px)] text-[#D8D8D8]"
            >
              {HUD_LABELS.eventsHeading.slice(0, hud.hudLeftHeadingChars)}
              {hud.hudLeftHeadingChars > 0 && hud.hudLeftHeadingChars < HUD_LABELS.eventsHeading.length && (
                <span aria-hidden="true" className="ml-0.5 inline-block h-[13px] w-[7px] align-[-2px] bg-[#D8D8D8]" />
              )}
            </div>

            {hud.eventTextProgress > 0.01 && (
              <div className="mt-1.5">
                <div className="min-h-[1.2em] text-[clamp(11px,0.8vw,12px)] text-[#8A8A8A]">
                  {monthText}
                  {monthText.length > 0 && monthText.length < activeEvent.monthYear.length && (
                    <span aria-hidden="true" className="ml-0.5 inline-block h-[13px] w-[7px] align-[-2px] bg-[#8A8A8A]" />
                  )}
                </div>

                {/* Vertical stem line with dot + downward arrow */}
                <div className="my-3 ml-1.5 flex flex-col items-center" style={{ width: "8px" }}>
                  <div
                    className="h-1 w-1 rounded-full bg-[#8A8A8A]"
                    style={{ opacity: hud.eventStemProgress > 0.05 ? 1 : 0 }}
                  />
                  <div
                    className="w-px bg-[#8A8A8A]"
                    style={{
                      height: `${Math.round(hud.eventStemProgress * 92)}px`,
                    }}
                  />
                  {hud.eventStemProgress > 0.85 && (
                    <span className="mt-[-3px] text-[8px] leading-none text-[#8A8A8A]">▼</span>
                  )}
                </div>

                {/* Event Title + Description */}
                <div className="mt-2 min-h-[1.3em] text-[clamp(11px,0.85vw,13px)] text-[#E2E2E2]">
                  {titleText}
                  {titleText.length > 0 && titleText.length < activeEvent.title.length && (
                    <span aria-hidden="true" className="ml-0.5 inline-block h-[13px] w-[7px] align-[-2px] bg-[#E2E2E2]" />
                  )}
                </div>
                <p className="mt-2 max-w-[28ch] text-[clamp(11px,0.8vw,12px)] leading-[1.45] text-[#B8B8B8]">
                  {bodyText}
                  {bodyText.length > 0 && bodyText.length < activeEvent.body.length && (
                    <span aria-hidden="true" className="ml-0.5 inline-block h-[13px] w-[7px] align-[-2px] bg-[#B8B8B8]" />
                  )}
                </p>
              </div>
            )}
          </aside>

          {/* Top-Right Block: HAZARD CLASSES (hidden under 640px phone width) */}
          {hud.hudRightOpacity > 0.005 && (
            <aside
              style={{ opacity: hud.hudRightOpacity }}
              className="pointer-events-none absolute top-[9.4%] right-[2.5%] z-20 hidden w-[min(38vw,580px)] sm:block"
            >
              <div className="h-px w-full bg-[#4F4F4F]" />
              <div
                style={{ textShadow: "0 0 10px rgba(255,255,255,0.22)" }}
                className="mt-4 text-[clamp(11px,0.85vw,13px)] text-[#D8D8D8]"
              >
                {HUD_LABELS.hazardHeading}
              </div>

              <div className="mt-2.5 grid grid-cols-2 gap-x-8 gap-y-2 text-[clamp(11px,0.8vw,12px)]">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[#8A8A8A]">LOW:</span>
                  <span className="tabular-nums text-[#D8D8D8]">
                    {formatHazardPct(telemetry.hazardPct.low)}
                  </span>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[#8A8A8A]">CAUTION:</span>
                  <span className="tabular-nums text-[#D8D8D8]">
                    {formatHazardPct(telemetry.hazardPct.caution)}
                  </span>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[#8A8A8A]">HIGH:</span>
                  <span className="tabular-nums text-[#D8D8D8]">
                    {formatHazardPct(telemetry.hazardPct.high)}
                  </span>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[#8A8A8A]">UNKNOWN:</span>
                  <span className="tabular-nums text-[#D8D8D8]">
                    {formatHazardPct(telemetry.hazardPct.unknown)}
                  </span>
                </div>
              </div>
            </aside>
          )}

          {/* Red Elliptical Orbit + Traveling Dot + 1px Red Callout Card.
              The orbiting red dot stays as it is: a rover does not orbit;
              the card shows the rover that the mission carried. */}
          {hud.eventOrbitProgress > 0.01 && (
            <div className="pointer-events-none absolute inset-0 z-20 flex items-center justify-center overflow-hidden">
              <div className="relative aspect-[1536/1096] max-h-full max-w-full w-full">
                <svg
                  viewBox="0 0 1536 1096"
                  preserveAspectRatio="xMidYMid meet"
                  className="absolute inset-0 h-full w-full"
                  aria-hidden="true"
                >
                  <defs>
                    <marker
                      id="lunaris-red-arrow"
                      viewBox="0 0 10 10"
                      refX="8"
                      refY="5"
                      markerWidth="6"
                      markerHeight="6"
                      orient="auto-start-reverse"
                    >
                      <path d="M 0 1.5 L 10 5 L 0 8.5 z" fill="#D8382A" />
                    </marker>
                  </defs>

                  {/* Illustrative elliptical orbit path passing in front of the Moon */}
                  <path
                    d={activeEvent.orbitPath}
                    fill="none"
                    stroke="#D8382A"
                    strokeWidth="1.35"
                    pathLength={1}
                    strokeDasharray="1"
                    strokeDashoffset={1 - hud.eventOrbitProgress}
                    markerEnd={hud.eventOrbitProgress > 0.92 ? "url(#lunaris-red-arrow)" : undefined}
                  />

                  {/* Orbit origin dot */}
                  <circle
                    cx={Number(activeEvent.orbitPath.match(/-?\d+(\.\d+)?/g)?.[0] ?? 1205)}
                    cy={Number(activeEvent.orbitPath.match(/-?\d+(\.\d+)?/g)?.[1] ?? 385)}
                    r="3.2"
                    fill="#D8382A"
                  />

                  {hud.eventCardOpacity > 0.01 && (
                    <circle
                      cx={dotPos.x}
                      cy={dotPos.y}
                      r="4.5"
                      fill="#D8382A"
                      opacity={hud.eventCardOpacity}
                    />
                  )}
                </svg>

                {/* Native HTML callout card (WebGL canvas outside SVG foreignObject so Chromium composites it cleanly) */}
                {hud.eventCardOpacity > 0.01 && (
                  <div
                    style={{
                      opacity: hud.eventCardOpacity,
                      left: `${((dotPos.x + 6) / 1536) * 100}%`,
                      top: `${((dotPos.y + 18) / 1096) * 100}%`,
                      width: `${(202 / 1536) * 100}%`,
                      height: `${(148 / 1096) * 100}%`,
                    }}
                    className="absolute flex flex-col justify-between border border-[#D8382A] bg-black p-[3px]"
                  >
                    <div className="relative min-h-0 flex-1 overflow-hidden bg-black">
                      <RoverCardCanvas timeSec={hud.t} edgeFade={hud.eventCardOpacity} />
                    </div>
                    <div className="px-1.5 pt-0.5 pb-0.5 text-[clamp(11px,0.78vw,12px)] leading-none tracking-[0.06em] text-[#D8382A]">
                      {cardLabelText}
                      {cardLabelText.length > 0 && cardLabelText.length < activeEvent.objectLabel.length && (
                        <span aria-hidden="true" className="ml-0.5 inline-block h-[13px] w-[7px] align-[-2px] bg-[#D8382A]" />
                      )}
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Bottom Strip: MAPPED BOULDERS + TIME REFERENCE + Sparkline */}
          {hud.hudBottomOpacity > 0.005 && (
            <footer
              style={{ opacity: hud.hudBottomOpacity }}
              className="pointer-events-none absolute right-[2.5%] bottom-[2.2%] left-[2.5%] z-20 flex items-end justify-between gap-6"
            >
              {/* Left: MAPPED BOULDERS counter (~2.5x body size) */}
              <div className="shrink-0">
                <div className="text-[clamp(11px,0.75vw,12px)] text-[#8A8A8A]">
                  {HUD_LABELS.bouldersHeading}
                </div>
                <div className="mt-1 text-[clamp(18px,2.1vw,32px)] leading-none font-normal tabular-nums tracking-[0.04em] text-[#E6E6E6]">
                  {boulderDisplay}
                </div>
              </div>

              {/* Middle: TIME REFERENCE year */}
              <div className="shrink-0">
                <div className="text-[clamp(11px,0.75vw,12px)] text-[#8A8A8A]">
                  {HUD_LABELS.timeHeading}
                </div>
                <div className="mt-1 text-[clamp(18px,2.1vw,32px)] leading-none font-normal tabular-nums tracking-[0.04em] text-[#E6E6E6]">
                  {activeEvent.year}
                </div>
              </div>

              {/* Right: Framed Sparkline (cumulative lunar missions 1950..2026) */}
              <div className="hidden h-[56px] min-w-[220px] flex-1 border border-[#323232] bg-black/80 md:block">
                <svg
                  viewBox={`0 0 ${sparkline.W} ${sparkline.H}`}
                  preserveAspectRatio="none"
                  className="h-full w-full"
                  aria-label="Lunar missions timeline sparkline"
                >
                  {/* Vertical grid lines */}
                  {Array.from({ length: 34 }, (_, idx) => {
                    const x = (idx / 34) * sparkline.W;
                    return (
                      <line
                        key={idx}
                        x1={x}
                        y1="0"
                        x2={x}
                        y2={sparkline.H}
                        stroke="#1E1E1E"
                        strokeWidth="1"
                      />
                    );
                  })}
                  {/* Horizontal mid grid line */}
                  <line
                    x1="0"
                    y1={sparkline.H / 2}
                    x2={sparkline.W}
                    y2={sparkline.H / 2}
                    stroke="#1E1E1E"
                    strokeWidth="1"
                  />
                  {/* Real cumulative lunar missions curve */}
                  <polyline
                    points={sparkline.pts}
                    fill="none"
                    stroke="#B8B8B8"
                    strokeWidth="1.2"
                  />
                  {/* Red cursor dot at active event year */}
                  <circle
                    cx={sparkline.toX(activeEvent.year)}
                    cy={sparkline.toY(currentMissionVal)}
                    r="3.2"
                    fill="#D8382A"
                  />
                </svg>
              </div>
            </footer>
          )}
        </>
      )}

      <style jsx>{`
        @keyframes lunaris-enter-pulse {
          0% {
            opacity: 1;
          }
          50% {
            opacity: 0.5;
          }
          100% {
            opacity: 1;
          }
        }
      `}</style>
    </div>
  );
}
