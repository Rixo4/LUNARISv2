"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, Compass, Layers, Mountain, ShieldAlert, Sun } from "lucide-react";
import { lunarisApi } from "@/lib/api/client";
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
}

const SKY_VERT_SRC = `
attribute vec2 aQuad;
varying vec2 vNdc;
void main() {
  vNdc = aQuad;
  gl_Position = vec4(aQuad, 0.9999, 1.0);
}
`;

const SKY_FRAG_SRC = `
precision mediump float;
uniform vec3 uCamFwd;
uniform vec3 uCamRight;
uniform vec3 uCamUp;
uniform float uAspect;
uniform float uTanHalfFov;
varying vec2 vNdc;
void main() {
  vec3 dir = normalize(uCamFwd + uCamRight * (vNdc.x * uAspect * uTanHalfFov) + uCamUp * (vNdc.y * uTanHalfFov));
  vec3 deepSpace = vec3(0.015, 0.022, 0.042);
  vec3 galNormal = normalize(vec3(0.42, 0.78, -0.46));
  float galDist = dot(dir, galNormal);
  float band = exp(-galDist * galDist * 26.0);
  float dust = 0.68 + 0.32 * sin(dir.x * 7.5 + dir.z * 5.2) * cos(dir.y * 6.1 - dir.x * 3.8);
  float core = 0.5 + 0.5 * max(0.0, dot(dir, normalize(vec3(-0.65, 0.38, 0.65))));
  vec3 milkyWay = vec3(0.055, 0.078, 0.135) * band * dust * (0.55 + 0.45 * core);
  gl_FragColor = vec4(deepSpace + milkyWay, 1.0);
}
`;

const STAR_VERT_SRC = `
attribute vec3 aStarPos;
attribute float aStarSize;
attribute vec4 aStarColor;
uniform mat4 uSkyMvp;
varying vec4 vColor;
void main() {
  gl_Position = uSkyMvp * vec4(aStarPos, 1.0);
  gl_PointSize = aStarSize;
  vColor = aStarColor;
}
`;

const STAR_FRAG_SRC = `
precision mediump float;
varying vec4 vColor;
void main() {
  float d = length(gl_PointCoord - vec2(0.5));
  if (d > 0.5) discard;
  float glow = smoothstep(0.5, 0.06, d);
  gl_FragColor = vec4(vColor.rgb, vColor.a * glow);
}
`;

const VERT_SRC = `
attribute vec3 aPos;
attribute vec3 aNorm;
attribute vec2 aUv;
uniform mat4 uMvp;
uniform float uExag;
uniform mediump float uSkirtMode;
varying vec2 vUv;
varying vec3 vNorm;
varying vec3 vWorldPos;
varying float vSkirtShade;
void main() {
  float yVal = aPos.y * uExag;
  if (uSkirtMode > 0.5 && aUv.y < -0.5) {
    yVal = aPos.y * uExag - 0.085;
  }
  vec3 pos = vec3(aPos.x, yVal, aPos.z);
  gl_Position = uMvp * vec4(pos, 1.0);
  vUv = aUv;
  vNorm = normalize(vec3(aNorm.x, aNorm.y / max(0.2, uExag), aNorm.z));
  vWorldPos = pos;
  vSkirtShade = aUv.y < -0.5 ? 0.0 : 1.0;
}
`;

const FRAG_SRC = `
precision mediump float;
uniform sampler2D uTex;
uniform float uUseTex;
uniform float uUseFlatColor;
uniform vec4 uFlatColor;
uniform float uSkirtMode;
uniform vec3 uLightDir;
uniform vec3 uEyePos;
uniform vec2 uTexelSize;
varying vec2 vUv;
varying vec3 vNorm;
varying vec3 vWorldPos;
varying float vSkirtShade;
void main() {
  if (uUseFlatColor > 0.5) {
    gl_FragColor = uFlatColor;
    return;
  }
  if (uSkirtMode > 0.5) {
    vec3 topCol = vec3(0.082, 0.106, 0.149);
    vec3 botCol = vec3(0.024, 0.033, 0.055);
    float sideLight = 0.72 + 0.28 * max(dot(normalize(vNorm), normalize(uLightDir)), 0.0);
    gl_FragColor = vec4(mix(botCol, topCol, vSkirtShade) * sideLight, 1.0);
    return;
  }
  vec3 base = vec3(0.45, 0.49, 0.55);
  if (uUseTex > 0.5) {
    vec3 c0 = texture2D(uTex, vUv).rgb;
    vec3 cx1 = texture2D(uTex, vUv + vec2(uTexelSize.x, 0.0)).rgb;
    vec3 cx2 = texture2D(uTex, vUv - vec2(uTexelSize.x, 0.0)).rgb;
    vec3 cy1 = texture2D(uTex, vUv + vec2(0.0, uTexelSize.y)).rgb;
    vec3 cy2 = texture2D(uTex, vUv - vec2(0.0, uTexelSize.y)).rgb;
    vec3 blur = 0.25 * (cx1 + cx2 + cy1 + cy2);
    base = clamp(c0 + (c0 - blur) * 0.28, 0.0, 1.0);
  }
  vec3 n = normalize(vNorm);
  vec3 l = normalize(uLightDir);
  vec3 v = normalize(uEyePos - vWorldPos);
  float ndotl = max(dot(n, l), 0.0);
  float ndotv = max(dot(n, v), 0.06);
  float lommel = clamp((2.0 * ndotl) / max(ndotl + ndotv, 0.16), 0.0, 1.25);
  float diffuse = 0.55 * ndotl + 0.45 * lommel;
  float rim = pow(1.0 - clamp(dot(n, v), 0.0, 1.0), 3.0) * 0.07;
  vec3 sunColor = vec3(1.03, 1.00, 0.96);
  vec3 ambient = vec3(0.22, 0.25, 0.30);
  vec3 lit = base * (ambient + sunColor * diffuse * 0.95) + vec3(0.45, 0.65, 0.88) * rim;
  lit = pow(clamp(lit, 0.0, 1.0), vec3(0.94));
  gl_FragColor = vec4(lit, 1.0);
}
`;

function buildStarfieldData(count = 950): Float32Array {
  const out = new Float32Array(count * 8);
  let seed = 133791;
  const rand = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 4294967296;
  };
  for (let i = 0; i < count; i++) {
    const u = rand() * 2.0 - 1.0;
    const phi = rand() * Math.PI * 2.0;
    const rHoriz = Math.sqrt(Math.max(0, 1.0 - u * u));
    const R = 18.0;
    const x = R * rHoriz * Math.cos(phi);
    const y = R * u;
    const z = R * rHoriz * Math.sin(phi);
    const mag = rand();
    const size = 1.0 + Math.pow(mag, 2.2) * 1.8;
    const alpha = 0.24 + Math.pow(mag, 1.4) * 0.62;
    const tint = rand();
    const cr = tint < 0.25 ? 1.0 : tint < 0.65 ? 0.92 : 0.78;
    const cg = tint < 0.25 ? 0.94 : tint < 0.65 ? 0.95 : 0.88;
    const cb = tint < 0.25 ? 0.84 : 1.0;
    const b = i * 8;
    out[b + 0] = x;
    out[b + 1] = y;
    out[b + 2] = z;
    out[b + 3] = size;
    out[b + 4] = cr;
    out[b + 5] = cg;
    out[b + 6] = cb;
    out[b + 7] = alpha;
  }
  return out;
}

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

function sampleElevationNormalized(
  grid: Array<Array<number | null>>,
  emin: number,
  emax: number,
  u: number,
  v: number,
  spanM: number
): number {
  const rows = grid.length;
  const cols = grid[0]?.length ?? 0;
  if (rows === 0 || cols === 0) return 0;
  const rFloat = Math.max(0, Math.min(rows - 1, v * (rows - 1)));
  const cFloat = Math.max(0, Math.min(cols - 1, u * (cols - 1)));
  const r0 = Math.floor(rFloat);
  const c0 = Math.floor(cFloat);
  const r1 = Math.min(rows - 1, r0 + 1);
  const c1 = Math.min(cols - 1, c0 + 1);
  const dr = rFloat - r0;
  const dc = cFloat - c0;
  const mid = 0.5 * (emin + emax);
  const vals = [grid[r0][c0], grid[r0][c1], grid[r1][c0], grid[r1][c1]].map((val) =>
    val !== null && val !== undefined && Number.isFinite(val) ? val : mid
  );
  const top = vals[0] * (1 - dc) + vals[1] * dc;
  const bot = vals[2] * (1 - dc) + vals[3] * dc;
  const elevM = top * (1 - dr) + bot * dr;
  return ((elevM - mid) / Math.max(1.0, spanM)) * 2.0;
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
}: LunarTerrain3DViewerProps) {
  const glCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const fallbackCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [webglFailed, setWebglFailed] = useState(false);
  const [renderFrameMs, setRenderFrameMs] = useState<number | null>(null);
  const [textureReadyTick, setTextureReadyTick] = useState(0);

  // Orbit & pan camera parameters cleanly decoupled from React high-freq re-renders via target/render refs
  const targetCamRef = useRef({ yawDeg: -38, pitchDeg: 34, dist: 2.35, panX: 0, panZ: 0 });
  const camRef = useRef({ yawDeg: -38, pitchDeg: 34, dist: 2.35, panX: 0, panZ: 0 });
  const scheduleDrawRef = useRef<() => void>(() => {});
  const compassRingRef = useRef<HTMLDivElement | null>(null);
  const [sunAzimuthDeg, setSunAzimuthDeg] = useState(45);
  const [showCutaway, setShowCutaway] = useState(true);
  const renderParamsRef = useRef({
    verticalExaggeration,
    sunAzimuthDeg: 45,
    showCutaway: true,
    selectedBoulderId,
    hoveredBoulderId,
    boulderLineSegments: [] as Array<{ boulderId: string; coords: Float32Array; center: [number, number, number] }>,
    missionLineSegments: {
      landingCoords: null as Float32Array | null,
      roverCoords: null as Float32Array | null,
      contourCoords: null as Float32Array | null,
    } as {
      landingCoords: Float32Array | null;
      roverCoords: Float32Array | null;
      contourCoords?: Float32Array | null;
    },
  });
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

  // Sync camera preset triggers smoothly via targetCamRef
  useEffect(() => {
    if (!cameraCommand) return;
    if (cameraCommand.kind === "reset" || cameraCommand.kind === "fit_analysis" || cameraCommand.kind === "fly_apollo17") {
      targetCamRef.current = { yawDeg: -38, pitchDeg: 34, dist: 2.35, panX: 0, panZ: 0 };
    } else if (cameraCommand.kind === "top_down") {
      targetCamRef.current = { yawDeg: 0, pitchDeg: 84, dist: 2.0, panX: 0, panZ: 0 };
    } else if (cameraCommand.kind === "zoom_in") {
      targetCamRef.current = { ...targetCamRef.current, dist: Math.max(0.75, targetCamRef.current.dist * 0.82) };
    } else if (cameraCommand.kind === "zoom_out") {
      targetCamRef.current = { ...targetCamRef.current, dist: Math.min(5.2, targetCamRef.current.dist * 1.2) };
    }
    scheduleDrawRef.current();
  }, [cameraCommand]);

  const activeLayerDesc = useMemo(
    () => layers.find((l) => l.layer_id === activeOverlayId) ?? layers.find((l) => l.layer_id === "orthomosaic"),
    [layers, activeOverlayId]
  );

  // Preload draped surface raster texture from registered backend layer preview (2048px for sharp close-up inspection)
  useEffect(() => {
    if (!analysisId || !activeLayerDesc) return;
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      overlayImgRef.current = img;
      setTextureReadyTick((t) => t + 1);
    };
    img.src = lunarisApi.buildLayerPreviewUrl(analysisId, activeLayerDesc.layer_id, {
      version: activeLayerDesc.artifact_version,
      opacity: 1.0,
      maxDim: 2048,
    });
  }, [analysisId, activeLayerDesc]);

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
    // Build clean perimeter cutaway skirt from boundary DEM elevations down to base slab (no DEM modification)
    const minElevWorld = ((elevRange[0] - mid) / spanM) * 2.0;
    const perimCols = cols - 1;
    const perimRows = rows - 1;
    const totalEdgeSegs = (perimCols + perimRows) * 2;
    const skirtVerts = new Float32Array(totalEdgeSegs * 4 * 8);
    const skirtIndices = new Uint32Array(totalEdgeSegs * 6);
    const skirtRim = new Float32Array(totalEdgeSegs * 6);
    let svPtr = 0;
    let siPtr = 0;
    let srPtr = 0;
    let vCount = 0;

    const pushSkirtSeg = (
      x0: number,
      y0: number,
      z0: number,
      x1: number,
      y1: number,
      z1: number,
      nx: number,
      nz: number
    ) => {
      const topVerts: Array<[number, number, number, number]> = [
        [x0, y0, z0, 0.0],
        [x1, y1, z1, 0.0],
        [x0, minElevWorld, z0, -1.0],
        [x1, minElevWorld, z1, -1.0],
      ];
      for (const [vx, vy, vz, flag] of topVerts) {
        skirtVerts[svPtr++] = vx;
        skirtVerts[svPtr++] = vy;
        skirtVerts[svPtr++] = vz;
        skirtVerts[svPtr++] = nx;
        skirtVerts[svPtr++] = 0.0;
        skirtVerts[svPtr++] = nz;
        skirtVerts[svPtr++] = 0.0;
        skirtVerts[svPtr++] = flag;
      }
      skirtIndices[siPtr++] = vCount + 0;
      skirtIndices[siPtr++] = vCount + 2;
      skirtIndices[siPtr++] = vCount + 1;
      skirtIndices[siPtr++] = vCount + 1;
      skirtIndices[siPtr++] = vCount + 2;
      skirtIndices[siPtr++] = vCount + 3;
      vCount += 4;

      skirtRim[srPtr++] = x0;
      skirtRim[srPtr++] = minElevWorld;
      skirtRim[srPtr++] = z0;
      skirtRim[srPtr++] = x1;
      skirtRim[srPtr++] = minElevWorld;
      skirtRim[srPtr++] = z1;
    };

    const getWorld = (r: number, c: number): [number, number, number] => {
      const b = (r * cols + c) * 8;
      return [vertexData[b], vertexData[b + 1], vertexData[b + 2]];
    };

    for (let c = 0; c < perimCols; c++) {
      const [x0, y0, z0] = getWorld(0, c);
      const [x1, y1, z1] = getWorld(0, c + 1);
      pushSkirtSeg(x0, y0, z0, x1, y1, z1, 0, -1);
    }
    for (let r = 0; r < perimRows; r++) {
      const [x0, y0, z0] = getWorld(r, cols - 1);
      const [x1, y1, z1] = getWorld(r + 1, cols - 1);
      pushSkirtSeg(x0, y0, z0, x1, y1, z1, 1, 0);
    }
    for (let c = perimCols; c > 0; c--) {
      const [x0, y0, z0] = getWorld(rows - 1, c);
      const [x1, y1, z1] = getWorld(rows - 1, c - 1);
      pushSkirtSeg(x0, y0, z0, x1, y1, z1, 0, 1);
    }
    for (let r = perimRows; r > 0; r--) {
      const [x0, y0, z0] = getWorld(r, 0);
      const [x1, y1, z1] = getWorld(r - 1, 0);
      pushSkirtSeg(x0, y0, z0, x1, y1, z1, -1, 0);
    }

    return { vertexData, indices, rows, cols, skirtVerts, skirtIndices, skirtRim };
  }, [elevationGrid, elevRange, spanM]);

  const boulderLineSegments = useMemo(() => {
    if (!elevationGrid || !showPolygons) return [];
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
        const y0 = sampleElevationNormalized(elevationGrid, elevRange[0], elevRange[1], u0, v0, spanM) + 0.0025;
        const y1 = sampleElevationNormalized(elevationGrid, elevRange[0], elevRange[1], u1, v1, spanM) + 0.0025;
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
    if (!elevationGrid) return { landingCoords: null as Float32Array | null, roverCoords: null as Float32Array | null };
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
          arr[ptr++] = sampleElevationNormalized(elevationGrid, elevRange[0], elevRange[1], u0, v0, spanM) + 0.005;
          arr[ptr++] = (v0 - 0.5) * 2.0;
          arr[ptr++] = (u1 - 0.5) * 2.0;
          arr[ptr++] = sampleElevationNormalized(elevationGrid, elevRange[0], elevRange[1], u1, v1, spanM) + 0.005;
          arr[ptr++] = (v1 - 0.5) * 2.0;
        }
        landingCoords = arr;
      }
    }

    let roverCoords: Float32Array | null = null;
    const rPts = roverResult?.waypoints_lon_lat_deg;
    if (rPts && rPts.length >= 2) {
      const arr = new Float32Array((rPts.length - 1) * 6);
      let ptr = 0;
      for (let i = 0; i < rPts.length - 1; i++) {
        const u0 = (rPts[i][0] - west) / dLon;
        const v0 = (north - rPts[i][1]) / dLat;
        const u1 = (rPts[i + 1][0] - west) / dLon;
        const v1 = (north - rPts[i + 1][1]) / dLat;
        arr[ptr++] = (u0 - 0.5) * 2.0;
        arr[ptr++] = sampleElevationNormalized(elevationGrid, elevRange[0], elevRange[1], u0, v0, spanM) + 0.006;
        arr[ptr++] = (v0 - 0.5) * 2.0;
        arr[ptr++] = (u1 - 0.5) * 2.0;
        arr[ptr++] = sampleElevationNormalized(elevationGrid, elevRange[0], elevRange[1], u1, v1, spanM) + 0.006;
        arr[ptr++] = (v1 - 0.5) * 2.0;
      }
      roverCoords = arr;
    }

    let contourCoords: Float32Array | null = null;
    if (simulationResult) {
      const sCands =
        simulationResult.candidates.length > 0
          ? simulationResult.candidates
          : simulationResult.exploratory_candidates;
      const activeS = sCands.find((c) => c.candidate_id === selectedSimCandidateId) ?? sCands[0];
      const c95 = activeS?.dispersion_contours?.find((d) => d.contour_id === "95_percent");
      if (c95?.ring_px && c95.ring_px.length >= 3) {
        const wPx = activeLayerDesc?.width_px ?? 840;
        const hPx = activeLayerDesc?.height_px ?? 840;
        const arr = new Float32Array((c95.ring_px.length - 1) * 6);
        let ptr = 0;
        for (let i = 0; i < c95.ring_px.length - 1; i++) {
          const u0 = c95.ring_px[i][0] / Math.max(1, wPx);
          const v0 = c95.ring_px[i][1] / Math.max(1, hPx);
          const u1 = c95.ring_px[i + 1][0] / Math.max(1, wPx);
          const v1 = c95.ring_px[i + 1][1] / Math.max(1, hPx);
          arr[ptr++] = (u0 - 0.5) * 2.0;
          arr[ptr++] = sampleElevationNormalized(elevationGrid, elevRange[0], elevRange[1], u0, v0, spanM) + 0.0055;
          arr[ptr++] = (v0 - 0.5) * 2.0;
          arr[ptr++] = (u1 - 0.5) * 2.0;
          arr[ptr++] = sampleElevationNormalized(elevationGrid, elevRange[0], elevRange[1], u1, v1, spanM) + 0.0055;
          arr[ptr++] = (v1 - 0.5) * 2.0;
        }
        contourCoords = arr;
      }
    }

    return { landingCoords, roverCoords, contourCoords };
  }, [elevationGrid, boundsLonLat, elevRange, spanM, landingResult, selectedCandidateId, roverResult, simulationResult, selectedSimCandidateId, activeLayerDesc]);

  const useFallback = force2DFallback || webglFailed;

  // Keep lightweight render parameters synced without tearing down WebGL buffers
  renderParamsRef.current = {
    verticalExaggeration,
    sunAzimuthDeg,
    showCutaway,
    selectedBoulderId,
    hoveredBoulderId,
    boulderLineSegments,
    missionLineSegments,
  };

  useEffect(() => {
    scheduleDrawRef.current();
  }, [
    verticalExaggeration,
    sunAzimuthDeg,
    showCutaway,
    selectedBoulderId,
    hoveredBoulderId,
    boulderLineSegments,
    missionLineSegments,
  ]);

  // Persistent WebGL terrain + starfield + smooth damped animation loop
  useEffect(() => {
    if (useFallback || !meshBuffers) return;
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
    const anisoExt =
      gl.getExtension("EXT_texture_filter_anisotropic") ||
      gl.getExtension("WEBKIT_EXT_texture_filter_anisotropic");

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
    const linkProg = (vsSrc: string, fsSrc: string) => {
      const v = compile(gl.VERTEX_SHADER, vsSrc);
      const f = compile(gl.FRAGMENT_SHADER, fsSrc);
      const p = gl.createProgram();
      if (!v || !f || !p) return null;
      gl.attachShader(p, v);
      gl.attachShader(p, f);
      gl.linkProgram(p);
      if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
        gl.deleteProgram(p);
        return null;
      }
      return { prog: p, vs: v, fs: f };
    };

    const terrainSh = linkProg(VERT_SRC, FRAG_SRC);
    const skySh = linkProg(SKY_VERT_SRC, SKY_FRAG_SRC);
    const starSh = linkProg(STAR_VERT_SRC, STAR_FRAG_SRC);
    if (!terrainSh || !skySh || !starSh) {
      setWebglFailed(true);
      return;
    }

    const vbo = gl.createBuffer();
    const ibo = gl.createBuffer();
    const skirtVbo = gl.createBuffer();
    const skirtIbo = gl.createBuffer();
    const lineVbo = gl.createBuffer();
    const skyVbo = gl.createBuffer();
    const starVbo = gl.createBuffer();
    const tex = gl.createTexture();

    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.bufferData(gl.ARRAY_BUFFER, meshBuffers.vertexData, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, meshBuffers.indices, gl.STATIC_DRAW);

    gl.bindBuffer(gl.ARRAY_BUFFER, skirtVbo);
    gl.bufferData(gl.ARRAY_BUFFER, meshBuffers.skirtVerts, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, skirtIbo);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, meshBuffers.skirtIndices, gl.STATIC_DRAW);

    gl.bindBuffer(gl.ARRAY_BUFFER, skyVbo);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);

    const starData = buildStarfieldData(950);
    gl.bindBuffer(gl.ARRAY_BUFFER, starVbo);
    gl.bufferData(gl.ARRAY_BUFFER, starData, gl.STATIC_DRAW);

    let texW = 1024;
    let texH = 1024;
    const hasTex = Boolean(overlayImgRef.current && overlayImgRef.current.complete && overlayImgRef.current.naturalWidth > 0);
    if (hasTex && overlayImgRef.current) {
      texW = overlayImgRef.current.naturalWidth || 1024;
      texH = overlayImgRef.current.naturalHeight || 1024;
      const isPot = (texW & (texW - 1)) === 0 && (texH & (texH - 1)) === 0;
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, overlayImgRef.current);
      if (isPot) {
        gl.generateMipmap(gl.TEXTURE_2D);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      } else {
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      }
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      if (anisoExt) {
        const maxAniso = gl.getParameter(anisoExt.MAX_TEXTURE_MAX_ANISOTROPY_EXT) || 4;
        gl.texParameterf(gl.TEXTURE_2D, anisoExt.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(8, maxAniso));
      }
    }

    let rafId = 0;
    let disposed = false;
    const prefersReduced =
      typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const drawScene = () => {
      if (disposed) return;
      const t0 = performance.now();
      const cw = container.clientWidth || 800;
      const ch = container.clientHeight || 600;
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      if (canvas.width !== Math.round(cw * dpr) || canvas.height !== Math.round(ch * dpr)) {
        canvas.width = Math.round(cw * dpr);
        canvas.height = Math.round(ch * dpr);
      }
      gl.viewport(0, 0, canvas.width, canvas.height);

      const cur = camRef.current;
      const tgt = targetCamRef.current;
      const alpha = prefersReduced ? 1.0 : 0.24;
      const dYaw = tgt.yawDeg - cur.yawDeg;
      const dPitch = tgt.pitchDeg - cur.pitchDeg;
      const dDist = tgt.dist - cur.dist;
      const dPx = tgt.panX - cur.panX;
      const dPz = tgt.panZ - cur.panZ;
      const stillMoving =
        Math.abs(dYaw) > 0.03 ||
        Math.abs(dPitch) > 0.03 ||
        Math.abs(dDist) > 0.001 ||
        Math.abs(dPx) > 0.001 ||
        Math.abs(dPz) > 0.001;

      if (stillMoving && alpha < 1.0) {
        cur.yawDeg += dYaw * alpha;
        cur.pitchDeg += dPitch * alpha;
        cur.dist += dDist * alpha;
        cur.panX += dPx * alpha;
        cur.panZ += dPz * alpha;
      } else {
        camRef.current = { ...tgt };
      }

      if (compassRingRef.current) {
        compassRingRef.current.style.transform = `rotate(${(-camRef.current.yawDeg).toFixed(1)}deg)`;
      }

      const { yawDeg, pitchDeg, dist, panX, panZ } = camRef.current;
      const yaw = (yawDeg * Math.PI) / 180;
      const pitch = (pitchDeg * Math.PI) / 180;
      const eye: [number, number, number] = [
        panX + dist * Math.cos(pitch) * Math.sin(yaw),
        dist * Math.sin(pitch),
        panZ + dist * Math.cos(pitch) * Math.cos(yaw),
      ];
      const skyEye: [number, number, number] = [
        Math.cos(pitch) * Math.sin(yaw),
        Math.sin(pitch),
        Math.cos(pitch) * Math.cos(yaw),
      ];
      const aspect = cw / Math.max(1, ch);
      const fovRad = (45 * Math.PI) / 180;
      const proj = mat4Perspective(fovRad, aspect, 0.05, 40);
      const view = mat4LookAt(eye, [panX, 0, panZ]);
      const skyView = mat4LookAt(skyEye, [0, 0, 0]);
      const mvp = mat4Multiply(proj, view);
      const skyMvp = mat4Multiply(proj, skyView);
      lastMvpRef.current = mvp;

      // 1. Space background (Milky Way band + deep space)
      gl.disable(gl.DEPTH_TEST);
      gl.depthMask(false);
      gl.useProgram(skySh.prog);
      const fx = -skyEye[0];
      const fy = -skyEye[1];
      const fz = -skyEye[2];
      const rx = fz;
      const ry = 0;
      const rz = -fx;
      const rl = Math.hypot(rx, rz) || 1;
      const rVec: [number, number, number] = [rx / rl, ry, rz / rl];
      const uVec: [number, number, number] = [
        rVec[1] * fz - rVec[2] * fy,
        rVec[2] * fx - rVec[0] * fz,
        rVec[0] * fy - rVec[1] * fx,
      ];
      gl.uniform3f(gl.getUniformLocation(skySh.prog, "uCamFwd"), fx, fy, fz);
      gl.uniform3f(gl.getUniformLocation(skySh.prog, "uCamRight"), rVec[0], rVec[1], rVec[2]);
      gl.uniform3f(gl.getUniformLocation(skySh.prog, "uCamUp"), uVec[0], uVec[1], uVec[2]);
      gl.uniform1f(gl.getUniformLocation(skySh.prog, "uAspect"), aspect);
      gl.uniform1f(gl.getUniformLocation(skySh.prog, "uTanHalfFov"), Math.tan(fovRad * 0.5));
      gl.bindBuffer(gl.ARRAY_BUFFER, skyVbo);
      const aQuad = gl.getAttribLocation(skySh.prog, "aQuad");
      gl.enableVertexAttribArray(aQuad);
      gl.vertexAttribPointer(aQuad, 2, gl.FLOAT, false, 0, 0);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.disableVertexAttribArray(aQuad);

      // 2. Subtle starfield
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      gl.useProgram(starSh.prog);
      gl.uniformMatrix4fv(gl.getUniformLocation(starSh.prog, "uSkyMvp"), false, skyMvp);
      gl.bindBuffer(gl.ARRAY_BUFFER, starVbo);
      const aStarPos = gl.getAttribLocation(starSh.prog, "aStarPos");
      const aStarSize = gl.getAttribLocation(starSh.prog, "aStarSize");
      const aStarColor = gl.getAttribLocation(starSh.prog, "aStarColor");
      gl.enableVertexAttribArray(aStarPos);
      gl.vertexAttribPointer(aStarPos, 3, gl.FLOAT, false, 8 * 4, 0);
      gl.enableVertexAttribArray(aStarSize);
      gl.vertexAttribPointer(aStarSize, 1, gl.FLOAT, false, 8 * 4, 3 * 4);
      gl.enableVertexAttribArray(aStarColor);
      gl.vertexAttribPointer(aStarColor, 4, gl.FLOAT, false, 8 * 4, 4 * 4);
      gl.drawArrays(gl.POINTS, 0, 950);
      gl.disableVertexAttribArray(aStarPos);
      gl.disableVertexAttribArray(aStarSize);
      gl.disableVertexAttribArray(aStarColor);
      gl.disable(gl.BLEND);

      // 3. Terrain mesh & cutaway
      gl.depthMask(true);
      gl.enable(gl.DEPTH_TEST);
      gl.clear(gl.DEPTH_BUFFER_BIT);

      const rp = renderParamsRef.current;
      const sunAz = (rp.sunAzimuthDeg * Math.PI) / 180;
      const sunEl = (38 * Math.PI) / 180;
      const lx = Math.cos(sunEl) * Math.sin(sunAz);
      const ly = Math.sin(sunEl);
      const lz = Math.cos(sunEl) * Math.cos(sunAz);

      gl.useProgram(terrainSh.prog);
      const uMvp = gl.getUniformLocation(terrainSh.prog, "uMvp");
      const uExag = gl.getUniformLocation(terrainSh.prog, "uExag");
      const uUseTex = gl.getUniformLocation(terrainSh.prog, "uUseTex");
      const uUseFlatColor = gl.getUniformLocation(terrainSh.prog, "uUseFlatColor");
      const uFlatColor = gl.getUniformLocation(terrainSh.prog, "uFlatColor");
      const uSkirtMode = gl.getUniformLocation(terrainSh.prog, "uSkirtMode");
      const uLightDir = gl.getUniformLocation(terrainSh.prog, "uLightDir");
      const uEyePos = gl.getUniformLocation(terrainSh.prog, "uEyePos");
      const uTexelSize = gl.getUniformLocation(terrainSh.prog, "uTexelSize");

      gl.uniformMatrix4fv(uMvp, false, mvp);
      gl.uniform1f(uExag, rp.verticalExaggeration);
      gl.uniform1f(uUseTex, hasTex ? 1.0 : 0.0);
      gl.uniform1f(uUseFlatColor, 0.0);
      gl.uniform1f(uSkirtMode, 0.0);
      gl.uniform3f(uLightDir, lx, ly, lz);
      gl.uniform3f(uEyePos, eye[0], eye[1], eye[2]);
      gl.uniform2f(uTexelSize, 1.0 / texW, 1.0 / texH);

      gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo);
      const strideBytes = 8 * 4;
      const aPos = gl.getAttribLocation(terrainSh.prog, "aPos");
      const aNorm = gl.getAttribLocation(terrainSh.prog, "aNorm");
      const aUv = gl.getAttribLocation(terrainSh.prog, "aUv");
      gl.enableVertexAttribArray(aPos);
      gl.vertexAttribPointer(aPos, 3, gl.FLOAT, false, strideBytes, 0);
      gl.enableVertexAttribArray(aNorm);
      gl.vertexAttribPointer(aNorm, 3, gl.FLOAT, false, strideBytes, 3 * 4);
      gl.enableVertexAttribArray(aUv);
      gl.vertexAttribPointer(aUv, 2, gl.FLOAT, false, strideBytes, 6 * 4);

      if (hasTex) {
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, tex);
      }
      gl.drawElements(gl.TRIANGLES, meshBuffers.indices.length, gl.UNSIGNED_INT, 0);

      // Optional 3D cutaway base skirt
      if (rp.showCutaway) {
        gl.uniform1f(uSkirtMode, 1.0);
        gl.bindBuffer(gl.ARRAY_BUFFER, skirtVbo);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, skirtIbo);
        gl.vertexAttribPointer(aPos, 3, gl.FLOAT, false, strideBytes, 0);
        gl.vertexAttribPointer(aNorm, 3, gl.FLOAT, false, strideBytes, 3 * 4);
        gl.vertexAttribPointer(aUv, 2, gl.FLOAT, false, strideBytes, 6 * 4);
        gl.drawElements(gl.TRIANGLES, meshBuffers.skirtIndices.length, gl.UNSIGNED_INT, 0);
        gl.uniform1f(uSkirtMode, 0.0);
      }

      // 4. Georeferenced boulder surface polygons & mission overlays
      gl.disableVertexAttribArray(aNorm);
      gl.disableVertexAttribArray(aUv);
      gl.uniform1f(uUseFlatColor, 1.0);

      if (rp.boulderLineSegments.length > 0) {
        gl.bindBuffer(gl.ARRAY_BUFFER, lineVbo);
        const screenList: Array<{ boulderId: string; sx: number; sy: number }> = [];

        for (const seg of rp.boulderLineSegments) {
          const isSel = seg.boulderId === rp.selectedBoulderId;
          const isHov = seg.boulderId === rp.hoveredBoulderId;
          if (isSel) gl.uniform4f(uFlatColor, 0.259, 0.851, 0.961, 1.0);
          else if (isHov) gl.uniform4f(uFlatColor, 1.0, 1.0, 1.0, 1.0);
          else gl.uniform4f(uFlatColor, 0.949, 0.824, 0.498, 0.92);

          gl.bufferData(gl.ARRAY_BUFFER, seg.coords, gl.DYNAMIC_DRAW);
          gl.vertexAttribPointer(aPos, 3, gl.FLOAT, false, 0, 0);
          gl.drawArrays(gl.LINES, 0, seg.coords.length / 3);

          const sc = projectPoint(mvp, seg.center[0], seg.center[1] * rp.verticalExaggeration, seg.center[2], cw, ch);
          if (sc) screenList.push({ boulderId: seg.boulderId, sx: sc[0], sy: sc[1] });
        }
        boulderScreenPtsRef.current = screenList;
      }

      const ml = rp.missionLineSegments;
      if (ml.landingCoords || ml.roverCoords || ml.contourCoords) {
        gl.bindBuffer(gl.ARRAY_BUFFER, lineVbo);
        if (ml.landingCoords) {
          gl.uniform4f(uFlatColor, 0.914, 0.769, 0.416, 1.0);
          gl.bufferData(gl.ARRAY_BUFFER, ml.landingCoords, gl.DYNAMIC_DRAW);
          gl.vertexAttribPointer(aPos, 3, gl.FLOAT, false, 0, 0);
          gl.drawArrays(gl.LINES, 0, ml.landingCoords.length / 3);
        }
        if (ml.contourCoords) {
          gl.uniform4f(uFlatColor, 0.259, 0.851, 0.961, 1.0);
          gl.bufferData(gl.ARRAY_BUFFER, ml.contourCoords, gl.DYNAMIC_DRAW);
          gl.vertexAttribPointer(aPos, 3, gl.FLOAT, false, 0, 0);
          gl.drawArrays(gl.LINES, 0, ml.contourCoords.length / 3);
        }
        if (ml.roverCoords) {
          gl.uniform4f(uFlatColor, 0.353, 0.831, 0.769, 1.0);
          gl.bufferData(gl.ARRAY_BUFFER, ml.roverCoords, gl.DYNAMIC_DRAW);
          gl.vertexAttribPointer(aPos, 3, gl.FLOAT, false, 0, 0);
          gl.drawArrays(gl.LINES, 0, ml.roverCoords.length / 3);
        }
      }

      setRenderFrameMs(Math.round((performance.now() - t0) * 10) / 10);
      if (stillMoving && alpha < 1.0) {
        rafId = requestAnimationFrame(drawScene);
      } else {
        rafId = 0;
      }
    };

    const scheduleFrame = () => {
      if (disposed || rafId !== 0) return;
      rafId = requestAnimationFrame(drawScene);
    };
    scheduleDrawRef.current = scheduleFrame;
    drawScene();

    const ro = new ResizeObserver(() => scheduleFrame());
    ro.observe(container);

    return () => {
      disposed = true;
      if (rafId) cancelAnimationFrame(rafId);
      scheduleDrawRef.current = () => {};
      ro.disconnect();
      gl.deleteTexture(tex);
      gl.deleteBuffer(vbo);
      gl.deleteBuffer(ibo);
      gl.deleteBuffer(skirtVbo);
      gl.deleteBuffer(skirtIbo);
      gl.deleteBuffer(lineVbo);
      gl.deleteBuffer(skyVbo);
      gl.deleteBuffer(starVbo);
      for (const sh of [terrainSh, skySh, starSh]) {
        gl.deleteProgram(sh.prog);
        gl.deleteShader(sh.vs);
        gl.deleteShader(sh.fs);
      }
    };
  }, [useFallback, meshBuffers, textureReadyTick]);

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
  }, [useFallback, elevationGrid, elevRange, boundsLonLat, boulders, selectedBoulderId, showPolygons, textureReadyTick]);

  const handleViewportClick = (clientX: number, clientY: number) => {
    const container = containerRef.current;
    if (!container) return;
    const rect = container.getBoundingClientRect();
    const sx = clientX - rect.left;
    const sy = clientY - rect.top;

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

    // 2. Otherwise inspect central or approximate region cell on terrain
    const [west, south, east, north] = boundsLonLat;
    const fx = Math.max(0, Math.min(1, sx / Math.max(1, rect.width)));
    const fy = Math.max(0, Math.min(1, sy / Math.max(1, rect.height)));
    const lonDeg = west + fx * (east - west);
    const latDeg = north - fy * (north - south);
    const widthPx = activeLayerDesc?.width_px ?? 840;
    const heightPx = activeLayerDesc?.height_px ?? 840;
    const col = Math.round(fx * (widthPx - 1));
    const row = Math.round(fy * (heightPx - 1));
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
          className="h-full w-full cursor-pointer"
          onClick={(e) => handleViewportClick(e.clientX, e.clientY)}
        />
      ) : (
        <canvas
          ref={glCanvasRef}
          data-testid="terrain-3d-webgl-canvas"
          className="h-full w-full cursor-grab active:cursor-grabbing"
          onContextMenu={(e) => e.preventDefault()}
          onMouseDown={(e) => {
            dragRef.current = {
              active: true,
              panMode: e.shiftKey || e.button === 2 || e.button === 1,
              startX: e.clientX,
              startY: e.clientY,
              yaw0: targetCamRef.current.yawDeg,
              pitch0: targetCamRef.current.pitchDeg,
              panX0: targetCamRef.current.panX,
              panZ0: targetCamRef.current.panZ,
              moved: false,
            };
          }}
          onMouseMove={(e) => {
            if (!dragRef.current.active) return;
            const dx = e.clientX - dragRef.current.startX;
            const dy = e.clientY - dragRef.current.startY;
            if (Math.hypot(dx, dy) > 4) dragRef.current.moved = true;
            if (dragRef.current.panMode) {
              const panScale = targetCamRef.current.dist * 0.0022;
              targetCamRef.current = {
                ...targetCamRef.current,
                panX: Math.max(-1.8, Math.min(1.8, dragRef.current.panX0 - dx * panScale)),
                panZ: Math.max(-1.8, Math.min(1.8, dragRef.current.panZ0 - dy * panScale)),
              };
            } else {
              targetCamRef.current = {
                ...targetCamRef.current,
                yawDeg: dragRef.current.yaw0 - dx * 0.35,
                pitchDeg: Math.max(8, Math.min(88, dragRef.current.pitch0 + dy * 0.3)),
              };
            }
            scheduleDrawRef.current();
          }}
          onMouseUp={(e) => {
            const moved = dragRef.current.moved;
            dragRef.current.active = false;
            if (!moved) {
              handleViewportClick(e.clientX, e.clientY);
            }
          }}
          onWheel={(e) => {
            e.preventDefault();
            const factor = e.deltaY < 0 ? 0.88 : 1.12;
            targetCamRef.current = {
              ...targetCamRef.current,
              dist: Math.max(0.75, Math.min(5.2, targetCamRef.current.dist * factor)),
            };
            scheduleDrawRef.current();
          }}
        />
      )}

      {/* Top-Band Non-Overlapping Terrain Honesty & Mode Controls */}
      <div className="pointer-events-none absolute inset-x-4 top-16 z-10 flex flex-wrap items-start justify-between gap-2">
        <div className="flex max-w-lg flex-col gap-1.5">
          {isApproxActive ? (
            <div className="flex items-center gap-1.5 rounded-lg border border-amber-500/60 bg-amber-950/85 px-2.5 py-1.5 text-[10px] text-amber-200 shadow-lg">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-400" />
              <span>
                <strong>APPROXIMATE 3D RELIEF:</strong> Image-derived surface estimate from current observation (NOT measured DEM elevation) • Drag: rotate • Shift/Right-drag: pan
              </span>
            </div>
          ) : (
            <div className="rounded-lg border border-[var(--border-subtle)] bg-[#080b12]/90 px-2.5 py-1.5 font-mono-tech text-[10px] text-[#edf2f7] shadow-lg">
              <span className="text-[#42d9f5]">3D DEM TERRAIN ({terrainGrid?.rows}x{terrainGrid?.cols})</span> • Native{" "}
              {terrainMeta?.native_dem_resolution_m ?? 2.0} m/px • Visual Exag {verticalExaggeration.toFixed(1)}x (NOT true
              boulder heights)
              {renderFrameMs !== null && ` • ${renderFrameMs} ms frame`}
            </div>
          )}
          {useFallback && (
            <div className="flex items-center gap-1.5 rounded-lg border border-[#e9c46a]/55 bg-[#101620]/92 px-2.5 py-1 text-[10px] text-[#f2d27f]">
              <AlertTriangle className="h-3 w-3 shrink-0" />
              <span>WebGL fallback active: showing shaded 2D DEM relief + draped overlay.</span>
            </div>
          )}
        </div>

        {/* Compact Top Terrain Mode, Exaggeration & Elevation Controls */}
        <div className="glass-hud pointer-events-auto flex flex-wrap items-center gap-2.5 rounded-lg border border-[var(--border-subtle)] bg-[#080b12]/92 px-3 py-1.5 text-[11px] text-[#edf2f7] shadow-lg">
          <label className="flex items-center gap-1.5">
            <Layers className="h-3.5 w-3.5 text-[#42d9f5]" />
            <span className="text-[#93a4b8]">Mode:</span>
            <select
              aria-label="3D terrain surface texture"
              value={activeOverlayId}
              onChange={(e) => onChangeOverlayId(e.target.value)}
              className="rounded border border-[#263344] bg-[#161e2b] px-2 py-0.5 text-[11px] text-[#edf2f7]"
            >
              {drapeChoices.map((l) => (
                <option key={l.layer_id} value={l.layer_id}>
                  {l.title}
                </option>
              ))}
            </select>
          </label>

          <label className="flex items-center gap-1.5 border-l border-[#263344] pl-2.5 font-mono-tech text-[10px]">
            <span className="text-[#93a4b8]">Exag:</span>
            <input
              type="range"
              aria-label="DEM vertical exaggeration"
              min={1}
              max={5}
              step={0.5}
              value={verticalExaggeration}
              onChange={(e) => onChangeExaggeration(Number(e.target.value))}
              className="w-20 accent-[#42d9f5]"
            />
            <span>{verticalExaggeration.toFixed(1)}x</span>
          </label>

          <label className="flex items-center gap-1.5 border-l border-[#263344] pl-2.5 font-mono-tech text-[10px]">
            <Sun className="h-3 w-3 text-[#f2d27f]" />
            <span className="text-[#93a4b8]">Sun:</span>
            <input
              type="range"
              aria-label="Solar illumination azimuth"
              min={0}
              max={360}
              step={5}
              value={sunAzimuthDeg}
              onChange={(e) => setSunAzimuthDeg(Number(e.target.value))}
              className="w-16 accent-[#f2d27f]"
            />
            <span>{sunAzimuthDeg}°</span>
          </label>

          <button
            type="button"
            aria-pressed={showCutaway}
            onClick={() => setShowCutaway((v) => !v)}
            className={`rounded border px-2 py-0.5 font-mono-tech text-[10px] transition-colors ${
              showCutaway
                ? "border-[#42d9f5]/50 bg-[#42d9f5]/15 text-[#42d9f5]"
                : "border-[#263344] bg-[#161e2b] text-[#93a4b8]"
            }`}
          >
            Cutaway
          </button>

          <span
            className="inline-flex items-center gap-1 border-l border-[#263344] pl-2.5 font-mono-tech text-[10px] text-[#f2d27f]"
            title="Coarse 2.0 m/px DEM resolves broad terrain macro-slope only"
          >
            <ShieldAlert className="h-3 w-3 shrink-0" />
            {isApproxActive
              ? "Approx Relief [0..14 rel-units]"
              : `Elev [${elevRange[0].toFixed(0)}..${elevRange[1].toFixed(0)} m] • Slope ${terrainMeta?.max_slope_deg?.toFixed(1) ?? "?"}°`}
          </span>
        </div>
      </div>

      {/* Compact 3D Orientation Compass (bottom-left above coordinate pill) */}
      <div
        aria-label="3D orientation compass"
        title="Click to reset North orientation"
        onClick={() => {
          targetCamRef.current = { ...targetCamRef.current, yawDeg: 0 };
          scheduleDrawRef.current();
        }}
        className="glass-hud absolute bottom-14 left-4 z-10 flex h-12 w-12 cursor-pointer items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[#080b12]/90 shadow-lg hover:border-[var(--accent-primary)]/60"
      >
        <div
          ref={compassRingRef}
          className="relative flex h-9 w-9 items-center justify-center transition-transform duration-75"
          style={{ transform: "rotate(38deg)" }}
        >
          <span className="absolute top-0 font-mono-tech text-[8px] font-bold text-[#42d9f5]">N</span>
          <span className="absolute right-0.5 font-mono-tech text-[7px] text-[#93a4b8]">E</span>
          <span className="absolute bottom-0 font-mono-tech text-[7px] text-[#93a4b8]">S</span>
          <span className="absolute left-0.5 font-mono-tech text-[7px] text-[#93a4b8]">W</span>
          <Compass className="h-3.5 w-3.5 text-[#edf2f7]/80" />
        </div>
      </div>
    </div>
  );
}
