"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { lunarisApi } from "@/lib/api/client";
import { pixelToProjectedCorner, projectedEquirectangularToLonLat } from "@/lib/lunar/coordinates";
import type { PolygonDraftState, SelectedCellTarget } from "@/stores/workspaceStore";
import type {
  LandingOptimizationResult,
  RoverRouteResult,
  SpatialBoulderFeature,
  TouchdownSimulationResult,
  VisualizationLayerDescriptor,
} from "@/types/lunaris";

export interface Regional2DCanvasProps {
  analysisId: string | null;
  layers: VisualizationLayerDescriptor[];
  enabledLayers: Record<string, boolean>;
  layerOpacities: Record<string, number>;
  boulders: SpatialBoulderFeature[];
  selectedBoulderId: string | null;
  hoveredBoulderId: string | null;
  highlightedBoulderIds?: Set<string> | null;
  showPolygons: boolean;
  showCentroids: boolean;
  activeInspectLayerId: string;
  cameraCommand: { kind: string; seq: number } | null;
  polygonDraft?: PolygonDraftState;
  landingResult?: LandingOptimizationResult | null;
  selectedCandidateId?: string | null;
  focusCandidateCommand?: { centerPx: [number, number]; seq: number } | null;
  activeBaselineOverlay?: "lunaris_exact_footprint" | "fixed_threshold" | "centre_point";
  roverResult?: RoverRouteResult | null;
  roverStartPx?: [number, number] | null;
  roverDestPx?: [number, number] | null;
  roverPickTarget?: "start" | "destination" | null;
  roverCurrentPx?: [number, number] | null;
  roverHeadingRad?: number | null;
  roverVisitedWaypointCount?: number;
  roverProgressTrailPx?: Array<[number, number]>;
  simulationResult?: TouchdownSimulationResult | null;
  selectedSimCandidateId?: string | null;
  selectedSampleIndex?: number | null;
  onSelectSampleIndex?: (idx: number | null) => void;
  onPickRoverPointPx?: (px: [number, number]) => void;
  onSelectLandingCandidate?: (candidateId: string) => void;
  onSetPolygonPoints?: (points: Array<[number, number]>, recordHistory?: boolean) => void;
  onSelectVertex?: (idx: number | null) => void;
  onSelectBoulder: (boulderId: string | null) => void;
  onSelectCell: (cell: SelectedCellTarget) => void;
  onCursorReadout?: (info: { pxX: number; pxY: number; lonDeg: number | null; latDeg: number | null }) => void;
}

const ORDERED_RASTER_LAYERS = [
  "orthomosaic",
  "dem_elevation",
  "terrain_slope",
  "observation_coverage",
  "boulder_density",
  "rock_abundance",
  "physical_diameter",
  "obstacle_occupancy",
  "obstacle_clearance",
  "visibility_proxy",
  "detectability_status",
  "mission_compatibility",
  "unknown_reason_mask",
  "hazard_classification",
];

function pointInPolygon(px: number, py: number, ring: Array<[number, number]>): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const xi = ring[i][0];
    const yi = ring[i][1];
    const xj = ring[j][0];
    const yj = ring[j][1];
    const intersect = yi > py !== yj > py && px < ((xj - xi) * (py - yi)) / (yj - yi + 1e-12) + xi;
    if (intersect) inside = !inside;
  }
  return inside;
}

export function resolveFeaturePixelGeometry(
  feat: SpatialBoulderFeature,
  boundsLonLat: [number, number, number, number] | null | undefined,
  widthPx: number,
  heightPx: number
): { polyPx: Array<[number, number]> | null; centroidPx: [number, number] | null } {
  let polyPx: Array<[number, number]> | null =
    feat.properties.polygon_px && feat.properties.polygon_px.length >= 3
      ? feat.properties.polygon_px
      : null;

  if (!polyPx && boundsLonLat && feat.geometry?.type === "Polygon") {
    const [west, south, east, north] = boundsLonLat;
    const dLon = Math.max(1e-9, east - west);
    const dLat = Math.max(1e-9, north - south);
    const outer = (feat.geometry.coordinates as number[][][])[0];
    if (outer && outer.length >= 3) {
      polyPx = outer.map((pt) => [
        ((pt[0] - west) / dLon) * widthPx,
        ((north - pt[1]) / dLat) * heightPx,
      ]);
    }
  }

  let centroidPx: [number, number] | null = feat.properties.pixel_centroid ?? null;
  if (!centroidPx && boundsLonLat && feat.properties.lunar_lon_lat_deg) {
    const [west, south, east, north] = boundsLonLat;
    const [lon, lat] = feat.properties.lunar_lon_lat_deg;
    centroidPx = [
      ((lon - west) / Math.max(1e-9, east - west)) * widthPx,
      ((north - lat) / Math.max(1e-9, north - south)) * heightPx,
    ];
  } else if (!centroidPx && polyPx && polyPx.length > 0) {
    let sx = 0;
    let sy = 0;
    for (const pt of polyPx) {
      sx += pt[0];
      sy += pt[1];
    }
    centroidPx = [sx / polyPx.length, sy / polyPx.length];
  }

  return { polyPx, centroidPx };
}

export default function Regional2DCanvas({
  analysisId,
  layers,
  enabledLayers,
  layerOpacities,
  boulders,
  selectedBoulderId,
  hoveredBoulderId,
  highlightedBoulderIds,
  showPolygons,
  showCentroids,
  activeInspectLayerId,
  cameraCommand,
  polygonDraft,
  landingResult,
  selectedCandidateId,
  focusCandidateCommand,
  activeBaselineOverlay,
  roverResult,
  roverStartPx,
  roverDestPx,
  roverPickTarget,
  roverCurrentPx,
  roverHeadingRad,
  roverVisitedWaypointCount,
  roverProgressTrailPx,
  simulationResult,
  selectedSimCandidateId,
  selectedSampleIndex,
  onSelectSampleIndex,
  onPickRoverPointPx,
  onSelectLandingCandidate,
  onSetPolygonPoints,
  onSelectVertex,
  onSelectBoulder,
  onSelectCell,
  onCursorReadout,
}: Regional2DCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const imageCacheRef = useRef<Map<string, HTMLImageElement>>(new Map());
  const [cacheTick, setCacheTick] = useState(0);
  const [pulsePhase, setPulsePhase] = useState(0);
  const [hoveredCandidateInfo, setHoveredCandidateInfo] = useState<{
    candidate: LandingOptimizationResult["candidates"][number];
    screenX: number;
    screenY: number;
  } | null>(null);

  // Viewport transform: screenX = offsetX + worldPxX * scale
  const [view, setView] = useState<{ offsetX: number; offsetY: number; scale: number }>({
    offsetX: 40,
    offsetY: 20,
    scale: 0.65,
  });
  const dragRef = useRef<{
    active: boolean;
    vertexIdx: number | null;
    startX: number;
    startY: number;
    origX: number;
    origY: number;
    moved: boolean;
  }>({
    active: false,
    vertexIdx: null,
    startX: 0,
    startY: 0,
    origX: 0,
    origY: 0,
    moved: false,
  });

  const orthoLayer = useMemo(() => layers.find((l) => l.layer_id === "orthomosaic"), [layers]);
  const widthPx = orthoLayer?.width_px ?? 840;
  const heightPx = orthoLayer?.height_px ?? 840;
  const nativeGsdM = orthoLayer?.native_resolution_m ?? 0.6;
  const boundsProjected = orthoLayer?.bounds_projected_m ?? [-4252458, 612000, -4251954, 612504];
  const isGeoreferenced = orthoLayer?.coordinate_system_mode === "lunar_georeferenced";

  const fitToContainer = useCallback(() => {
    const el = containerRef.current;
    if (!el) return;
    const cw = el.clientWidth || 800;
    const ch = el.clientHeight || 600;
    const padding = 36;
    const fitScale = Math.min((cw - padding * 2) / widthPx, (ch - padding * 2) / heightPx);
    const safeScale = Math.max(0.15, Math.min(4.0, fitScale));
    setView({
      scale: safeScale,
      offsetX: (cw - widthPx * safeScale) * 0.5,
      offsetY: (ch - heightPx * safeScale) * 0.5,
    });
  }, [widthPx, heightPx]);

  useEffect(() => {
    fitToContainer();
  }, [fitToContainer, analysisId]);

  useEffect(() => {
    if (!focusCandidateCommand) return;
    const el = containerRef.current;
    if (!el) return;
    const cw = el.clientWidth || 800;
    const ch = el.clientHeight || 600;
    const [cx, cy] = focusCandidateCommand.centerPx;
    const targetScale = Math.max(1.8, Math.min(3.4, Math.min(cw, ch) / 220));
    const targetX = cw * 0.5 - cx * targetScale;
    const targetY = ch * 0.5 - cy * targetScale;
    const prefersReduced =
      typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced) {
      setView({ scale: targetScale, offsetX: targetX, offsetY: targetY });
      return;
    }
    let rafId = 0;
    const startT = performance.now();
    const durationMs = 420;
    let startView: { offsetX: number; offsetY: number; scale: number } | null = null;
    const step = (now: number) => {
      const t = Math.min(1, (now - startT) / durationMs);
      const ease = 1 - Math.pow(1 - t, 3);
      setView((prev) => {
        if (!startView) startView = prev;
        return {
          scale: startView.scale + (targetScale - startView.scale) * ease,
          offsetX: startView.offsetX + (targetX - startView.offsetX) * ease,
          offsetY: startView.offsetY + (targetY - startView.offsetY) * ease,
        };
      });
      if (t < 1) rafId = requestAnimationFrame(step);
    };
    rafId = requestAnimationFrame(step);
    return () => cancelAnimationFrame(rafId);
  }, [focusCandidateCommand]);

  useEffect(() => {
    const hasCands = Boolean(
      landingResult && (landingResult.candidates.length > 0 || landingResult.exploratory_candidates.length > 0)
    );
    if (!hasCands) return;
    const prefersReduced =
      typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced) return;
    let rafId = 0;
    let lastTick = 0;
    const animate = (now: number) => {
      if (now - lastTick >= 45) {
        lastTick = now;
        setPulsePhase((now / 1000) * Math.PI * 1.4);
      }
      rafId = requestAnimationFrame(animate);
    };
    rafId = requestAnimationFrame(animate);
    return () => cancelAnimationFrame(rafId);
  }, [landingResult]);

  useEffect(() => {
    if (!cameraCommand) return;
    if (cameraCommand.kind === "fit_analysis" || cameraCommand.kind === "reset" || cameraCommand.kind === "top_down" || cameraCommand.kind === "fly_apollo17") {
      fitToContainer();
    } else if (cameraCommand.kind === "zoom_in") {
      setView((v) => ({ ...v, scale: Math.min(8.0, v.scale * 1.25) }));
    } else if (cameraCommand.kind === "zoom_out") {
      setView((v) => ({ ...v, scale: Math.max(0.1, v.scale * 0.8) }));
    }
  }, [cameraCommand, fitToContainer]);

  // Preload enabled raster tiles / previews cleanly from lunaris-local-pyramid-v1
  useEffect(() => {
    if (!analysisId) return;
    const layerById = new Map(layers.map((l) => [l.layer_id, l]));
    for (const lid of ORDERED_RASTER_LAYERS) {
      if (!enabledLayers[lid]) continue;
      const desc = layerById.get(lid);
      if (!desc) continue;
      if (desc.availability_status === "MISSING_REQUIRED_DATA" || desc.availability_status === "NOT_AVAILABLE") {
        continue;
      }

      // Request native or downsampled regional pyramid tile when zoom_range allows, plus preview backdrop
      const maxZ = desc.zoom_range ? desc.zoom_range[1] : 0;
      const useTilePyramid = desc.width_px <= 1024 && desc.height_px <= 1024 && maxZ >= 0;
      if (useTilePyramid && lid === "orthomosaic" && view.scale >= 0.8) {
        const z = Math.min(maxZ, view.scale >= 1.5 ? 2 : 1);
        const factor = Math.pow(2, maxZ - z);
        const levelW = Math.ceil(desc.width_px / factor);
        const levelH = Math.ceil(desc.height_px / factor);
        const nx = Math.ceil(levelW / 256);
        const ny = Math.ceil(levelH / 256);
        for (let ty = 0; ty < ny; ty++) {
          for (let tx = 0; tx < nx; tx++) {
            const tileKey = `tile:${analysisId}:${lid}:${desc.artifact_version}:${z}:${tx}:${ty}`;
            if (!imageCacheRef.current.has(tileKey)) {
              const img = new Image();
              img.crossOrigin = "anonymous";
              img.onload = () => setCacheTick((t) => t + 1);
              img.src = lunarisApi.buildLayerTileUrl(analysisId, lid, z, tx, ty, {
                version: desc.artifact_version,
              });
              imageCacheRef.current.set(tileKey, img);
            }
          }
        }
      }

      const prevKey = `prev:${analysisId}:${lid}:${desc.artifact_version}`;
      if (!imageCacheRef.current.has(prevKey)) {
        const img = new Image();
        img.crossOrigin = "anonymous";
        img.onload = () => setCacheTick((t) => t + 1);
        img.src = lunarisApi.buildLayerPreviewUrl(analysisId, lid, {
          version: desc.artifact_version,
          opacity: 1.0,
          maxDim: 1024,
        });
        imageCacheRef.current.set(prevKey, img);
      }
    }
  }, [analysisId, layers, enabledLayers, view.scale]);

  // Render scene cleanly onto 2D canvas
  useEffect(() => {
    const canvas = canvasRef.current;
    const container = containerRef.current;
    if (!canvas || !container) return;

    const cw = container.clientWidth || 800;
    const ch = container.clientHeight || 600;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(cw * dpr);
    canvas.height = Math.round(ch * dpr);
    canvas.style.width = `${cw}px`;
    canvas.style.height = `${ch}px`;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = "#080b12";
    ctx.fillRect(0, 0, cw, ch);

    ctx.save();
    ctx.translate(view.offsetX, view.offsetY);
    ctx.scale(view.scale, view.scale);

    // Draw checkerboard NoData region frame
    ctx.strokeStyle = "#263344";
    ctx.lineWidth = 1 / view.scale;
    ctx.strokeRect(0, 0, widthPx, heightPx);

    const layerById = new Map(layers.map((l) => [l.layer_id, l]));
    for (const lid of ORDERED_RASTER_LAYERS) {
      if (!enabledLayers[lid]) continue;
      const desc = layerById.get(lid);
      if (!desc) continue;
      if (desc.availability_status === "MISSING_REQUIRED_DATA" || desc.availability_status === "NOT_AVAILABLE") {
        continue;
      }

      ctx.save();
      ctx.globalAlpha = layerOpacities[lid] ?? (lid === "orthomosaic" ? 1.0 : 0.65);
      // Do NOT blend categorical hazard colors smoothly
      ctx.imageSmoothingEnabled = desc.raster_kind !== "categorical" && desc.raster_kind !== "bitmask";

      const prevKey = `prev:${analysisId}:${lid}:${desc.artifact_version}`;
      const prevImg = imageCacheRef.current.get(prevKey);
      if (prevImg && prevImg.complete && prevImg.naturalWidth > 0) {
        ctx.drawImage(prevImg, 0, 0, widthPx, heightPx);
      }

      const maxZ = desc.zoom_range ? desc.zoom_range[1] : 0;
      if (lid === "orthomosaic" && view.scale >= 0.8 && desc.width_px <= 1024) {
        const z = Math.min(maxZ, view.scale >= 1.5 ? 2 : 1);
        const factor = Math.pow(2, maxZ - z);
        const levelW = Math.ceil(desc.width_px / factor);
        const levelH = Math.ceil(desc.height_px / factor);
        const nx = Math.ceil(levelW / 256);
        const ny = Math.ceil(levelH / 256);
        for (let ty = 0; ty < ny; ty++) {
          for (let tx = 0; tx < nx; tx++) {
            const tileKey = `tile:${analysisId}:${lid}:${desc.artifact_version}:${z}:${tx}:${ty}`;
            const tileImg = imageCacheRef.current.get(tileKey);
            if (tileImg && tileImg.complete && tileImg.naturalWidth > 0) {
              ctx.drawImage(
                tileImg,
                tx * 256 * factor,
                ty * 256 * factor,
                256 * factor,
                256 * factor
              );
            }
          }
        }
      }
      ctx.restore();
    }

    // Boulder vectors in exact image pixel space
    if (showPolygons || showCentroids) {
      const boundsLL = orthoLayer?.bounds_lonlat_deg;
      const hasHighlightFilter = Boolean(highlightedBoulderIds && highlightedBoulderIds.size > 0);
      for (const feat of boulders) {
        const bid = feat.properties.boulder_id;
        const isSel = bid === selectedBoulderId;
        const isHov = bid === hoveredBoulderId;
        const isHighlighted = hasHighlightFilter ? highlightedBoulderIds!.has(bid) : false;
        const isDimmed = hasHighlightFilter && !isHighlighted && !isSel && !isHov;
        const stroke = isSel
          ? "#42D9F5"
          : isHov
            ? "#FFFFFF"
            : isHighlighted
              ? "#34D399"
              : isDimmed
                ? "rgba(242, 210, 127, 0.25)"
                : "#F2D27F";
        const { polyPx, centroidPx } = resolveFeaturePixelGeometry(feat, boundsLL, widthPx, heightPx);

        if (showPolygons && polyPx && polyPx.length >= 3) {
          ctx.beginPath();
          ctx.moveTo(polyPx[0][0], polyPx[0][1]);
          for (let i = 1; i < polyPx.length; i++) {
            ctx.lineTo(polyPx[i][0], polyPx[i][1]);
          }
          ctx.closePath();
          ctx.fillStyle = isSel
            ? "rgba(66, 217, 245, 0.28)"
            : isHighlighted
              ? "rgba(52, 211, 153, 0.28)"
              : isDimmed
                ? "rgba(146, 117, 255, 0.04)"
                : "rgba(146, 117, 255, 0.14)";
          ctx.fill();
          ctx.strokeStyle = stroke;
          ctx.lineWidth = (isSel ? 2.8 : isHighlighted ? 2.0 : 1.1) / view.scale;
          ctx.stroke();

          if (isSel && centroidPx) {
            ctx.beginPath();
            ctx.arc(centroidPx[0], centroidPx[1], 14 / view.scale, 0, Math.PI * 2);
            ctx.strokeStyle = "rgba(66, 217, 245, 0.7)";
            ctx.lineWidth = 1.6 / view.scale;
            ctx.stroke();
          }
        }

        if (showCentroids && centroidPx) {
          const [cx, cy] = centroidPx;
          ctx.beginPath();
          ctx.arc(cx, cy, (isSel ? 4.5 : isHighlighted ? 3.5 : 2.5) / view.scale, 0, Math.PI * 2);
          ctx.fillStyle = stroke;
          ctx.fill();
        }
      }
    }

    // Interactive Polygon Draft overlay for human verification
    if (polygonDraft && polygonDraft.mode !== "idle" && polygonDraft.pointsPx.length > 0) {
      const pts = polygonDraft.pointsPx;
      ctx.beginPath();
      ctx.moveTo(pts[0][0], pts[0][1]);
      for (let i = 1; i < pts.length; i++) {
        ctx.lineTo(pts[i][0], pts[i][1]);
      }
      if (pts.length >= 3) ctx.closePath();
      ctx.fillStyle = "rgba(66, 217, 245, 0.22)";
      if (pts.length >= 3) ctx.fill();
      ctx.strokeStyle = "#42D9F5";
      ctx.lineWidth = 2.0 / view.scale;
      ctx.stroke();

      for (let i = 0; i < pts.length; i++) {
        const isSelV = polygonDraft.selectedVertexIndex === i;
        ctx.beginPath();
        ctx.arc(pts[i][0], pts[i][1], (isSelV ? 5.5 : 3.8) / view.scale, 0, Math.PI * 2);
        ctx.fillStyle = isSelV ? "#FFFFFF" : "#9275FF";
        ctx.fill();
        ctx.strokeStyle = "#42D9F5";
        ctx.lineWidth = 1.2 / view.scale;
        ctx.stroke();
      }
    }

    // Stage 06 Landing Footprints, Animated Outlines & Numbered Markers
    if (landingResult) {
      const cands =
        landingResult.candidates.length > 0 ? landingResult.candidates : landingResult.exploratory_candidates;
      const pulse = 0.5 + 0.5 * Math.sin(pulsePhase);
      for (const cand of cands) {
        const isSelC = cand.candidate_id === selectedCandidateId || (!selectedCandidateId && cand.rank === 1);
        const isHovC = hoveredCandidateInfo?.candidate.candidate_id === cand.candidate_id;
        const isExpl = cand.screening_classification === "LIMITED_MAPPED_OBSTACLE_SCREENING_ONLY";

        if (cand.buffered_polygon_px && cand.buffered_polygon_px.length >= 3) {
          ctx.save();
          ctx.beginPath();
          ctx.moveTo(cand.buffered_polygon_px[0][0], cand.buffered_polygon_px[0][1]);
          for (let i = 1; i < cand.buffered_polygon_px.length; i++) {
            ctx.lineTo(cand.buffered_polygon_px[i][0], cand.buffered_polygon_px[i][1]);
          }
          ctx.closePath();
          ctx.setLineDash([5 / view.scale, 4 / view.scale]);
          ctx.lineDashOffset = isSelC || isHovC ? -(pulsePhase * 4) / view.scale : 0;
          ctx.strokeStyle = isSelC
            ? `rgba(66, 217, 245, ${0.65 + 0.35 * pulse})`
            : isExpl
            ? "rgba(233, 196, 106, 0.78)"
            : "rgba(90, 212, 196, 0.78)";
          ctx.lineWidth = (isSelC ? 2.0 + 0.6 * pulse : 1.1) / view.scale;
          ctx.stroke();
          ctx.restore();
        }

        if (cand.body_polygon_px && cand.body_polygon_px.length >= 3) {
          ctx.beginPath();
          ctx.moveTo(cand.body_polygon_px[0][0], cand.body_polygon_px[0][1]);
          for (let i = 1; i < cand.body_polygon_px.length; i++) {
            ctx.lineTo(cand.body_polygon_px[i][0], cand.body_polygon_px[i][1]);
          }
          ctx.closePath();
          ctx.fillStyle = isSelC
            ? `rgba(66, 217, 245, ${0.22 + 0.12 * pulse})`
            : isHovC
            ? "rgba(66, 217, 245, 0.22)"
            : isExpl
            ? "rgba(233, 196, 106, 0.16)"
            : "rgba(42, 157, 143, 0.22)";
          ctx.fill();
          ctx.strokeStyle = isSelC || isHovC ? "#42D9F5" : isExpl ? "#E9C46A" : "#2A9D8F";
          ctx.lineWidth = (isSelC ? 2.6 + 0.8 * pulse : isHovC ? 2.2 : 1.5) / view.scale;
          ctx.stroke();
        }

        for (const fRing of cand.foot_polygons_px) {
          if (fRing.length < 3) continue;
          ctx.beginPath();
          ctx.moveTo(fRing[0][0], fRing[0][1]);
          for (let i = 1; i < fRing.length; i++) ctx.lineTo(fRing[i][0], fRing[i][1]);
          ctx.closePath();
          ctx.fillStyle = "#9275FF";
          ctx.fill();
          ctx.strokeStyle = "#EDF2F7";
          ctx.lineWidth = 0.8 / view.scale;
          ctx.stroke();
        }

        if (cand.center_px && cand.center_px.length >= 2) {
          const [cx, cy] = cand.center_px;
          const badgeR = (isSelC || isHovC ? 13 : 11) / view.scale;
          if (isSelC) {
            ctx.save();
            ctx.beginPath();
            ctx.arc(cx, cy, badgeR * (1.35 + 0.25 * pulse), 0, Math.PI * 2);
            ctx.strokeStyle = `rgba(66, 217, 245, ${0.55 * (1 - pulse * 0.5)})`;
            ctx.lineWidth = 2.0 / view.scale;
            ctx.stroke();
            ctx.restore();
          }
          ctx.save();
          ctx.beginPath();
          ctx.arc(cx, cy, badgeR, 0, Math.PI * 2);
          ctx.fillStyle = isSelC ? "#22D3EE" : isExpl ? "#F59E0B" : "#10B981";
          ctx.fill();
          ctx.strokeStyle = "#080B12";
          ctx.lineWidth = 2.0 / view.scale;
          ctx.stroke();
          ctx.fillStyle = "#080B12";
          ctx.font = `700 ${Math.max(9, 11 / view.scale)}px Inter, system-ui, sans-serif`;
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          ctx.fillText(String(cand.rank), cx, cy + 0.5 / view.scale);
          ctx.restore();
        }
      }

      if (activeBaselineOverlay && activeBaselineOverlay !== "lunaris_exact_footprint") {
        const b = landingResult.baselines.find((x) => x.method_id === activeBaselineOverlay);
        if (b?.representative_pose_px) {
          const [bx, by] = b.representative_pose_px;
          ctx.beginPath();
          ctx.arc(bx, by, 7 / view.scale, 0, Math.PI * 2);
          ctx.strokeStyle = "#FF8A8A";
          ctx.lineWidth = 2.2 / view.scale;
          ctx.stroke();
        }
      }
    }

    // Stage 06D Gaussian Dispersion Ellipses & Touchdown Samples
    if (simulationResult) {
      const simCands =
        simulationResult.candidates.length > 0
          ? simulationResult.candidates
          : simulationResult.exploratory_candidates;
      const activeSim =
        simCands.find((c) => c.candidate_id === selectedSimCandidateId) ?? simCands[0] ?? null;
      if (activeSim) {
        // Draw Gaussian 1-sigma, 95%, and 3-sigma covariance contours
        for (const cont of activeSim.dispersion_contours) {
          if (!cont.ring_px || cont.ring_px.length < 3) continue;
          ctx.save();
          ctx.beginPath();
          ctx.moveTo(cont.ring_px[0][0], cont.ring_px[0][1]);
          for (let i = 1; i < cont.ring_px.length; i++) {
            ctx.lineTo(cont.ring_px[i][0], cont.ring_px[i][1]);
          }
          ctx.closePath();
          const is95 = cont.contour_id === "95_percent";
          if (!is95) ctx.setLineDash([4 / view.scale, 3 / view.scale]);
          ctx.strokeStyle = is95 ? "#42D9F5" : "rgba(146, 117, 255, 0.75)";
          ctx.lineWidth = (is95 ? 2.0 : 1.1) / view.scale;
          ctx.stroke();
          ctx.restore();
        }

        // Draw representative subset of actual simulated touchdown realizations
        for (const pt of activeSim.rendered_samples) {
          if (!pt.px) continue;
          const [sx, sy] = pt.px;
          const isSelPt = selectedSampleIndex === pt.sample_index;
          const rPt = (isSelPt ? 5.5 : 3.0) / view.scale;
          ctx.save();
          ctx.beginPath();
          if (pt.event_category === "H_ONLY") {
            ctx.moveTo(sx, sy - rPt);
            ctx.lineTo(sx + rPt, sy + rPt);
            ctx.lineTo(sx - rPt, sy + rPt);
            ctx.closePath();
            ctx.fillStyle = "#E76F51";
            ctx.fill();
          } else if (pt.event_category === "U_ONLY") {
            ctx.moveTo(sx, sy - rPt);
            ctx.lineTo(sx + rPt, sy);
            ctx.lineTo(sx, sy + rPt);
            ctx.lineTo(sx - rPt, sy);
            ctx.closePath();
            ctx.fillStyle = "#E9C46A";
            ctx.fill();
          } else if (pt.event_category === "BOTH") {
            ctx.rect(sx - rPt, sy - rPt, rPt * 2, rPt * 2);
            ctx.fillStyle = "#FF6B6B";
            ctx.fill();
          } else {
            ctx.arc(sx, sy, rPt * 0.8, 0, Math.PI * 2);
            ctx.fillStyle = "rgba(90, 212, 196, 0.85)";
            ctx.fill();
          }
          if (isSelPt) {
            ctx.strokeStyle = "#FFFFFF";
            ctx.lineWidth = 1.8 / view.scale;
            ctx.stroke();
            if (activeSim.body_polygon_px && activeSim.body_polygon_px.length >= 3) {
              const [cx0, cy0] = activeSim.center_px;
              const rad = (-pt.dtheta_deg * Math.PI) / 180;
              const cr = Math.cos(rad);
              const sr = Math.sin(rad);
              ctx.beginPath();
              activeSim.body_polygon_px.forEach(([bx, by], idxB) => {
                const dx0 = bx - cx0;
                const dy0 = by - cy0;
                const rx = sx + (cr * dx0 - sr * dy0);
                const ry = sy + (sr * dx0 + cr * dy0);
                if (idxB === 0) ctx.moveTo(rx, ry);
                else ctx.lineTo(rx, ry);
              });
              ctx.closePath();
              ctx.setLineDash([3 / view.scale, 2 / view.scale]);
              ctx.strokeStyle = pt.event_h ? "#FF6B6B" : pt.event_u ? "#E9C46A" : "#FFFFFF";
              ctx.lineWidth = 1.6 / view.scale;
              ctx.stroke();
            }
          }
          ctx.restore();
        }
      }
    }

    // Stage 06C Rover Pathfinder Route, Waypoints, Animated Rover & Endpoints
    const isValidDrawableRoute =
      Boolean(roverResult?.feasible) &&
      !roverResult?.stale &&
      (roverResult?.waypoints_px?.length ?? 0) >= 2 &&
      (roverResult?.segment_checks ?? []).every((sc) => sc.valid);

    if (isValidDrawableRoute && roverResult) {
      const wps = roverResult.waypoints_px;
      ctx.save();
      ctx.beginPath();
      ctx.moveTo(wps[0][0], wps[0][1]);
      for (let i = 1; i < wps.length; i++) {
        ctx.lineTo(wps[i][0], wps[i][1]);
      }
      const grad = ctx.createLinearGradient(
        wps[0][0],
        wps[0][1],
        wps[wps.length - 1][0],
        wps[wps.length - 1][1]
      );
      grad.addColorStop(0, "#38BDF8");
      grad.addColorStop(1, "#A78BFA");
      ctx.strokeStyle = grad;
      ctx.lineWidth = 1.8 / view.scale;
      ctx.stroke();

      if (roverProgressTrailPx && roverProgressTrailPx.length >= 2) {
        ctx.beginPath();
        ctx.moveTo(roverProgressTrailPx[0][0], roverProgressTrailPx[0][1]);
        for (let i = 1; i < roverProgressTrailPx.length; i++) {
          ctx.lineTo(roverProgressTrailPx[i][0], roverProgressTrailPx[i][1]);
        }
        ctx.strokeStyle = "#34D399";
        ctx.lineWidth = 1.8 / view.scale;
        ctx.stroke();
      }

      // Small cyan diamond checkpoints with minimal numbered labels
      for (let i = 1; i < wps.length - 1; i++) {
        const [wx, wy] = wps[i];
        const r = 3.2 / view.scale;
        ctx.beginPath();
        ctx.moveTo(wx, wy - r);
        ctx.lineTo(wx + r, wy);
        ctx.lineTo(wx, wy + r);
        ctx.lineTo(wx - r, wy);
        ctx.closePath();
        ctx.fillStyle = "#38BDF8";
        ctx.fill();
        ctx.fillStyle = "#BAE6FD";
        ctx.font = `600 ${Math.max(7, 9 / view.scale)}px monospace`;
        ctx.textAlign = "center";
        ctx.textBaseline = "bottom";
        ctx.fillText(String(i), wx, wy - r - 2 / view.scale);
      }
      ctx.restore();
    }

    const startPt = roverStartPx ?? (isValidDrawableRoute ? roverResult?.start_px : null);
    if (startPt) {
      const [sx, sy] = startPt;
      ctx.save();
      ctx.beginPath();
      ctx.arc(sx, sy, 6.5 / view.scale, 0, Math.PI * 2);
      ctx.strokeStyle = "#38BDF8";
      ctx.lineWidth = 1.6 / view.scale;
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(sx, sy, 2.2 / view.scale, 0, Math.PI * 2);
      ctx.fillStyle = "#38BDF8";
      ctx.fill();
      ctx.fillStyle = "#E0F2FE";
      ctx.font = `700 ${Math.max(8, 9 / view.scale)}px monospace`;
      ctx.textAlign = "center";
      ctx.textBaseline = "bottom";
      ctx.fillText("START", sx, sy - 9 / view.scale);
      ctx.restore();
    }

    const destPt = roverDestPx ?? (isValidDrawableRoute ? roverResult?.end_px : null);
    if (destPt) {
      const [dx, dy] = destPt;
      ctx.save();
      ctx.beginPath();
      ctx.arc(dx, dy, 8 / view.scale, 0, Math.PI * 2);
      ctx.strokeStyle = "#A78BFA";
      ctx.lineWidth = 1.4 / view.scale;
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(dx, dy, 4.5 / view.scale, 0, Math.PI * 2);
      ctx.strokeStyle = "#C4B5FD";
      ctx.lineWidth = 1.2 / view.scale;
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(dx, dy, 1.8 / view.scale, 0, Math.PI * 2);
      ctx.fillStyle = "#A78BFA";
      ctx.fill();
      ctx.fillStyle = "#EDE9FE";
      ctx.font = `700 ${Math.max(8, 9 / view.scale)}px monospace`;
      ctx.textAlign = "center";
      ctx.textBaseline = "bottom";
      ctx.fillText("DESTINATION", dx, dy - 10 / view.scale);
      ctx.restore();
    }

    if (isValidDrawableRoute && roverCurrentPx) {
      const [rx, ry] = roverCurrentPx;
      const rSize = 8 / view.scale;
      const heading = roverHeadingRad ?? 0;
      ctx.save();
      ctx.translate(rx, ry);
      ctx.beginPath();
      ctx.arc(0, 0, rSize * 1.35, 0, Math.PI * 2);
      ctx.fillStyle = "rgba(226, 232, 240, 0.16)";
      ctx.fill();
      ctx.strokeStyle = "#CBD5E1";
      ctx.lineWidth = 1.5 / view.scale;
      ctx.stroke();

      ctx.rotate(heading);
      ctx.beginPath();
      ctx.moveTo(rSize * 1.15, 0);
      ctx.lineTo(-rSize * 0.75, -rSize * 0.65);
      ctx.lineTo(-rSize * 0.4, 0);
      ctx.lineTo(-rSize * 0.75, rSize * 0.65);
      ctx.closePath();
      ctx.fillStyle = "#F8FAFC";
      ctx.fill();
      ctx.strokeStyle = "#0F172A";
      ctx.lineWidth = 1.1 / view.scale;
      ctx.stroke();
      ctx.restore();
    }

    ctx.restore();
  }, [
    analysisId,
    layers,
    enabledLayers,
    layerOpacities,
    boulders,
    selectedBoulderId,
    hoveredBoulderId,
    highlightedBoulderIds,
    showPolygons,
    showCentroids,
    view,
    widthPx,
    heightPx,
    cacheTick,
    orthoLayer?.bounds_lonlat_deg,
    polygonDraft,
    landingResult,
    selectedCandidateId,
    hoveredCandidateInfo,
    pulsePhase,
    activeBaselineOverlay,
    roverResult,
    roverStartPx,
    roverDestPx,
    roverCurrentPx,
    roverHeadingRad,
    roverVisitedWaypointCount,
    roverProgressTrailPx,
    simulationResult,
    selectedSimCandidateId,
    selectedSampleIndex,
  ]);

  // Handle Resize cleanly
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setCacheTick((t) => t + 1));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const toImagePx = (clientX: number, clientY: number): [number, number] | null => {
    const canvas = canvasRef.current;
    if (!canvas) return null;
    const rect = canvas.getBoundingClientRect();
    const sx = clientX - rect.left;
    const sy = clientY - rect.top;
    const pxX = (sx - view.offsetX) / view.scale;
    const pxY = (sy - view.offsetY) / view.scale;
    if (pxX < 0 || pxY < 0 || pxX > widthPx || pxY > heightPx) return null;
    return [pxX, pxY];
  };

  const computeCoords = (pxX: number, pxY: number): { lonDeg: number | null; latDeg: number | null } => {
    if (!isGeoreferenced) return { lonDeg: null, latDeg: null };
    const [xm, ym] = pixelToProjectedCorner(pxX, pxY, widthPx, heightPx, boundsProjected);
    const [lonDeg, latDeg] = projectedEquirectangularToLonLat(xm, ym);
    return { lonDeg, latDeg };
  };

  // True lunar metric scale bar length (never uses Earth Mercator!)
  const pxPerMetreScreen = view.scale / nativeGsdM;
  const targetBarPx = 110;
  const approxMetres = targetBarPx / Math.max(1e-6, pxPerMetreScreen);
  const niceMetres = [1, 2, 5, 10, 20, 50, 100, 200].find((m) => m >= approxMetres) ?? 100;
  const barScreenPx = Math.round(niceMetres * pxPerMetreScreen);

  return (
    <div ref={containerRef} className="relative h-full w-full select-none overflow-hidden bg-[#080b12]">
      <canvas
        ref={canvasRef}
        data-testid="regional-2d-canvas"
        className="h-full w-full cursor-crosshair"
        onMouseDown={(e) => {
          const pt = toImagePx(e.clientX, e.clientY);
          let hitVertexIdx: number | null = null;
          if (polygonDraft && polygonDraft.mode !== "idle" && pt) {
            const hitRadiusImg = 10 / Math.max(0.2, view.scale);
            for (let i = 0; i < polygonDraft.pointsPx.length; i++) {
              const vx = polygonDraft.pointsPx[i][0];
              const vy = polygonDraft.pointsPx[i][1];
              if (Math.hypot(vx - pt[0], vy - pt[1]) <= hitRadiusImg) {
                hitVertexIdx = i;
                break;
              }
            }
          }
          if (hitVertexIdx !== null && polygonDraft) {
            onSelectVertex?.(hitVertexIdx);
            // Push pre-drag snapshot once so Ctrl+Z undoes whole drag cleanly
            onSetPolygonPoints?.([...polygonDraft.pointsPx], true);
          }
          dragRef.current = {
            active: true,
            vertexIdx: hitVertexIdx,
            startX: e.clientX,
            startY: e.clientY,
            origX: view.offsetX,
            origY: view.offsetY,
            moved: false,
          };
        }}
        onMouseMove={(e) => {
          if (dragRef.current.active) {
            const dx = e.clientX - dragRef.current.startX;
            const dy = e.clientY - dragRef.current.startY;
            if (Math.hypot(dx, dy) > 3) dragRef.current.moved = true;
            if (
              dragRef.current.vertexIdx !== null &&
              polygonDraft &&
              polygonDraft.mode !== "idle" &&
              onSetPolygonPoints
            ) {
              const pt = toImagePx(e.clientX, e.clientY);
              if (pt) {
                const updated = [...polygonDraft.pointsPx];
                updated[dragRef.current.vertexIdx] = [
                  Math.round(pt[0] * 10) / 10,
                  Math.round(pt[1] * 10) / 10,
                ];
                onSetPolygonPoints(updated, false);
              }
              return;
            }
            setView((v) => ({ ...v, offsetX: dragRef.current.origX + dx, offsetY: dragRef.current.origY + dy }));
            return;
          }
          const pt = toImagePx(e.clientX, e.clientY);
          if (pt && landingResult) {
            const cands =
              landingResult.candidates.length > 0 ? landingResult.candidates : landingResult.exploratory_candidates;
            const rect = canvasRef.current?.getBoundingClientRect();
            const sx = rect ? e.clientX - rect.left : e.clientX;
            const sy = rect ? e.clientY - rect.top : e.clientY;
            const hitMarkerR = 15 / view.scale;
            const hit = cands.find((c) => {
              const inMarker =
                c.center_px && Math.hypot(pt[0] - c.center_px[0], pt[1] - c.center_px[1]) <= hitMarkerR;
              const inPoly = c.body_polygon_px && c.body_polygon_px.length >= 3 && pointInPolygon(pt[0], pt[1], c.body_polygon_px);
              return Boolean(inMarker || inPoly);
            });
            setHoveredCandidateInfo(hit ? { candidate: hit, screenX: sx, screenY: sy } : null);
          } else if (hoveredCandidateInfo) {
            setHoveredCandidateInfo(null);
          }
          if (pt && onCursorReadout) {
            const { lonDeg, latDeg } = computeCoords(pt[0], pt[1]);
            onCursorReadout({ pxX: pt[0], pxY: pt[1], lonDeg, latDeg });
          }
        }}
        onMouseUp={(e) => {
          const wasMoved = dragRef.current.moved;
          const draggedVertex = dragRef.current.vertexIdx !== null;
          dragRef.current.active = false;
          dragRef.current.vertexIdx = null;
          if (wasMoved || draggedVertex) return;
          const pt = toImagePx(e.clientX, e.clientY);
          if (!pt) return;
          const [pxX, pxY] = pt;

          // If picking Start / Destination for Stage 06C Rover Pathfinder
          if (roverPickTarget && onPickRoverPointPx) {
            onPickRoverPointPx([Math.round(pxX), Math.round(pxY)]);
            return;
          }

          // Hit-test Stage 06D rendered touchdown points when visible
          if (simulationResult && onSelectSampleIndex) {
            const simCands =
              simulationResult.candidates.length > 0
                ? simulationResult.candidates
                : simulationResult.exploratory_candidates;
            const activeSim =
              simCands.find((c) => c.candidate_id === selectedSimCandidateId) ?? simCands[0] ?? null;
            if (activeSim) {
              const hitR = 6 / view.scale;
              let bestSample: number | null = null;
              let bestD = hitR;
              for (const s of activeSim.rendered_samples) {
                if (!s.px) continue;
                const d = Math.hypot(s.px[0] - pxX, s.px[1] - pxY);
                if (d < bestD) {
                  bestD = d;
                  bestSample = s.sample_index;
                }
              }
              if (bestSample !== null) {
                onSelectSampleIndex(bestSample);
                return;
              }
            }
          }

          // Hit-test Stage 06 Landing Candidates (marker circle or body footprint) if active
          if (landingResult && onSelectLandingCandidate) {
            const cands =
              landingResult.candidates.length > 0 ? landingResult.candidates : landingResult.exploratory_candidates;
            const hitMarkerR = 15 / view.scale;
            for (const c of cands) {
              const inMarker =
                c.center_px && Math.hypot(pxX - c.center_px[0], pxY - c.center_px[1]) <= hitMarkerR;
              const inPoly = c.body_polygon_px && c.body_polygon_px.length >= 3 && pointInPolygon(pxX, pxY, c.body_polygon_px);
              if (inMarker || inPoly) {
                onSelectLandingCandidate(c.candidate_id);
                return;
              }
            }
          }

          // If drawing a new polygon vertex draft, append vertex directly
          if (polygonDraft && polygonDraft.mode === "draw_new" && onSetPolygonPoints) {
            if (polygonDraft.pointsPx.length < 512) {
              onSetPolygonPoints(
                [...polygonDraft.pointsPx, [Math.round(pxX * 10) / 10, Math.round(pxY * 10) / 10]],
                true
              );
            }
            return;
          }

          // Hit-test boulder polygons first cleanly
          for (const feat of boulders) {
            const { polyPx } = resolveFeaturePixelGeometry(
              feat,
              orthoLayer?.bounds_lonlat_deg,
              widthPx,
              heightPx
            );
            if (polyPx && polyPx.length >= 3 && pointInPolygon(pxX, pxY, polyPx)) {
              onSelectBoulder(feat.properties.boulder_id);
              return;
            }
          }
          const { lonDeg, latDeg } = computeCoords(pxX, pxY);
          onSelectCell({
            row: Math.max(0, Math.round(pxY)),
            col: Math.max(0, Math.round(pxX)),
            lonDeg,
            latDeg,
            pxX,
            pxY,
            layerId: activeInspectLayerId,
          });
        }}
        onWheel={(e) => {
          e.preventDefault();
          const canvas = canvasRef.current;
          if (!canvas) return;
          const rect = canvas.getBoundingClientRect();
          const mx = e.clientX - rect.left;
          const my = e.clientY - rect.top;
          const factor = e.deltaY < 0 ? 1.15 : 0.87;
          setView((v) => {
            const nextScale = Math.max(0.15, Math.min(8.0, v.scale * factor));
            const ratio = nextScale / v.scale;
            return {
              scale: nextScale,
              offsetX: mx - (mx - v.offsetX) * ratio,
              offsetY: my - (my - v.offsetY) * ratio,
            };
          });
        }}
      />

      {/* Interactive Landing Candidate Tooltip */}
      {hoveredCandidateInfo && (
        <div
          className="pointer-events-none absolute z-30 w-56 rounded-lg border border-cyan-400/40 bg-[#080b12]/95 p-2.5 text-[11px] text-[#edf2f7] shadow-xl backdrop-blur-md"
          style={{
            left: Math.min((containerRef.current?.clientWidth ?? 600) - 240, Math.max(12, hoveredCandidateInfo.screenX + 14)),
            top: Math.max(12, hoveredCandidateInfo.screenY - 12),
          }}
        >
          <div className="mb-1 flex items-center justify-between">
            <span className="font-semibold text-cyan-300">
              Candidate #{hoveredCandidateInfo.candidate.rank}
            </span>
            <span className="font-mono-tech text-[10px] text-amber-300">
              θ {hoveredCandidateInfo.candidate.evaluation.theta_deg.toFixed(0)}°
            </span>
          </div>
          <div className="grid grid-cols-2 gap-x-2 gap-y-0.5 font-mono-tech text-[10px] text-[#cbd5e1]">
            <span>Clearance:</span>
            <span className="text-right text-emerald-300">
              {hoveredCandidateInfo.candidate.evaluation.nominal_clearance_m.toFixed(2)} m
            </span>
            <span>Max Slope:</span>
            <span className="text-right">
              {hoveredCandidateInfo.candidate.evaluation.terrain_stats?.slope_max_deg != null
                ? `${hoveredCandidateInfo.candidate.evaluation.terrain_stats.slope_max_deg.toFixed(1)}°`
                : "—"}
            </span>
          </div>
        </div>
      )}

      {/* Scale Bar & Native Tile Scheme Badge */}
      <div className="pointer-events-none absolute left-3 top-14 rounded border border-[var(--border-subtle)] bg-[#080b12]/88 px-2.5 py-1.5 font-mono-tech text-[10px] text-[#edf2f7]">
        2D REGIONAL INSPECTION • {orthoLayer?.tile_scheme_id ?? "lunaris-local-pyramid-v1"} •{" "}
        {widthPx}x{heightPx} px ({nativeGsdM.toFixed(2)} m/px)
      </div>

      <div className="pointer-events-none absolute bottom-3 left-3 flex flex-col gap-1 rounded border border-[var(--border-subtle)] bg-[#080b12]/88 px-2.5 py-1.5 font-mono-tech text-[10px] text-[#edf2f7]">
        <div className="flex items-center justify-between gap-2">
          <span>{niceMetres} m</span>
          <span className="text-[#93a4b8]">{isGeoreferenced ? "IAU_2015:30100" : "IMAGE-LOCAL"}</span>
        </div>
        <div
          className="h-1.5 border-x border-b border-[#42d9f5]"
          style={{ width: `${Math.max(24, Math.min(200, barScreenPx))}px` }}
        />
      </div>
    </div>
  );
}
