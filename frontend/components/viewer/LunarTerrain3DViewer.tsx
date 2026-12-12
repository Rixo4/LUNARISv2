"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, Layers, Mountain, Navigation, ShieldAlert } from "lucide-react";
import { lunarisApi } from "@/lib/api/client";
import {
  buildMarkerBeaconMesh,
  buildProceduralRoverMesh,
  clamp01,
  computeRoverCameraPose,
  intersectRayWithTerrainGrid,
  lonLatToTerrainUv,
  pixelToTerrainUv,
  sampleElevationNormalizedGrid,
  uvToWorldXZ,
  worldXZToUv,
  type RoverCameraMode,
  type RoverCameraPose,
} from "@/lib/lunar/roverCamera3d";
import type { SelectedCellTarget } from "@/stores/workspaceStore";
import type {
  LandingOptimizationResult,
  RoverRouteResult,
  SpatialBoulderFeature,
  TerrainGridResponse,
  TerrainMetadataResponse,
  TouchdownSimulationResult,
  VisualizationLayerDescriptor,
} from "@/types/lunaris";

export interface LunarTerrain3DViewerProps {
  analysisId: string | null;
  terrainMeta?: TerrainMetadataResponse;
  terrainGrid?: TerrainGridResponse;
  isLoading: boolean;
  error?: string | null;
  layers: VisualizationLayerDescriptor[];
  activeOverlayId: string;
  onChangeOverlayId: (layerId: string) => void;
  verticalExaggeration: number;
  onChangeExaggeration: (val: number) => void;
  boulders: SpatialBoulderFeature[];
  selectedBoulderId: string | null;
  hoveredBoulderId: string | null;
  showPolygons: boolean;
  cameraCommand: { kind: string; seq: number } | null;
  activeInspectLayerId: string;
  landingResult?: LandingOptimizationResult | null;
  selectedCandidateId?: string | null;
  roverResult?: RoverRouteResult | null;
  simulationResult?: TouchdownSimulationResult | null;
  selectedSimCandidateId?: string | null;
  force2DFallback?: boolean;
  onUploadDem?: (file: File) => void;
  isUploadingDem?: boolean;
  demUploadError?: string | null;
  onSelectBoulder: (boulderId: string | null) => void;
  onSelectCell: (cell: SelectedCellTarget) => void;
  cameraMode?: RoverCameraMode;
  roverStartPx?: [number, number] | null;
  roverDestPx?: [number, number] | null;
  roverCurrentPx?: [number, number] | null;
  roverHeadingRad?: number | null;
  roverVisitedWaypointCount?: number;
  roverProgressTrailPx?: Array<[number, number]>;
  roverPickTarget?: "destination" | null;
  onPickRoverPointPx?: (px: [number, number]) => void;
  isAnimatingRover?: boolean;
}

const EMPTY_BOULDER_SEGMENTS: Array<{
  boulderId: string;
  coords: Float32Array;
  center: [number, number, number];
}> = [];

const VERT_SRC = `
attribute vec3 aPos;
attribute vec3 aNorm;
attribute vec2 aUv;
uniform mat4 uMvp;
uniform float uExag;
varying vec2 vUv;
varying float vLight;
void main() {
  vec3 pos = vec3(aPos.x, aPos.y * uExag, aPos.z);
  gl_Position = uMvp * vec4(pos, 1.0);
  vUv = aUv;
  vec3 lightDir = normalize(vec3(0.55, 0.72, 0.42));
  vec3 n = normalize(vec3(aNorm.x, aNorm.y / max(0.2, uExag), aNorm.z));
  vLight = 0.58 + 0.42 * max(dot(n, lightDir), 0.0);
}
`;

const FRAG_SRC = `
precision mediump float;
uniform sampler2D uTex;
uniform float uUseTex;
uniform float uUseFlatColor;
uniform vec4 uFlatColor;
varying vec2 vUv;
varying float vLight;
void main() {
  if (uUseFlatColor > 1.5) {
    gl_FragColor = vec4(uFlatColor.rgb * vLight, uFlatColor.a);
    return;
  }
  if (uUseFlatColor > 0.5) {
    gl_FragColor = uFlatColor;
    return;
  }
  vec4 base = uUseTex > 0.5 ? texture2D(uTex, vUv) : vec4(0.42, 0.46, 0.52, 1.0);
  gl_FragColor = vec4(base.rgb * vLight, 1.0);
}
`;

function mat4Multiply(a: Float32Array, b: Float32Array): Float32Array {
  const out = new Float32Array(16);
  for (let c = 0; c < 4; c++) {
    for (let r = 0; r < 4; r++) {
      out[c * 4 + r] =
        a[0 * 4 + r] * b[c * 4 + 0] +
        a[1 * 4 + r] * b[c * 4 + 1] +
        a[2 * 4 + r] * b[c * 4 + 2] +
        a[3 * 4 + r] * b[c * 4 + 3];
    }
  }
  return out;
}

function mat4Perspective(fovRad: number, aspect: number, near: number, far: number): Float32Array {
  const f = 1.0 / Math.tan(fovRad * 0.5);
  const nf = 1 / (near - far);
  return new Float32Array([
    f / Math.max(0.1, aspect), 0, 0, 0,
    0, f, 0, 0,
    0, 0, (far + near) * nf, -1,
    0, 0, 2 * far * near * nf, 0,
  ]);
}

function mat4LookAt(eye: [number, number, number], center: [number, number, number]): Float32Array {
  const fx = center[0] - eye[0];
  const fy = center[1] - eye[1];
  const fz = center[2] - eye[2];
  const fl = Math.hypot(fx, fy, fz) || 1;
  const f = [fx / fl, fy / fl, fz / fl];
  const up = [0, 1, 0];
  // s = f x up
  const sx = f[1] * up[2] - f[2] * up[1];
  const sy = f[2] * up[0] - f[0] * up[2];
  const sz = f[0] * up[1] - f[1] * up[0];
  const sl = Math.hypot(sx, sy, sz) || 1;
  const s = [sx / sl, sy / sl, sz / sl];
  // u = s x f
  const ux = s[1] * f[2] - s[2] * f[1];
  const uy = s[2] * f[0] - s[0] * f[2];
  const uz = s[0] * f[1] - s[1] * f[0];
  return new Float32Array([
    s[0], ux, -f[0], 0,
    s[1], uy, -f[1], 0,
    s[2], uz, -f[2], 0,
    -(s[0] * eye[0] + s[1] * eye[1] + s[2] * eye[2]),
    -(ux * eye[0] + uy * eye[1] + uz * eye[2]),
    f[0] * eye[0] + f[1] * eye[1] + f[2] * eye[2],
    1,
  ]);
}

function projectPoint(mvp: Float32Array, x: number, y: number, z: number, width: number, height: number): [number, number] | null {
  const clipX = mvp[0] * x + mvp[4] * y + mvp[8] * z + mvp[12];
  const clipY = mvp[1] * x + mvp[5] * y + mvp[9] * z + mvp[13];
  const clipW = mvp[3] * x + mvp[7] * y + mvp[11] * z + mvp[15];
  if (clipW <= 0.01) return null;
  const ndcX = clipX / clipW;
  const ndcY = clipY / clipW;
  return [(ndcX * 0.5 + 0.5) * width, (0.5 - ndcY * 0.5) * height];
}

export default function LunarTerrain3DViewer({
  analysisId,
  terrainMeta,
  terrainGrid,
  isLoading,
  error,
  layers,
  activeOverlayId,
  onChangeOverlayId,
  verticalExaggeration,
  onChangeExaggeration,
  boulders,
  selectedBoulderId,
  hoveredBoulderId,
  showPolygons,
  cameraCommand,
  activeInspectLayerId,
  landingResult,
  selectedCandidateId,
  roverResult,
  simulationResult,
  selectedSimCandidateId,
  force2DFallback = false,
  onUploadDem,
  isUploadingDem = false,
  demUploadError = null,
  onSelectBoulder,
  onSelectCell,
  cameraMode = "overview",
  roverStartPx = null,
  roverDestPx = null,
  roverCurrentPx = null,
  roverHeadingRad = null,
  roverVisitedWaypointCount = 0,
  roverProgressTrailPx,
  roverPickTarget = null,
  onPickRoverPointPx,
  isAnimatingRover = false,
}: LunarTerrain3DViewerProps) {
  const glCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const fallbackCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [webglFailed, setWebglFailed] = useState(false);
  const [textureReadyTick, setTextureReadyTick] = useState(0);

  // Orbit & pan camera parameters decoupled from React renders via refs + rAF scheduling
  const camRef = useRef({ yawDeg: -38, pitchDeg: 34, dist: 2.35, panX: 0, panZ: 0 });
  const frameMsSpanRef = useRef<HTMLSpanElement | null>(null);
  const rafIdRef = useRef<number | null>(null);
  const drawSceneRef = useRef<() => void>(() => {});
  const glResourcesRef = useRef<{
    gl: WebGLRenderingContext;
    prog: WebGLProgram;
    vs: WebGLShader;
    fs: WebGLShader;
    vbo: WebGLBuffer;
    ibo: WebGLBuffer;
    lineVbo: WebGLBuffer;
    tex: WebGLTexture;
    hasTex: boolean;
    indexCount: number;
    uMvp: WebGLUniformLocation | null;
    uExag: WebGLUniformLocation | null;
    uUseTex: WebGLUniformLocation | null;
    uUseFlatColor: WebGLUniformLocation | null;
    uFlatColor: WebGLUniformLocation | null;
    aPos: number;
    aNorm: number;
    aUv: number;
  } | null>(null);

  const scheduleDraw = useCallback(() => {
    if (rafIdRef.current !== null) return;
    rafIdRef.current = window.requestAnimationFrame(() => {
      rafIdRef.current = null;
      drawSceneRef.current();
    });
  }, []);
  const dragRef = useRef<{
    active: boolean;
    panMode: boolean;
    startX: number;
    startY: number;
    yaw0: number;
    pitch0: number;
    panX0: number;
    panZ0: number;
    moved: boolean;
  }>({
    active: false,
    panMode: false,
    startX: 0,
    startY: 0,
    yaw0: -38,
    pitch0: 34,
    panX0: 0,
    panZ0: 0,
    moved: false,
  });

  const lastMvpRef = useRef<Float32Array | null>(null);
  const boulderScreenPtsRef = useRef<Array<{ boulderId: string; sx: number; sy: number }>>([]);
  const overlayImgRef = useRef<HTMLImageElement | null>(null);
  const smoothCamRef = useRef<RoverCameraPose | null>(null);
  const lastDrawTsRef = useRef<number | null>(null);

  const [approxGrid, setApproxGrid] = useState<number[][] | null>(null);
  const [approxLoading, setApproxLoading] = useState(false);
  const [approxError, setApproxError] = useState<string | null>(null);

  // Reset estimated relief cleanly whenever analysisId changes
  useEffect(() => {
    setApproxGrid(null);
    setApproxError(null);
  }, [analysisId]);

  const orthoLayer = useMemo(() => layers.find((l) => l.layer_id === "orthomosaic"), [layers]);
  const hasRealDem = Boolean(terrainMeta?.available && (terrainGrid?.elevation_grid_m ?? terrainGrid?.elevation_m));

  // Automatically generate estimated 3D terrain mesh from the current analysis's own image when DEM is unavailable
  useEffect(() => {
    if (!analysisId || isLoading || hasRealDem) return;
    let cancelled = false;
    setApproxLoading(true);
    setApproxError(null);

    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      if (cancelled) return;
      const size = 64;
      const c = document.createElement("canvas");
      c.width = size;
      c.height = size;
      const ctx = c.getContext("2d");
      if (!ctx) {
        setApproxLoading(false);
        return;
      }
      ctx.drawImage(img, 0, 0, size, size);
      const px = ctx.getImageData(0, 0, size, size).data;
      const raw: number[][] = [];
      for (let r = 0; r < size; r++) {
        const row: number[] = [];
        for (let col = 0; col < size; col++) {
          const i = (r * size + col) * 4;
          const lum = (0.299 * px[i] + 0.587 * px[i + 1] + 0.114 * px[i + 2]) / 255;
          row.push(lum * 14.0);
        }
        raw.push(row);
      }
      // Mild 3x3 spatial smoothing for continuous pseudo-relief mesh
      const smooth: number[][] = [];
      for (let r = 0; r < size; r++) {
        const sRow: number[] = [];
        for (let col = 0; col < size; col++) {
          let sum = 0;
          let cnt = 0;
          for (let dr = -1; dr <= 1; dr++) {
            for (let dc = -1; dc <= 1; dc++) {
              const rr = r + dr;
              const cc = col + dc;
              if (rr >= 0 && rr < size && cc >= 0 && cc < size) {
                sum += raw[rr][cc];
                cnt++;
              }
            }
          }
          sRow.push(Number((sum / Math.max(1, cnt)).toFixed(3)));
        }
        smooth.push(sRow);
      }
      setApproxGrid(smooth);
      setApproxLoading(false);
    };
    img.onerror = () => {
      if (!cancelled) {
        setApproxError("Unable to load current observation image for 3D terrain estimation.");
        setApproxLoading(false);
      }
    };
    img.src = lunarisApi.buildLayerPreviewUrl(analysisId, "orthomosaic", {
      version: orthoLayer?.artifact_version,
      maxDim: 512,
    });
    return () => {
      cancelled = true;
    };
  }, [analysisId, isLoading, hasRealDem, orthoLayer?.artifact_version]);

  const isApproxActive = Boolean(!hasRealDem && approxGrid);

  const elevationGrid = useMemo(
    () => (hasRealDem ? (terrainGrid?.elevation_grid_m ?? terrainGrid?.elevation_m ?? null) : approxGrid),
    [hasRealDem, terrainGrid, approxGrid]
  );

  const boundsProjected = useMemo(
    () =>
      isApproxActive
        ? [0, 0, orthoLayer?.width_px ?? 500, orthoLayer?.height_px ?? 500]
        : (terrainGrid?.bounds_projected_m ?? terrainMeta?.bounds_projected_m ?? [-4252458, 612000, -4251954, 612504]),
    [isApproxActive, orthoLayer?.width_px, orthoLayer?.height_px, terrainGrid?.bounds_projected_m, terrainMeta?.bounds_projected_m]
  );
  const boundsLonLat = useMemo(
    () =>
      isApproxActive
        ? [0, 0, 1, 1]
        : (terrainGrid?.bounds_lonlat_deg ??
          terrainMeta?.bounds_lonlat_deg ??
          [30.762821, 20.182466, 30.780508, 20.199087]),
    [isApproxActive, terrainGrid?.bounds_lonlat_deg, terrainMeta?.bounds_lonlat_deg]
  );
  const elevRange = useMemo<[number, number]>(() => {
    if (isApproxActive) return [0, 14];
    const b = terrainGrid?.elevation_bounds_m ?? terrainMeta?.elevation_bounds_m;
    if (b && b[0] !== null && b[1] !== null) return [b[0], b[1]];
    return [-2640, -2590];
  }, [isApproxActive, terrainGrid?.elevation_bounds_m, terrainMeta?.elevation_bounds_m]);

  const spanM = useMemo(
    () => Math.max(10, boundsProjected[2] - boundsProjected[0], boundsProjected[3] - boundsProjected[1]),
    [boundsProjected]
  );

  // Sync camera preset triggers
  useEffect(() => {
    if (!cameraCommand) return;
    if (cameraCommand.kind === "reset" || cameraCommand.kind === "fit_analysis" || cameraCommand.kind === "fly_apollo17") {
      camRef.current = { yawDeg: -38, pitchDeg: 34, dist: 2.35, panX: 0, panZ: 0 };
    } else if (cameraCommand.kind === "top_down") {
      camRef.current = { yawDeg: 0, pitchDeg: 84, dist: 2.0, panX: 0, panZ: 0 };
    } else if (cameraCommand.kind === "zoom_in") {
      camRef.current = { ...camRef.current, dist: Math.max(0.85, camRef.current.dist * 0.82) };
    } else if (cameraCommand.kind === "zoom_out") {
      camRef.current = { ...camRef.current, dist: Math.min(4.8, camRef.current.dist * 1.2) };
    }
    scheduleDraw();
  }, [cameraCommand, scheduleDraw]);

  const activeLayerDesc = useMemo(
    () => layers.find((l) => l.layer_id === activeOverlayId) ?? layers.find((l) => l.layer_id === "orthomosaic"),
    [layers, activeOverlayId]
  );

  // Preload draped surface raster texture from registered backend layer preview
  useEffect(() => {
    if (!analysisId || !activeLayerDesc) return;
    let cancelled = false;
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      if (cancelled) return;
      overlayImgRef.current = img;
      setTextureReadyTick((t) => t + 1);
    };
    img.src = lunarisApi.buildLayerPreviewUrl(analysisId, activeLayerDesc.layer_id, {
      version: activeLayerDesc.artifact_version,
      opacity: 1.0,
      maxDim: 1024,
    });
    return () => {
      cancelled = true;
    };
  }, [analysisId, activeLayerDesc]);

  const imgWidthPx = useMemo(
    () => orthoLayer?.width_px ?? activeLayerDesc?.width_px ?? layers.find((l) => l.width_px)?.width_px ?? 840,
    [orthoLayer?.width_px, activeLayerDesc?.width_px, layers]
  );
  const imgHeightPx = useMemo(
    () => orthoLayer?.height_px ?? activeLayerDesc?.height_px ?? layers.find((l) => l.height_px)?.height_px ?? 840,
    [orthoLayer?.height_px, activeLayerDesc?.height_px, layers]
  );

  // Build reusable static DEM vertex + normal + index buffers whenever terrainGrid updates
  const meshBuffers = useMemo(() => {
    if (!elevationGrid || elevationGrid.length < 2) return null;
    const rows = elevationGrid.length;
    const cols = elevationGrid[0].length;
    const mid = 0.5 * (elevRange[0] + elevRange[1]);

    const vertexData = new Float32Array(rows * cols * 8);
    for (let r = 0; r < rows; r++) {
      const v = r / (rows - 1);
      const zWorld = (v - 0.5) * 2.0;
      for (let c = 0; c < cols; c++) {
        const u = c / (cols - 1);
        const xWorld = (u - 0.5) * 2.0;
        const raw = elevationGrid[r][c];
        const elevM = raw !== null && raw !== undefined && Number.isFinite(raw) ? raw : mid;
        const yWorld = ((elevM - mid) / spanM) * 2.0;

        const rPrev = Math.max(0, r - 1);
        const rNext = Math.min(rows - 1, r + 1);
        const cPrev = Math.max(0, c - 1);
        const cNext = Math.min(cols - 1, c + 1);
        const hL = elevationGrid[r][cPrev] ?? elevM;
        const hR = elevationGrid[r][cNext] ?? elevM;
        const hU = elevationGrid[rPrev][c] ?? elevM;
        const hD = elevationGrid[rNext][c] ?? elevM;
        const dxM = (2 * spanM) / Math.max(1, cols - 1);
        const dzM = (2 * spanM) / Math.max(1, rows - 1);
        const nx = (hL - hR) / dxM;
        const nz = (hU - hD) / dzM;
        const ny = 1.0;
        const nl = Math.hypot(nx, ny, nz) || 1;

        const base = (r * cols + c) * 8;
        vertexData[base + 0] = xWorld;
        vertexData[base + 1] = yWorld;
        vertexData[base + 2] = zWorld;
        vertexData[base + 3] = nx / nl;
        vertexData[base + 4] = ny / nl;
        vertexData[base + 5] = nz / nl;
        vertexData[base + 6] = u;
        vertexData[base + 7] = v;
      }
    }

    const triCount = (rows - 1) * (cols - 1) * 2;
    const indices = new Uint32Array(triCount * 3);
    let ptr = 0;
    for (let r = 0; r < rows - 1; r++) {
      for (let c = 0; c < cols - 1; c++) {
        const i0 = r * cols + c;
        const i1 = i0 + 1;
        const i2 = i0 + cols;
        const i3 = i2 + 1;
        indices[ptr++] = i0;
        indices[ptr++] = i2;
        indices[ptr++] = i1;
        indices[ptr++] = i1;
        indices[ptr++] = i2;
        indices[ptr++] = i3;
      }
    }
    return { vertexData, indices, rows, cols };
  }, [elevationGrid, elevRange, spanM]);

  const boulderLineSegments = useMemo(() => {
    if (!elevationGrid || !showPolygons || boulders.length === 0) return EMPTY_BOULDER_SEGMENTS;
    const [west, south, east, north] = boundsLonLat;
    const dLon = Math.max(1e-9, east - west);
    const dLat = Math.max(1e-9, north - south);
    const imgW = Math.max(1, orthoLayer?.width_px ?? 500);
    const imgH = Math.max(1, orthoLayer?.height_px ?? 500);
    const out: Array<{ boulderId: string; coords: Float32Array; center: [number, number, number] }> = [];

    for (const feat of boulders) {
      const polyPx = feat.properties.polygon_px;
      let uvRing: Array<[number, number]> | null = null;
      if ((isApproxActive || feat.geometry?.type !== "Polygon") && polyPx && polyPx.length >= 3) {
        uvRing = polyPx.map((p) => [p[0] / imgW, p[1] / imgH]);
      } else if (feat.geometry?.type === "Polygon") {
        const outer = (feat.geometry.coordinates as number[][][])[0];
        if (outer && outer.length >= 3) {
          uvRing = outer.map((p) => [(p[0] - west) / dLon, (north - p[1]) / dLat]);
        }
      }
      if (!uvRing || uvRing.length < 3) continue;

      const closed = uvRing[0][0] === uvRing[uvRing.length - 1][0] && uvRing[0][1] === uvRing[uvRing.length - 1][1]
        ? uvRing
        : [...uvRing, uvRing[0]];
      const arr = new Float32Array((closed.length - 1) * 6);
      let sx = 0;
      let sy = 0;
      let sz = 0;
      let pts = 0;
      let ptr = 0;
      for (let i = 0; i < closed.length - 1; i++) {
        const [u0, v0] = closed[i];
        const [u1, v1] = closed[i + 1];
        const y0 = sampleElevationNormalizedGrid(elevationGrid, elevRange[0], elevRange[1], u0, v0, spanM) + 0.0025;
        const y1 = sampleElevationNormalizedGrid(elevationGrid, elevRange[0], elevRange[1], u1, v1, spanM) + 0.0025;
        const x0 = (u0 - 0.5) * 2.0;
        const z0 = (v0 - 0.5) * 2.0;
        const x1 = (u1 - 0.5) * 2.0;
        const z1 = (v1 - 0.5) * 2.0;
        arr[ptr++] = x0;
        arr[ptr++] = y0;
        arr[ptr++] = z0;
        arr[ptr++] = x1;
        arr[ptr++] = y1;
        arr[ptr++] = z1;
        sx += x0;
        sy += y0;
        sz += z0;
        pts++;
      }
      if (pts > 0) {
        out.push({ boulderId: feat.properties.boulder_id, coords: arr, center: [sx / pts, sy / pts, sz / pts] });
      }
    }
    return out;
  }, [elevationGrid, showPolygons, boundsLonLat, boulders, elevRange, spanM, isApproxActive, orthoLayer?.width_px, orthoLayer?.height_px]);

  const missionLineSegments = useMemo(() => {
    if (!elevationGrid) {
      return {
        landingCoords: null as Float32Array | null,
        roverCoords: null as Float32Array | null,
        roverTrailCoords: null as Float32Array | null,
        contourCoords: null as Float32Array | null,
        roverWaypointUvs: [] as Array<[number, number]>,
        roverStartUv: null as [number, number] | null,
        roverDestUv: null as [number, number] | null,
      };
    }
    const [west, south, east, north] = boundsLonLat;
    const dLon = Math.max(1e-9, east - west);
    const dLat = Math.max(1e-9, north - south);

    let landingCoords: Float32Array | null = null;
    if (landingResult) {
      const cands =
        landingResult.candidates.length > 0 ? landingResult.candidates : landingResult.exploratory_candidates;
      const cand = cands.find((c) => c.candidate_id === selectedCandidateId) ?? cands[0];
      const ring = cand?.body_polygon_lunar_lon_lat_deg;
      if (ring && ring.length >= 3) {
        const arr = new Float32Array((ring.length - 1) * 6);
        let ptr = 0;
        for (let i = 0; i < ring.length - 1; i++) {
          const u0 = (ring[i][0] - west) / dLon;
          const v0 = (north - ring[i][1]) / dLat;
          const u1 = (ring[i + 1][0] - west) / dLon;
          const v1 = (north - ring[i + 1][1]) / dLat;
          arr[ptr++] = (u0 - 0.5) * 2.0;
          arr[ptr++] = sampleElevationNormalizedGrid(elevationGrid, elevRange[0], elevRange[1], u0, v0, spanM) + 0.005;
          arr[ptr++] = (v0 - 0.5) * 2.0;
          arr[ptr++] = (u1 - 0.5) * 2.0;
          arr[ptr++] = sampleElevationNormalizedGrid(elevationGrid, elevRange[0], elevRange[1], u1, v1, spanM) + 0.005;
          arr[ptr++] = (v1 - 0.5) * 2.0;
        }
        landingCoords = arr;
      }
    }

    const routeValidForDraw = Boolean(
      roverResult &&
        roverResult.feasible &&
        !roverResult.stale &&
        (roverResult.segment_checks ?? []).every((sc) => sc.valid)
    );

    let roverCoords: Float32Array | null = null;
    let roverTrailCoords: Float32Array | null = null;
    let roverWaypointUvs: Array<[number, number]> = [];

    if (routeValidForDraw && roverResult) {
      const llPts =
        !isApproxActive && roverResult.waypoints_lon_lat_deg && roverResult.waypoints_lon_lat_deg.length >= 2
          ? roverResult.waypoints_lon_lat_deg
          : null;
      const pxPts = roverResult.waypoints_px && roverResult.waypoints_px.length >= 2 ? roverResult.waypoints_px : null;
      if (llPts) {
        roverWaypointUvs = llPts.map((pt) => lonLatToTerrainUv([pt[0], pt[1]], boundsLonLat));
      } else if (pxPts) {
        roverWaypointUvs = pxPts.map((pt) => pixelToTerrainUv([pt[0], pt[1]], imgWidthPx, imgHeightPx));
      }

      if (roverWaypointUvs.length >= 2) {
        const arr = new Float32Array((roverWaypointUvs.length - 1) * 6);
        let ptr = 0;
        for (let i = 0; i < roverWaypointUvs.length - 1; i++) {
          const [u0, v0] = roverWaypointUvs[i];
          const [u1, v1] = roverWaypointUvs[i + 1];
          const [x0, z0] = uvToWorldXZ(u0, v0);
          const [x1, z1] = uvToWorldXZ(u1, v1);
          arr[ptr++] = x0;
          arr[ptr++] = sampleElevationNormalizedGrid(elevationGrid, elevRange[0], elevRange[1], u0, v0, spanM) + 0.006;
          arr[ptr++] = z0;
          arr[ptr++] = x1;
          arr[ptr++] = sampleElevationNormalizedGrid(elevationGrid, elevRange[0], elevRange[1], u1, v1, spanM) + 0.006;
          arr[ptr++] = z1;
        }
        roverCoords = arr;
      }

      if (roverProgressTrailPx && roverProgressTrailPx.length >= 2) {
        const arr = new Float32Array((roverProgressTrailPx.length - 1) * 6);
        let ptr = 0;
        for (let i = 0; i < roverProgressTrailPx.length - 1; i++) {
          const [u0, v0] = pixelToTerrainUv(roverProgressTrailPx[i], imgWidthPx, imgHeightPx);
          const [u1, v1] = pixelToTerrainUv(roverProgressTrailPx[i + 1], imgWidthPx, imgHeightPx);
          const [x0, z0] = uvToWorldXZ(u0, v0);
          const [x1, z1] = uvToWorldXZ(u1, v1);
          arr[ptr++] = x0;
          arr[ptr++] = sampleElevationNormalizedGrid(elevationGrid, elevRange[0], elevRange[1], u0, v0, spanM) + 0.0085;
          arr[ptr++] = z0;
          arr[ptr++] = x1;
          arr[ptr++] = sampleElevationNormalizedGrid(elevationGrid, elevRange[0], elevRange[1], u1, v1, spanM) + 0.0085;
          arr[ptr++] = z1;
        }
        roverTrailCoords = arr;
      }
    }

    const roverStartUv = roverStartPx
      ? pixelToTerrainUv(roverStartPx, imgWidthPx, imgHeightPx)
      : roverWaypointUvs[0] ?? null;
    const roverDestUv = roverDestPx
      ? pixelToTerrainUv(roverDestPx, imgWidthPx, imgHeightPx)
      : roverWaypointUvs.length >= 2
      ? roverWaypointUvs[roverWaypointUvs.length - 1]
      : null;

    let contourCoords: Float32Array | null = null;
    if (simulationResult) {
      const sCands =
        simulationResult.candidates.length > 0
          ? simulationResult.candidates
          : simulationResult.exploratory_candidates;
      const activeS = sCands.find((c) => c.candidate_id === selectedSimCandidateId) ?? sCands[0];
      const c95 = activeS?.dispersion_contours?.find((d) => d.contour_id === "95_percent");
      if (c95?.ring_px && c95.ring_px.length >= 3) {
        const wPx = activeLayerDesc?.width_px ?? imgWidthPx;
        const hPx = activeLayerDesc?.height_px ?? imgHeightPx;
        const arr = new Float32Array((c95.ring_px.length - 1) * 6);
        let ptr = 0;
        for (let i = 0; i < c95.ring_px.length - 1; i++) {
          const u0 = c95.ring_px[i][0] / Math.max(1, wPx);
          const v0 = c95.ring_px[i][1] / Math.max(1, hPx);
          const u1 = c95.ring_px[i + 1][0] / Math.max(1, wPx);
          const v1 = c95.ring_px[i + 1][1] / Math.max(1, hPx);
          arr[ptr++] = (u0 - 0.5) * 2.0;
          arr[ptr++] = sampleElevationNormalizedGrid(elevationGrid, elevRange[0], elevRange[1], u0, v0, spanM) + 0.0055;
          arr[ptr++] = (v0 - 0.5) * 2.0;
          arr[ptr++] = (u1 - 0.5) * 2.0;
          arr[ptr++] = sampleElevationNormalizedGrid(elevationGrid, elevRange[0], elevRange[1], u1, v1, spanM) + 0.0055;
          arr[ptr++] = (v1 - 0.5) * 2.0;
        }
        contourCoords = arr;
      }
    }

    return {
      landingCoords,
      roverCoords,
      roverTrailCoords,
      contourCoords,
      roverWaypointUvs,
      roverStartUv,
      roverDestUv,
    };
  }, [
    elevationGrid,
    boundsLonLat,
    elevRange,
    spanM,
    landingResult,
    selectedCandidateId,
    roverResult,
    roverProgressTrailPx,
    roverStartPx,
    roverDestPx,
    isApproxActive,
    imgWidthPx,
    imgHeightPx,
    simulationResult,
    selectedSimCandidateId,
    activeLayerDesc,
  ]);

  const useFallback = force2DFallback || webglFailed;
  const hasMesh = Boolean(meshBuffers);
  const canRenderGlCanvas =
    !useFallback &&
    !isLoading &&
    !approxLoading &&
    !approxError &&
    Boolean(elevationGrid) &&
    (isApproxActive || (!error && Boolean(terrainMeta?.available)));

  const sceneDataRef = useRef({
    boulderLineSegments,
    missionLineSegments,
    selectedBoulderId,
    hoveredBoulderId,
    verticalExaggeration,
    cameraMode,
    roverCurrentPx,
    roverStartPx,
    roverHeadingRad,
    roverVisitedWaypointCount,
    elevationGrid,
    elevRange,
    spanM,
    imgWidthPx,
    imgHeightPx,
  });
  sceneDataRef.current = {
    boulderLineSegments,
    missionLineSegments,
    selectedBoulderId,
    hoveredBoulderId,
    verticalExaggeration,
    cameraMode,
    roverCurrentPx,
    roverStartPx,
    roverHeadingRad,
    roverVisitedWaypointCount,
    elevationGrid,
    elevRange,
    spanM,
    imgWidthPx,
    imgHeightPx,
  };

  // Release stuck drag state if pointer is released outside the canvas
  useEffect(() => {
    const onWindowMouseUp = () => {
      dragRef.current.active = false;
    };
    window.addEventListener("mouseup", onWindowMouseUp);
    return () => window.removeEventListener("mouseup", onWindowMouseUp);
  }, []);

  // Attach non-passive wheel listener to zoom smoothly without passive-event warnings
  useEffect(() => {
    if (!canRenderGlCanvas) return;
    const canvas = glCanvasRef.current;
    if (!canvas) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      if (sceneDataRef.current.cameraMode !== "overview") return;
      const factor = e.deltaY < 0 ? 0.9 : 1.1;
      camRef.current = {
        ...camRef.current,
        dist: Math.max(0.85, Math.min(4.8, camRef.current.dist * factor)),
      };
      scheduleDraw();
    };
    canvas.addEventListener("wheel", onWheel, { passive: false });
    return () => canvas.removeEventListener("wheel", onWheel);
  }, [canRenderGlCanvas, scheduleDraw]);

  // Effect A: Initialize WebGL context, shaders, buffers, and ResizeObserver once per mount/mesh availability
  useEffect(() => {
    if (useFallback || !hasMesh) return;
    const canvas = glCanvasRef.current;
    const container = containerRef.current;
    if (!canvas || !container) return;

    const gl = canvas.getContext("webgl", { antialias: true, alpha: false });
    if (!gl) {
      setWebglFailed(true);
      return;
    }

    const uintExt = gl.getExtension("OES_element_index_uint");
    if (!uintExt) {
      setWebglFailed(true);
      return;
    }

    const compile = (type: number, src: string) => {
      const sh = gl.createShader(type);
      if (!sh) return null;
      gl.shaderSource(sh, src);
      gl.compileShader(sh);
      if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
        gl.deleteShader(sh);
        return null;
      }
      return sh;
    };
    const vs = compile(gl.VERTEX_SHADER, VERT_SRC);
    const fs = compile(gl.FRAGMENT_SHADER, FRAG_SRC);
    const prog = gl.createProgram();
    if (!vs || !fs || !prog) {
      if (vs) gl.deleteShader(vs);
      if (fs) gl.deleteShader(fs);
      if (prog) gl.deleteProgram(prog);
      setWebglFailed(true);
      return;
    }
    gl.attachShader(prog, vs);
    gl.attachShader(prog, fs);
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
      gl.deleteProgram(prog);
      gl.deleteShader(vs);
      gl.deleteShader(fs);
      setWebglFailed(true);
      return;
    }

    const vbo = gl.createBuffer();
    const ibo = gl.createBuffer();
    const lineVbo = gl.createBuffer();
    const tex = gl.createTexture();
    if (!vbo || !ibo || !lineVbo || !tex) {
      if (vbo) gl.deleteBuffer(vbo);
      if (ibo) gl.deleteBuffer(ibo);
      if (lineVbo) gl.deleteBuffer(lineVbo);
      if (tex) gl.deleteTexture(tex);
      gl.deleteProgram(prog);
      gl.deleteShader(vs);
      gl.deleteShader(fs);
      setWebglFailed(true);
      return;
    }

    glResourcesRef.current = {
      gl,
      prog,
      vs,
      fs,
      vbo,
      ibo,
      lineVbo,
      tex,
      hasTex: false,
      indexCount: 0,
      uMvp: gl.getUniformLocation(prog, "uMvp"),
      uExag: gl.getUniformLocation(prog, "uExag"),
      uUseTex: gl.getUniformLocation(prog, "uUseTex"),
      uUseFlatColor: gl.getUniformLocation(prog, "uUseFlatColor"),
      uFlatColor: gl.getUniformLocation(prog, "uFlatColor"),
      aPos: gl.getAttribLocation(prog, "aPos"),
      aNorm: gl.getAttribLocation(prog, "aNorm"),
      aUv: gl.getAttribLocation(prog, "aUv"),
    };

    drawSceneRef.current = () => {
      const res = glResourcesRef.current;
      if (!res || res.indexCount === 0) return;
      const t0 = performance.now();
      const cw = container.clientWidth || 800;
      const ch = container.clientHeight || 600;
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      if (canvas.width !== Math.round(cw * dpr) || canvas.height !== Math.round(ch * dpr)) {
        canvas.width = Math.round(cw * dpr);
        canvas.height = Math.round(ch * dpr);
      }
      const {
        gl: rgl,
        prog: rProg,
        vbo: rVbo,
        ibo: rIbo,
        lineVbo: rLineVbo,
        tex: rTex,
        hasTex,
        indexCount,
        uMvp,
        uExag,
        uUseTex,
        uUseFlatColor,
        uFlatColor,
        aPos,
        aNorm,
        aUv,
      } = res;
      const {
        boulderLineSegments: curBoulders,
        missionLineSegments: curMissions,
        selectedBoulderId: curSelBoulder,
        hoveredBoulderId: curHovBoulder,
        verticalExaggeration: curExag,
        cameraMode: curCameraMode,
        roverCurrentPx: curRoverPxProp,
        roverStartPx: curRoverStartPx,
        roverHeadingRad: curRoverHeading,
        roverVisitedWaypointCount: curVisitedCount,
        elevationGrid: curElevGrid,
        elevRange: curElevRange,
        spanM: curSpanM,
        imgWidthPx: curImgW,
        imgHeightPx: curImgH,
      } = sceneDataRef.current;

      rgl.viewport(0, 0, canvas.width, canvas.height);
      rgl.enable(rgl.DEPTH_TEST);
      rgl.clearColor(0.031, 0.043, 0.071, 1.0);
      rgl.clear(rgl.COLOR_BUFFER_BIT | rgl.DEPTH_BUFFER_BIT);

      const sampleTerrainYExag = (wx: number, wz: number) => {
        if (!curElevGrid) return 0;
        const [su, sv] = worldXZToUv(wx, wz);
        return (
          sampleElevationNormalizedGrid(
            curElevGrid,
            curElevRange[0],
            curElevRange[1],
            clamp01(su),
            clamp01(sv),
            curSpanM
          ) * curExag
        );
      };

      const activeRoverPx = curRoverPxProp ?? curRoverStartPx;
      let roverWorldPosExag: [number, number, number] | null = null;
      if (activeRoverPx && curElevGrid) {
        const [ru, rv] = pixelToTerrainUv(activeRoverPx, curImgW, curImgH);
        const [rx, rz] = uvToWorldXZ(ru, rv);
        const ryExag =
          sampleElevationNormalizedGrid(curElevGrid, curElevRange[0], curElevRange[1], ru, rv, curSpanM) * curExag;
        roverWorldPosExag = [rx, ryExag, rz];
      }

      let proj: Float32Array;
      let view: Float32Array;
      if (curCameraMode !== "overview" && roverWorldPosExag && curElevGrid) {
        const now = performance.now();
        const dtSec =
          lastDrawTsRef.current !== null ? Math.max(0.001, Math.min(0.1, (now - lastDrawTsRef.current) / 1000)) : 0.016;
        lastDrawTsRef.current = now;
        const camStep = computeRoverCameraPose({
          mode: curCameraMode,
          roverPosExag: roverWorldPosExag,
          headingRad: curRoverHeading ?? 0,
          sampleTerrainYExag,
          prevPose: smoothCamRef.current,
          dtSec,
        });
        smoothCamRef.current = camStep.pose;
        proj = mat4Perspective((camStep.pose.fovDeg * Math.PI) / 180, cw / Math.max(1, ch), camStep.pose.near, 30);
        view = mat4LookAt(camStep.pose.eye, camStep.pose.target);
        if (!camStep.settled) {
          scheduleDraw();
        }
      } else {
        smoothCamRef.current = null;
        lastDrawTsRef.current = null;
        const { yawDeg, pitchDeg, dist, panX, panZ } = camRef.current;
        const yaw = (yawDeg * Math.PI) / 180;
        const pitch = (pitchDeg * Math.PI) / 180;
        const eye: [number, number, number] = [
          panX + dist * Math.cos(pitch) * Math.sin(yaw),
          dist * Math.sin(pitch),
          panZ + dist * Math.cos(pitch) * Math.cos(yaw),
        ];
        proj = mat4Perspective((45 * Math.PI) / 180, cw / Math.max(1, ch), 0.05, 30);
        view = mat4LookAt(eye, [panX, 0, panZ]);
      }

      const mvp = mat4Multiply(proj, view);
      lastMvpRef.current = mvp;

      rgl.useProgram(rProg);
      rgl.uniformMatrix4fv(uMvp, false, mvp);
      rgl.uniform1f(uExag, curExag);
      rgl.uniform1f(uUseTex, hasTex ? 1.0 : 0.0);
      rgl.uniform1f(uUseFlatColor, 0.0);

      rgl.bindBuffer(rgl.ARRAY_BUFFER, rVbo);
      rgl.bindBuffer(rgl.ELEMENT_ARRAY_BUFFER, rIbo);
      const strideBytes = 8 * 4;
      rgl.enableVertexAttribArray(aPos);
      rgl.vertexAttribPointer(aPos, 3, rgl.FLOAT, false, strideBytes, 0);
      rgl.enableVertexAttribArray(aNorm);
      rgl.vertexAttribPointer(aNorm, 3, rgl.FLOAT, false, strideBytes, 3 * 4);
      rgl.enableVertexAttribArray(aUv);
      rgl.vertexAttribPointer(aUv, 2, rgl.FLOAT, false, strideBytes, 6 * 4);

      if (hasTex) {
        rgl.activeTexture(rgl.TEXTURE0);
        rgl.bindTexture(rgl.TEXTURE_2D, rTex);
      }
      rgl.drawElements(rgl.TRIANGLES, indexCount, rgl.UNSIGNED_INT, 0);

      if (curBoulders.length > 0) {
        rgl.disableVertexAttribArray(aNorm);
        rgl.disableVertexAttribArray(aUv);
        rgl.uniform1f(uUseFlatColor, 1.0);
        rgl.bindBuffer(rgl.ARRAY_BUFFER, rLineVbo);
        const screenList: Array<{ boulderId: string; sx: number; sy: number }> = [];

        for (const seg of curBoulders) {
          const isSel = seg.boulderId === curSelBoulder;
          const isHov = seg.boulderId === curHovBoulder;
          if (isSel) rgl.uniform4f(uFlatColor, 0.259, 0.851, 0.961, 1.0);
          else if (isHov) rgl.uniform4f(uFlatColor, 1.0, 1.0, 1.0, 1.0);
          else rgl.uniform4f(uFlatColor, 0.949, 0.824, 0.498, 0.9);

          rgl.bufferData(rgl.ARRAY_BUFFER, seg.coords, rgl.DYNAMIC_DRAW);
          rgl.vertexAttribPointer(aPos, 3, rgl.FLOAT, false, 0, 0);
          rgl.drawArrays(rgl.LINES, 0, seg.coords.length / 3);

          const sc = projectPoint(mvp, seg.center[0], seg.center[1] * curExag, seg.center[2], cw, ch);
          if (sc) screenList.push({ boulderId: seg.boulderId, sx: sc[0], sy: sc[1] });
        }
        boulderScreenPtsRef.current = screenList;
      } else {
        boulderScreenPtsRef.current = [];
      }

      if (
        curMissions.landingCoords ||
        curMissions.roverCoords ||
        curMissions.roverTrailCoords ||
        curMissions.contourCoords
      ) {
        rgl.disableVertexAttribArray(aNorm);
        rgl.disableVertexAttribArray(aUv);
        rgl.uniform1f(uUseFlatColor, 1.0);
        rgl.bindBuffer(rgl.ARRAY_BUFFER, rLineVbo);
        if (curMissions.landingCoords) {
          rgl.uniform4f(uFlatColor, 0.914, 0.769, 0.416, 1.0);
          rgl.bufferData(rgl.ARRAY_BUFFER, curMissions.landingCoords, rgl.DYNAMIC_DRAW);
          rgl.vertexAttribPointer(aPos, 3, rgl.FLOAT, false, 0, 0);
          rgl.drawArrays(rgl.LINES, 0, curMissions.landingCoords.length / 3);
        }
        if (curMissions.contourCoords) {
          rgl.uniform4f(uFlatColor, 0.259, 0.851, 0.961, 1.0);
          rgl.bufferData(rgl.ARRAY_BUFFER, curMissions.contourCoords, rgl.DYNAMIC_DRAW);
          rgl.vertexAttribPointer(aPos, 3, rgl.FLOAT, false, 0, 0);
          rgl.drawArrays(rgl.LINES, 0, curMissions.contourCoords.length / 3);
        }
        if (curMissions.roverCoords) {
          rgl.uniform4f(uFlatColor, 0.353, 0.831, 0.769, 0.95);
          rgl.bufferData(rgl.ARRAY_BUFFER, curMissions.roverCoords, rgl.DYNAMIC_DRAW);
          rgl.vertexAttribPointer(aPos, 3, rgl.FLOAT, false, 0, 0);
          rgl.drawArrays(rgl.LINES, 0, curMissions.roverCoords.length / 3);
        }
        if (curMissions.roverTrailCoords) {
          rgl.uniform4f(uFlatColor, 0.204, 0.827, 0.6, 1.0);
          rgl.bufferData(rgl.ARRAY_BUFFER, curMissions.roverTrailCoords, rgl.DYNAMIC_DRAW);
          rgl.vertexAttribPointer(aPos, 3, rgl.FLOAT, false, 0, 0);
          rgl.drawArrays(rgl.LINES, 0, curMissions.roverTrailCoords.length / 3);
        }
      }

      // Draw lit 3D beacons (landing site, destination, waypoints) and procedural rover in post-exag space
      const hasSolidOverlays = Boolean(
        curMissions.roverStartUv ||
          curMissions.roverDestUv ||
          curMissions.roverWaypointUvs.length > 0 ||
          roverWorldPosExag
      );
      if (hasSolidOverlays && curElevGrid) {
        const drawLitMesh = (buf: Float32Array, rgba: [number, number, number, number]) => {
          if (buf.length === 0) return;
          rgl.uniform4f(uFlatColor, rgba[0], rgba[1], rgba[2], rgba[3]);
          rgl.bufferData(rgl.ARRAY_BUFFER, buf, rgl.DYNAMIC_DRAW);
          rgl.vertexAttribPointer(aPos, 3, rgl.FLOAT, false, strideBytes, 0);
          rgl.vertexAttribPointer(aNorm, 3, rgl.FLOAT, false, strideBytes, 3 * 4);
          rgl.drawArrays(rgl.TRIANGLES, 0, buf.length / 8);
        };

        rgl.uniform1f(uExag, 1.0);
        rgl.uniform1f(uUseFlatColor, 2.0);
        rgl.bindBuffer(rgl.ARRAY_BUFFER, rLineVbo);
        rgl.enableVertexAttribArray(aPos);
        rgl.enableVertexAttribArray(aNorm);
        rgl.disableVertexAttribArray(aUv);

        if (curMissions.roverStartUv) {
          const [sx, sz] = uvToWorldXZ(curMissions.roverStartUv[0], curMissions.roverStartUv[1]);
          const sy = sampleTerrainYExag(sx, sz);
          drawLitMesh(buildMarkerBeaconMesh(sx, sy, sz, 0.011, 0.048), [0.95, 0.78, 0.35, 1.0]);
        }
        if (curMissions.roverDestUv) {
          const [dx, dz] = uvToWorldXZ(curMissions.roverDestUv[0], curMissions.roverDestUv[1]);
          const dy = sampleTerrainYExag(dx, dz);
          drawLitMesh(buildMarkerBeaconMesh(dx, dy, dz, 0.011, 0.052), [0.97, 0.44, 0.44, 1.0]);
        }
        if (curMissions.roverWaypointUvs.length > 2) {
          const step = Math.max(1, Math.floor((curMissions.roverWaypointUvs.length - 2) / 14));
          for (let i = 1; i < curMissions.roverWaypointUvs.length - 1; i += step) {
            const [wu, wv] = curMissions.roverWaypointUvs[i];
            const [wx, wz] = uvToWorldXZ(wu, wv);
            const wy = sampleTerrainYExag(wx, wz);
            const visited = i < curVisitedCount;
            drawLitMesh(
              buildMarkerBeaconMesh(wx, wy, wz, 0.0055, 0.022),
              visited ? [0.204, 0.827, 0.6, 1.0] : [0.259, 0.851, 0.961, 0.95]
            );
          }
        }
        if (roverWorldPosExag && curCameraMode !== "pov") {
          const roverParts = buildProceduralRoverMesh(
            roverWorldPosExag[0],
            roverWorldPosExag[1],
            roverWorldPosExag[2],
            curRoverHeading ?? 0,
            0.018
          );
          drawLitMesh(roverParts.wheels, [0.22, 0.25, 0.31, 1.0]);
          drawLitMesh(roverParts.chassis, [0.89, 0.84, 0.67, 1.0]);
          drawLitMesh(roverParts.deck, [0.16, 0.48, 0.82, 1.0]);
          drawLitMesh(roverParts.mast, [0.259, 0.851, 0.961, 1.0]);
        }
      }

      if (frameMsSpanRef.current) {
        const frameMs = Math.round((performance.now() - t0) * 10) / 10;
        frameMsSpanRef.current.textContent = ` • ${frameMs} ms frame`;
      }
    };

    const ro = new ResizeObserver(() => scheduleDraw());
    ro.observe(container);

    return () => {
      if (rafIdRef.current !== null) {
        window.cancelAnimationFrame(rafIdRef.current);
        rafIdRef.current = null;
      }
      ro.disconnect();
      drawSceneRef.current = () => {};
      glResourcesRef.current = null;
      gl.deleteTexture(tex);
      gl.deleteBuffer(vbo);
      gl.deleteBuffer(ibo);
      gl.deleteBuffer(lineVbo);
      gl.deleteProgram(prog);
      gl.deleteShader(vs);
      gl.deleteShader(fs);
    };
  }, [useFallback, hasMesh, scheduleDraw]);

  // Effect B: Upload DEM mesh vertex/index data when meshBuffers updates
  useEffect(() => {
    const res = glResourcesRef.current;
    if (useFallback || !meshBuffers || !res) return;
    res.gl.bindBuffer(res.gl.ARRAY_BUFFER, res.vbo);
    res.gl.bufferData(res.gl.ARRAY_BUFFER, meshBuffers.vertexData, res.gl.STATIC_DRAW);
    res.gl.bindBuffer(res.gl.ELEMENT_ARRAY_BUFFER, res.ibo);
    res.gl.bufferData(res.gl.ELEMENT_ARRAY_BUFFER, meshBuffers.indices, res.gl.STATIC_DRAW);
    res.indexCount = meshBuffers.indices.length;
    scheduleDraw();
  }, [useFallback, meshBuffers, scheduleDraw]);

  // Effect C: Upload draped raster texture when image loads
  useEffect(() => {
    const res = glResourcesRef.current;
    if (useFallback || !hasMesh || !res) return;
    const img = overlayImgRef.current;
    if (img && img.complete && img.naturalWidth > 0) {
      res.gl.bindTexture(res.gl.TEXTURE_2D, res.tex);
      res.gl.texParameteri(res.gl.TEXTURE_2D, res.gl.TEXTURE_WRAP_S, res.gl.CLAMP_TO_EDGE);
      res.gl.texParameteri(res.gl.TEXTURE_2D, res.gl.TEXTURE_WRAP_T, res.gl.CLAMP_TO_EDGE);
      res.gl.texParameteri(res.gl.TEXTURE_2D, res.gl.TEXTURE_MIN_FILTER, res.gl.LINEAR);
      res.gl.texParameteri(res.gl.TEXTURE_2D, res.gl.TEXTURE_MAG_FILTER, res.gl.LINEAR);
      res.gl.texImage2D(res.gl.TEXTURE_2D, 0, res.gl.RGBA, res.gl.RGBA, res.gl.UNSIGNED_BYTE, img);
      res.hasTex = true;
      scheduleDraw();
    }
  }, [useFallback, hasMesh, textureReadyTick, scheduleDraw]);

  // Effect D: Redraw on overlay, selection, vertical exaggeration, or rover playback/camera changes
  useEffect(() => {
    if (useFallback || !hasMesh) return;
    scheduleDraw();
  }, [
    useFallback,
    hasMesh,
    boulderLineSegments,
    missionLineSegments,
    selectedBoulderId,
    hoveredBoulderId,
    verticalExaggeration,
    cameraMode,
    roverCurrentPx,
    roverStartPx,
    roverDestPx,
    roverHeadingRad,
    roverVisitedWaypointCount,
    scheduleDraw,
  ]);

  // 2D Shaded Relief Fallback renderer when WebGL is disabled/unavailable
  useEffect(() => {
    if (!useFallback || !elevationGrid) return;
    const canvas = fallbackCanvasRef.current;
    const container = containerRef.current;
    if (!canvas || !container) return;
    const cw = container.clientWidth || 800;
    const ch = container.clientHeight || 600;
    canvas.width = cw;
    canvas.height = ch;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.fillStyle = "#080b12";
    ctx.fillRect(0, 0, cw, ch);
    const pad = 40;
    const side = Math.min(cw - pad * 2, ch - pad * 2);
    const ox = (cw - side) * 0.5;
    const oy = (ch - side) * 0.5;

    const rows = elevationGrid.length;
    const cols = elevationGrid[0].length;
    const cwCell = side / cols;
    const chCell = side / rows;
    const [emin, emax] = elevRange;
    const spanE = Math.max(0.5, emax - emin);
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const val = elevationGrid[r][c];
        if (val === null) continue;
        const norm = Math.max(0, Math.min(1, (val - emin) / spanE));
        const lum = Math.round(35 + norm * 165);
        ctx.fillStyle = `rgb(${lum}, ${Math.round(lum * 1.02)}, ${Math.round(lum * 1.08)})`;
        ctx.fillRect(ox + c * cwCell, oy + r * chCell, Math.ceil(cwCell), Math.ceil(chCell));
      }
    }

    if (overlayImgRef.current && overlayImgRef.current.complete && overlayImgRef.current.naturalWidth > 0) {
      ctx.save();
      ctx.globalAlpha = 0.65;
      ctx.drawImage(overlayImgRef.current, ox, oy, side, side);
      ctx.restore();
    }

    const [west, south, east, north] = boundsLonLat;
    const dLon = Math.max(1e-9, east - west);
    const dLat = Math.max(1e-9, north - south);
    if (showPolygons) {
      for (const f of boulders) {
        if (f.geometry?.type !== "Polygon") continue;
        const outer = (f.geometry.coordinates as number[][][])[0];
        if (!outer || outer.length < 3) continue;
        ctx.beginPath();
        outer.forEach((pt, idx) => {
          const sx = ox + ((pt[0] - west) / dLon) * side;
          const sy = oy + ((north - pt[1]) / dLat) * side;
          if (idx === 0) ctx.moveTo(sx, sy);
          else ctx.lineTo(sx, sy);
        });
        ctx.closePath();
        ctx.strokeStyle = f.properties.boulder_id === selectedBoulderId ? "#42D9F5" : "#F2D27F";
        ctx.lineWidth = f.properties.boulder_id === selectedBoulderId ? 2 : 1;
        ctx.stroke();
      }
    }

    if (missionLineSegments.roverWaypointUvs.length >= 2) {
      ctx.beginPath();
      missionLineSegments.roverWaypointUvs.forEach(([u, v], idx) => {
        const sx = ox + u * side;
        const sy = oy + v * side;
        if (idx === 0) ctx.moveTo(sx, sy);
        else ctx.lineTo(sx, sy);
      });
      ctx.strokeStyle = "#5ad4c4";
      ctx.lineWidth = 2.5;
      ctx.stroke();
    }
    if (roverStartPx) {
      const [su, sv] = pixelToTerrainUv(roverStartPx, imgWidthPx, imgHeightPx);
      ctx.fillStyle = "#f2c85b";
      ctx.beginPath();
      ctx.arc(ox + su * side, oy + sv * side, 5, 0, Math.PI * 2);
      ctx.fill();
    }
    if (roverDestPx) {
      const [du, dv] = pixelToTerrainUv(roverDestPx, imgWidthPx, imgHeightPx);
      ctx.fillStyle = "#f87171";
      ctx.beginPath();
      ctx.arc(ox + du * side, oy + dv * side, 5, 0, Math.PI * 2);
      ctx.fill();
    }
    const activeFallbackPx = roverCurrentPx ?? roverStartPx;
    if (activeFallbackPx) {
      const [ru, rv] = pixelToTerrainUv(activeFallbackPx, imgWidthPx, imgHeightPx);
      ctx.fillStyle = "#42d9f5";
      ctx.beginPath();
      ctx.arc(ox + ru * side, oy + rv * side, 6, 0, Math.PI * 2);
      ctx.fill();
    }
  }, [
    useFallback,
    elevationGrid,
    elevRange,
    boundsLonLat,
    boulders,
    selectedBoulderId,
    showPolygons,
    textureReadyTick,
    missionLineSegments,
    roverStartPx,
    roverDestPx,
    roverCurrentPx,
    imgWidthPx,
    imgHeightPx,
  ]);

  const handleViewportClick = (clientX: number, clientY: number) => {
    const container = containerRef.current;
    if (!container) return;
    const rect = container.getBoundingClientRect();
    const sx = clientX - rect.left;
    const sy = clientY - rect.top;

    // 0. If destination picking is active, resolve exact terrain UV via raycast (or fallback bounds)
    if (roverPickTarget === "destination" && onPickRoverPointPx) {
      if (!useFallback && lastMvpRef.current && elevationGrid) {
        const hit = intersectRayWithTerrainGrid({
          sx,
          sy,
          width: Math.max(1, rect.width),
          height: Math.max(1, rect.height),
          mvp: lastMvpRef.current,
          elevationGrid,
          elevRange,
          spanM,
          verticalExaggeration,
        });
        if (hit) {
          onPickRoverPointPx([
            Math.round(hit.u * (imgWidthPx - 1)),
            Math.round(hit.v * (imgHeightPx - 1)),
          ]);
        }
        return;
      }
      const cw = Math.max(1, rect.width);
      const ch = Math.max(1, rect.height);
      const pad = 40;
      const side = Math.max(1, Math.min(cw - pad * 2, ch - pad * 2));
      const ox = (cw - side) * 0.5;
      const oy = (ch - side) * 0.5;
      const fx = clamp01((sx - ox) / side);
      const fy = clamp01((sy - oy) / side);
      onPickRoverPointPx([Math.round(fx * (imgWidthPx - 1)), Math.round(fy * (imgHeightPx - 1))]);
      return;
    }

    // 1. Check projected boulder screen picking (within 16 px radius)
    let bestId: string | null = null;
    let bestDist = 16;
    for (const pt of boulderScreenPtsRef.current) {
      const d = Math.hypot(pt.sx - sx, pt.sy - sy);
      if (d < bestDist) {
        bestDist = d;
        bestId = pt.boulderId;
      }
    }
    if (bestId) {
      onSelectBoulder(bestId);
      return;
    }

    // 2. Otherwise inspect intersected or screen-mapped cell on terrain
    const [west, south, east, north] = boundsLonLat;
    let fx = clamp01(sx / Math.max(1, rect.width));
    let fy = clamp01(sy / Math.max(1, rect.height));
    if (!useFallback && lastMvpRef.current && elevationGrid) {
      const hit = intersectRayWithTerrainGrid({
        sx,
        sy,
        width: Math.max(1, rect.width),
        height: Math.max(1, rect.height),
        mvp: lastMvpRef.current,
        elevationGrid,
        elevRange,
        spanM,
        verticalExaggeration,
      });
      if (hit) {
        fx = hit.u;
        fy = hit.v;
      }
    }
    const lonDeg = west + fx * (east - west);
    const latDeg = north - fy * (north - south);
    const col = Math.round(fx * (imgWidthPx - 1));
    const row = Math.round(fy * (imgHeightPx - 1));
    onSelectCell({
      row,
      col,
      lonDeg,
      latDeg,
      pxX: col,
      pxY: row,
      layerId: activeInspectLayerId,
    });
  };

  if (isLoading || approxLoading) {
    return (
      <div className="flex h-full w-full items-center justify-center bg-[#080b12] font-mono-tech text-xs text-[#93a4b8]">
        {approxLoading
          ? "Generating interactive 3D terrain relief from current observation..."
          : "Loading DEM elevation grid..."}
      </div>
    );
  }

  if (approxError || !elevationGrid || (!isApproxActive && (error || !terrainMeta?.available))) {
    return (
      <div className="flex h-full w-full flex-col items-center justify-center gap-2 bg-[#080b12] p-6 text-center text-xs text-[#93a4b8]">
        <Mountain className="h-8 w-8 text-[#9275ff]" />
        <p className="font-display text-sm font-semibold text-[#edf2f7]">
          DEM-Derived 3D Terrain Unavailable
        </p>
        <p className="max-w-md">
          {approxError ||
            error ||
            "Select a completed analysis to render its 3D terrain mesh."}
        </p>
      </div>
    );
  }

  const drapeChoices = layers.filter(
    (l) =>
      (l.layer_type === "scientific_raster" ||
        l.layer_type === "rendered_overlay" ||
        l.layer_type === "terrain_elevation") &&
      l.availability_status !== "MISSING_REQUIRED_DATA" &&
      l.availability_status !== "NOT_AVAILABLE"
  );

  return (
    <div ref={containerRef} className="relative h-full w-full select-none overflow-hidden bg-[#080b12]">
      {useFallback ? (
        <canvas
          ref={fallbackCanvasRef}
          data-testid="terrain-3d-fallback-canvas"
          className={`h-full w-full ${roverPickTarget === "destination" ? "cursor-crosshair" : "cursor-pointer"}`}
          onClick={(e) => handleViewportClick(e.clientX, e.clientY)}
        />
      ) : (
        <canvas
          ref={glCanvasRef}
          data-testid="terrain-3d-webgl-canvas"
          className={`h-full w-full ${
            roverPickTarget === "destination"
              ? "cursor-crosshair"
              : cameraMode === "overview"
              ? "cursor-grab active:cursor-grabbing"
              : "cursor-default"
          }`}
          onContextMenu={(e) => e.preventDefault()}
          onMouseDown={(e) => {
            dragRef.current = {
              active: true,
              panMode: e.shiftKey || e.button === 2 || e.button === 1,
              startX: e.clientX,
              startY: e.clientY,
              yaw0: camRef.current.yawDeg,
              pitch0: camRef.current.pitchDeg,
              panX0: camRef.current.panX,
              panZ0: camRef.current.panZ,
              moved: false,
            };
          }}
          onMouseMove={(e) => {
            if (!dragRef.current.active) return;
            const dx = e.clientX - dragRef.current.startX;
            const dy = e.clientY - dragRef.current.startY;
            if (Math.hypot(dx, dy) > 4) dragRef.current.moved = true;
            if (cameraMode !== "overview") return;
            if (dragRef.current.panMode) {
              const panScale = camRef.current.dist * 0.0022;
              camRef.current = {
                ...camRef.current,
                panX: Math.max(-1.8, Math.min(1.8, dragRef.current.panX0 - dx * panScale)),
                panZ: Math.max(-1.8, Math.min(1.8, dragRef.current.panZ0 - dy * panScale)),
              };
            } else {
              camRef.current = {
                ...camRef.current,
                yawDeg: dragRef.current.yaw0 - dx * 0.35,
                pitchDeg: Math.max(12, Math.min(86, dragRef.current.pitch0 + dy * 0.3)),
              };
            }
            scheduleDraw();
          }}
          onMouseUp={(e) => {
            const moved = dragRef.current.moved;
            dragRef.current.active = false;
            if (!moved) {
              handleViewportClick(e.clientX, e.clientY);
            }
          }}
        />
      )}

      {/* Non-overlapping Scientific Terrain Honesty HUD */}
      <div
        className={`pointer-events-none absolute left-3 ${
          roverCurrentPx || roverStartPx || cameraMode !== "overview" ? "top-3" : "top-14"
        } z-10 flex max-w-lg flex-col gap-1.5`}
      >
        {(roverCurrentPx || roverStartPx || cameraMode !== "overview") && (
          <div className="glass-hud inline-flex w-fit items-center gap-1.5 rounded-md border-[var(--accent-primary)]/50 px-2.5 py-1 font-mono-tech text-[10px] text-[var(--accent-primary)]">
            <Navigation className="h-3 w-3 shrink-0" />
            <span>
              {cameraMode === "follow"
                ? "CAMERA: FOLLOW ROVER (3RD PERSON)"
                : cameraMode === "pov"
                ? "CAMERA: ROVER POV (1ST PERSON MAST)"
                : "CAMERA: MISSION OVERVIEW"}
              {isAnimatingRover ? " • TRAVERSING" : ""}
            </span>
          </div>
        )}
        {isApproxActive ? (
          <div className="flex items-center gap-1.5 rounded-md border border-amber-500/60 bg-amber-950/85 px-2.5 py-1.5 text-[10px] text-amber-200 backdrop-blur-md">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-400" />
            <span>
              <strong>APPROXIMATE 3D RELIEF:</strong> Image-derived surface estimate from current observation (NOT measured DEM elevation) • Drag: rotate • Shift/Right-drag: pan
            </span>
          </div>
        ) : (
          <div className="glass-hud rounded-md px-2.5 py-1.5 font-mono-tech text-[10px] text-[var(--text-primary)]">
            <span className="text-[var(--accent-primary)]">3D DEM TERRAIN ({terrainGrid?.rows}x{terrainGrid?.cols})</span> • Native{" "}
            {terrainMeta?.native_dem_resolution_m ?? 2.0} m/px • Visual Exag {verticalExaggeration.toFixed(1)}x (NOT true
            boulder heights)
            <span ref={frameMsSpanRef} />
          </div>
        )}
        {useFallback && (
          <div className="flex items-center gap-1.5 rounded-md border border-[#e9c46a]/55 bg-[#101620]/92 px-2.5 py-1 text-[10px] text-[#f2d27f] backdrop-blur-md">
            <AlertTriangle className="h-3 w-3 shrink-0" />
            <span>WebGL fallback active: showing shaded 2D DEM relief + draped overlay.</span>
          </div>
        )}
      </div>

      {/* Bottom-left Drape Layer & Exaggeration Controls */}
      <div className="glass-hud absolute bottom-3 left-3 z-10 flex flex-wrap items-center gap-2 rounded-md px-3 py-2 text-[11px] text-[var(--text-primary)]">
        <label className="flex items-center gap-1.5">
          <Layers className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
          <span className="text-[var(--text-secondary)]">Drape Surface:</span>
          <select
            aria-label="3D terrain surface texture"
            value={activeOverlayId}
            onChange={(e) => onChangeOverlayId(e.target.value)}
            className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2 py-0.5 text-[11px] text-[var(--text-primary)]"
          >
            {drapeChoices.map((l) => (
              <option key={l.layer_id} value={l.layer_id}>
                {l.title}
              </option>
            ))}
          </select>
        </label>

        <label className="flex items-center gap-1.5 font-mono-tech text-[10px]">
          <span className="text-[var(--text-secondary)]">Visual Exag:</span>
          <input
            type="range"
            aria-label="DEM vertical exaggeration"
            min={1}
            max={5}
            step={0.5}
            value={verticalExaggeration}
            onChange={(e) => onChangeExaggeration(Number(e.target.value))}
            className="w-20 accent-[var(--accent-primary)]"
          />
          <span>{verticalExaggeration.toFixed(1)}x</span>
        </label>

        <span
          className="inline-flex items-center gap-1 font-mono-tech text-[10px] text-[#f2d27f]"
          title="Coarse 2.0 m/px DEM resolves broad terrain macro-slope only"
        >
          <ShieldAlert className="h-3 w-3" />
          {isApproxActive
            ? "Approx Intensity Relief [0..14 rel-units] • Not Measured Elevation"
            : `Elev [${elevRange[0].toFixed(0)}..${elevRange[1].toFixed(0)} m] • Max Slope ${terrainMeta?.max_slope_deg?.toFixed(1) ?? "?"} deg`}
        </span>
      </div>
    </div>
  );
}
