import type * as CesiumNS from "cesium";
import { LUNAR_RADIUS_M } from "@/lib/lunar/coordinates";
import type { SpatialRegistrationMetadata } from "@/lib/lunar/discoveryLocalization";
import { TREK_SCIENTIFIC_LAYERS } from "@/lib/lunar/trekLayers";

export type BaseTerrainTier = "tier1_online" | "tier2_offline" | "tier3_fallback";

export const TIER1_WAC_SPEC = TREK_SCIENTIFIC_LAYERS.find((l) => l.id === "wac_mosaic")!;
export const TIER1_HILLSHADE_SPEC = TREK_SCIENTIFIC_LAYERS.find((l) => l.id === "lola_hillshade")!;

export const TIER2_ALBEDO_2K = "/landing/moon/moon_2k.webp";
export const TIER2_ALBEDO_4K = "/landing/moon/moon_4k.webp";
export const TIER2_ALBEDO_8K = "/landing/moon/moon_8k.webp";
export const TIER2_NORMAL_4K = "/landing/moon/moon_normal_4k.png";

/** Fixed lunar sun direction in Moon-fixed unit vector (upper-left illumination on near side). */
export const LUNAR_SUN_DIR_FIXED: [number, number, number] = normalize3([0.82, -0.35, 0.45]);

function normalize3(v: [number, number, number]): [number, number, number] {
  const len = Math.hypot(v[0], v[1], v[2]) || 1;
  return [v[0] / len, v[1] / len, v[2] / len];
}

/** Pick 8k on high-memory desktops with >=8192 WebGL texture support, else 4k. */
export function selectOfflineMoonAlbedoUrl(maxTextureSize: number): string {
  const devMem =
    typeof navigator !== "undefined" && "deviceMemory" in navigator
      ? Number((navigator as Navigator & { deviceMemory?: number }).deviceMemory ?? 0)
      : 0;
  if (maxTextureSize >= 8192 && devMem >= 8) {
    return TIER2_ALBEDO_8K;
  }
  return TIER2_ALBEDO_4K;
}

/**
 * Probe Tier 1 NASA Moon Trek WMTS with a strict timeout.
 * Never makes a network request if navigator.onLine is false.
 */
export async function probeTier1Online(timeoutMs = 3000): Promise<boolean> {
  if (typeof navigator !== "undefined" && navigator.onLine === false) {
    return false;
  }
  const probeUrl = TIER1_WAC_SPEC.urlTemplate
    .replace("{TileMatrix}", "0")
    .replace("{TileRow}", "0")
    .replace("{TileCol}", "0");

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const resp = await fetch(probeUrl, {
      method: "GET",
      mode: "cors",
      cache: "force-cache",
      signal: controller.signal,
    });
    return resp.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

export function formatBaseProvenance(tier: BaseTerrainTier, detailSynthesisActive: boolean): string {
  if (tier === "tier1_online") {
    return detailSynthesisActive ? "LROC WAC (online) + synthetic detail" : "LROC WAC (online)";
  }
  if (tier === "tier2_offline") {
    return detailSynthesisActive ? "Offline relief + synthetic detail" : "Offline relief (NASA SVS)";
  }
  return "Minimal fallback";
}

// ---------------------------------------------------------------------------
// CPU Luminance / Hue Sampling (base map + downsampled tile stats)
// ---------------------------------------------------------------------------

export interface BaseSampleStats {
  meanLum: number; // [0..1]
  hueRgb: [number, number, number]; // normalized tint around (1,1,1)
}

export interface TilePhotometricStats {
  meanLum: number; // [0..1] full tile mean
  stdLum: number; // [0..1] full tile std
  borderMeanLum: number; // [0..1] outer border ring mean
  borderStdLum: number; // [0..1] outer border ring std
}

let cachedBaseCanvasPromise: Promise<ImageData | null> | null = null;

function loadBase2kImageData(): Promise<ImageData | null> {
  if (typeof document === "undefined") return Promise.resolve(null);
  if (cachedBaseCanvasPromise) return cachedBaseCanvasPromise;
  cachedBaseCanvasPromise = new Promise<ImageData | null>((resolve) => {
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      try {
        const w = 512;
        const h = 256;
        const canvas = document.createElement("canvas");
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext("2d");
        if (!ctx) {
          resolve(null);
          return;
        }
        ctx.drawImage(img, 0, 0, w, h);
        resolve(ctx.getImageData(0, 0, w, h));
      } catch {
        resolve(null);
      }
    };
    img.onerror = () => resolve(null);
    img.src = TIER2_ALBEDO_2K;
  });
  return cachedBaseCanvasPromise;
}

/** Sample base albedo mean luminance & local hue tint at (lonDeg, latDeg) from bundled 2k map. */
export async function sampleBaseStatsAt(lonDeg: number, latDeg: number): Promise<BaseSampleStats> {
  const fallback: BaseSampleStats = { meanLum: 0.36, hueRgb: [1.0, 0.99, 0.97] };
  const imgData = await loadBase2kImageData();
  if (!imgData) return fallback;

  const u = ((lonDeg + 180) % 360 + 360) % 360 / 360;
  const v = Math.max(0, Math.min(1, (90 - latDeg) / 180));
  const cx = Math.floor(u * (imgData.width - 1));
  const cy = Math.floor(v * (imgData.height - 1));

  let sumR = 0;
  let sumG = 0;
  let sumB = 0;
  let n = 0;
  for (let dy = -2; dy <= 2; dy++) {
    const y = Math.max(0, Math.min(imgData.height - 1, cy + dy));
    for (let dx = -2; dx <= 2; dx++) {
      const x = (cx + dx + imgData.width) % imgData.width;
      const idx = (y * imgData.width + x) * 4;
      sumR += imgData.data[idx] / 255;
      sumG += imgData.data[idx + 1] / 255;
      sumB += imgData.data[idx + 2] / 255;
      n++;
    }
  }
  if (n === 0) return fallback;

  const r = sumR / n;
  const g = sumG / n;
  const b = sumB / n;
  const lum = Math.max(0.08, Math.min(0.85, 0.299 * r + 0.587 * g + 0.114 * b));
  const hueRgb: [number, number, number] = [
    Math.max(0.92, Math.min(1.08, r / lum)),
    Math.max(0.92, Math.min(1.08, g / lum)),
    Math.max(0.92, Math.min(1.08, b / lum)),
  ];
  return { meanLum: lum, hueRgb };
}

const tileStatsCache = new Map<string, Promise<TilePhotometricStats>>();

/** Downsample a tile once on a small 128x128 canvas to measure mean/std luminance and border ring. */
export function measureTilePhotometricStats(imageUrl: string): Promise<TilePhotometricStats> {
  const existing = tileStatsCache.get(imageUrl);
  if (existing) return existing;

  const fallback: TilePhotometricStats = {
    meanLum: 0.24,
    stdLum: 0.11,
    borderMeanLum: 0.24,
    borderStdLum: 0.1,
  };

  if (typeof document === "undefined" || !imageUrl) {
    return Promise.resolve(fallback);
  }

  const p = new Promise<TilePhotometricStats>((resolve) => {
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      try {
        const size = 128;
        const canvas = document.createElement("canvas");
        canvas.width = size;
        canvas.height = size;
        const ctx = canvas.getContext("2d");
        if (!ctx) {
          resolve(fallback);
          return;
        }
        ctx.drawImage(img, 0, 0, size, size);
        const data = ctx.getImageData(0, 0, size, size).data;

        let sum = 0;
        let sumSq = 0;
        let count = 0;
        let bSum = 0;
        let bSumSq = 0;
        let bCount = 0;
        const band = 10; // ~8% border ring

        for (let y = 0; y < size; y++) {
          const onY = y < band || y >= size - band;
          for (let x = 0; x < size; x++) {
            const idx = (y * size + x) * 4;
            if (data[idx + 3] < 24) continue;
            const lum = (0.299 * data[idx] + 0.587 * data[idx + 1] + 0.114 * data[idx + 2]) / 255;
            sum += lum;
            sumSq += lum * lum;
            count++;
            if (onY || x < band || x >= size - band) {
              bSum += lum;
              bSumSq += lum * lum;
              bCount++;
            }
          }
        }
        if (count < 16) {
          resolve(fallback);
          return;
        }
        const meanLum = sum / count;
        const stdLum = Math.sqrt(Math.max(0.0004, sumSq / count - meanLum * meanLum));
        const borderMeanLum = bCount > 8 ? bSum / bCount : meanLum;
        const borderStdLum =
          bCount > 8 ? Math.sqrt(Math.max(0.0004, bSumSq / bCount - borderMeanLum * borderMeanLum)) : stdLum;

        resolve({ meanLum, stdLum, borderMeanLum, borderStdLum });
      } catch {
        resolve(fallback);
      }
    };
    img.onerror = () => resolve(fallback);
    img.src = imageUrl;
  });

  tileStatsCache.set(imageUrl, p);
  return p;
}

/** Subtle ±25% scaling factor for small-crater density from real boulder count. */
export function computeBoulderDensityScale(boulderCount: number | null | undefined): number {
  if (boulderCount == null || !Number.isFinite(boulderCount)) return 1.0;
  const delta = ((boulderCount - 35) / 140) * 0.25;
  return Math.max(0.75, Math.min(1.25, 1.0 + delta));
}

/**
 * Compute double-precision anchor cell IDs and fractional remainders for 120m, 25m, and 5m
 * crater grids so the GPU shader has millimeter precision and zero popping across pans.
 */
export function computeMetricAnchorSplit(anchorLonDeg: number, anchorLatDeg: number) {
  const latRad = (anchorLatDeg * Math.PI) / 180;
  const cosLat = Math.max(0.15, Math.cos(latRad));
  const northM = latRad * LUNAR_RADIUS_M;
  const eastM = ((anchorLonDeg * Math.PI) / 180) * LUNAR_RADIUS_M * cosLat;

  const split = (cellSize: number) => {
    const cx = Math.floor(eastM / cellSize);
    const cy = Math.floor(northM / cellSize);
    return {
      cell: [cx, cy] as [number, number],
      frac: [eastM - cx * cellSize, northM - cy * cellSize] as [number, number],
    };
  };

  return {
    b120: split(120.0),
    b25: split(25.0),
    b5: split(5.0),
  };
}

/**
 * Globe surface GLSL material:
 * - Tier 2 LOLA normal-map relief + unified directional sun lighting (roughness 1)
 * - Deterministic procedural detail synthesis below 60 km (4-5 octave regolith grain +
 *   3-band hashed-grid crater field with lit rim & shadowed floor from the same sun)
 * - Local brightness/contrast pull toward the selected tile's (mu_t, sigma_t) within ~3x radius
 */
export const DISCOVERY_GLOBE_MATERIAL_GLSL = /* glsl */ `
uniform sampler2D u_normalMap;
uniform float u_useNormalMap;
uniform float u_shadingStrength;
uniform vec3 u_sunDirEC;
uniform float u_altM;

uniform vec3 u_anchorPosEC;
uniform vec3 u_anchorEastEC;
uniform vec3 u_anchorNorthEC;
uniform vec2 u_anchorCell120;
uniform vec2 u_anchorFrac120;
uniform vec2 u_anchorCell25;
uniform vec2 u_anchorFrac25;
uniform vec2 u_anchorCell5;
uniform vec2 u_anchorFrac5;

uniform float u_detailEnabled;
uniform float u_suppressDimples;
uniform float u_boulderScale;
uniform float u_statsActive;
uniform vec3 u_tilePosEC;
uniform float u_tileRadiusM;
uniform float u_tileMeanLum;
uniform float u_tileStdLum;
uniform float u_baseMeanLum;

float disc_hash21(vec2 p) {
  p = fract(p * vec2(234.34, 435.345));
  p += dot(p, p + 34.23);
  return fract(p.x * p.y);
}

vec2 disc_hash22(vec2 p) {
  vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
  p3 += dot(p3, p3.yzx + 33.33);
  return fract((p3.xx + p3.yz) * p3.zy);
}

float disc_vnoise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  float a = disc_hash21(i);
  float b = disc_hash21(i + vec2(1.0, 0.0));
  float c = disc_hash21(i + vec2(0.0, 1.0));
  float d = disc_hash21(i + vec2(1.0, 1.0));
  return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float disc_fbm(vec2 p) {
  float v = 0.0;
  float a = 0.5;
  mat2 rot = mat2(0.8, 0.6, -0.6, 0.8);
  for (int i = 0; i < 5; i++) {
    v += a * disc_vnoise(p);
    p = rot * p * 2.03 + vec2(17.1, 31.7);
    a *= 0.5;
  }
  return v;
}

// Deterministic hashed-grid crater band returning signed illumination delta [-1..+1]
float disc_craterBand(vec2 localM, float cellSize, vec2 anchorCell, vec2 anchorFrac, vec2 sun2D, float densityScale, float seedOffset) {
  vec2 scaled = (localM + anchorFrac) / cellSize;
  vec2 baseCell = floor(scaled);
  vec2 fracUv = fract(scaled);
  float delta = 0.0;

  for (int dy = -1; dy <= 1; dy++) {
    for (int dx = -1; dx <= 1; dx++) {
      vec2 nb = vec2(float(dx), float(dy));
      vec2 cid = baseCell + nb + anchorCell + vec2(seedOffset, seedOffset * 1.7);
      float prob = disc_hash21(cid + vec2(7.3, 19.1));
      if (prob > clamp(0.58 * densityScale, 0.25, 0.85)) continue;

      vec2 jitter = disc_hash22(cid) * 0.72 + 0.14;
      vec2 d = (nb + jitter) - fracUv;
      // Power-law size distribution (many small, few large)
      float sizeRand = disc_hash21(cid + vec2(41.2, 13.8));
      float r = mix(0.09, 0.42, pow(sizeRand, 2.35));
      float dist = length(d);
      if (dist > r * 1.38) continue;

      float nr = dist / max(r, 0.001);
      // Subtle organic rim irregularity so synthetic craters never read as perfect circles
      nr += (disc_vnoise(localM / max(cellSize * 0.22, 1.0) + cid) - 0.5) * 0.12;
      vec2 dir = dist > 0.0001 ? (d / dist) : vec2(0.0, 1.0);
      // Directional shading from the SAME sun vector projected into local ENU plane
      float sunAlign = dot(dir, sun2D);

      // Bowl interior: shadowed on sunward inner wall, lit on opposite inner wall
      float bowlMask = 1.0 - smoothstep(0.60, 1.0, nr);
      float bowlShade = -sunAlign * bowlMask * smoothstep(0.0, 0.55, nr) * 0.44 - bowlMask * 0.06;

      // Raised crater rim: lit on sun-facing outer wall, slightly darkened on leeward side
      float rimProfile = exp(-pow((nr - 1.02) / 0.17, 2.0));
      float rimShade = sunAlign * rimProfile * 0.28;

      delta += (bowlShade + rimShade) * mix(0.6, 1.0, r / 0.42);
    }
  }
  return clamp(delta, -0.55, 0.45);
}

czm_material czm_getMaterial(czm_materialInput materialInput) {
  czm_material m = czm_getDefaultMaterial(materialInput);
  vec3 nEC = normalize(materialInput.tangentToEyeMatrix[2]);
  vec3 sunEC = normalize(u_sunDirEC);

  vec3 shadedNormal = nEC;
  if (u_useNormalMap > 0.5) {
    vec3 mapN = texture(u_normalMap, materialInput.st).xyz * 2.0 - 1.0;
    mapN.xy *= 1.35;
    shadedNormal = normalize(materialInput.tangentToEyeMatrix * normalize(mapN));
  }

  float ndl = max(dot(shadedNormal, sunEC), 0.0);
  float illum = mix(1.0, 0.34 + 0.88 * ndl, u_shadingStrength);

  // Procedural detail synthesis below 60 km (suppressed when Round-2 worker context patch is active)
  float detailFade = u_detailEnabled * (1.0 - u_suppressDimples) * smoothstep(60000.0, 8000.0, u_altM);
  float delta = 0.0;
  float statsPullW = 0.0;

  if (detailFade > 0.001) {
    vec3 fragPosEC = -materialInput.positionToEyeEC;
    vec3 relEC = fragPosEC - u_anchorPosEC;
    vec2 localM = vec2(dot(relEC, u_anchorEastEC), dot(relEC, u_anchorNorthEC));

    // Project the SAME sun direction into the anchor ENU plane
    vec2 sun2D = normalize(vec2(dot(sunEC, u_anchorEastEC), dot(sunEC, u_anchorNorthEC)) + vec2(1e-5, 0.0));

    // 4-5 octave fractal regolith grain (+/- 9% albedo modulation)
    vec2 grainCoord = (localM + u_anchorFrac25) / 8.5 + u_anchorCell25 * 2.9412;
    float grain = (disc_fbm(grainCoord) - 0.5) * 0.26;

    // 3 crater size bands (~120m, ~25m, ~5m) fading smoothly with altitude
    float w120 = smoothstep(60000.0, 15000.0, u_altM);
    float w25  = smoothstep(22000.0, 5500.0, u_altM);
    float w5   = smoothstep(6500.0, 1600.0, u_altM);

    float c120 = w120 > 0.01 ? disc_craterBand(localM, 120.0, u_anchorCell120, u_anchorFrac120, sun2D, 0.85, 11.0) * w120 : 0.0;
    float c25  = w25  > 0.01 ? disc_craterBand(localM, 25.0,  u_anchorCell25,  u_anchorFrac25,  sun2D, u_boulderScale, 37.0) * w25 : 0.0;
    float c5   = w5   > 0.01 ? disc_craterBand(localM, 5.0,   u_anchorCell5,   u_anchorFrac5,   sun2D, u_boulderScale, 83.0) * w5 : 0.0;

    float contrastBoost = 1.0;
    if (u_statsActive > 0.5 && u_tileRadiusM > 1.0) {
      float distToTile = length(fragPosEC - u_tilePosEC);
      statsPullW = smoothstep(u_tileRadiusM * 4.5, u_tileRadiusM * 0.75, distToTile) * detailFade;
      contrastBoost = mix(1.0, clamp(u_tileStdLum / 0.11, 0.85, 1.4), statsPullW);
    }

    delta = (grain + (c120 * 0.38 + c25 * 0.42 + c5 * 0.40)) * contrastBoost * detailFade;
  }

  // Combine global illumination, procedural detail, and local tile statistics matching
  float lumScale = illum * (1.0 + delta);
  if (statsPullW > 0.001) {
    float effectiveBase = max(u_baseMeanLum * illum, 0.12);
    float targetRatio = clamp(u_tileMeanLum / effectiveBase, 0.65, 1.28);
    lumScale *= mix(1.0, targetRatio, statsPullW * 0.78);
  }

  if (lumScale < 1.0) {
    m.diffuse = vec3(0.0);
    m.alpha = clamp(1.0 - lumScale, 0.0, 0.88);
  } else {
    m.diffuse = vec3(1.0);
    m.alpha = clamp((lumScale - 1.0) * 0.55, 0.0, 0.35);
  }
  return m;
}
`;

// ---------------------------------------------------------------------------
// Draped 16x16 Footprint Geometry & Feathered Photometric Tile Shader
// ---------------------------------------------------------------------------

export interface ResolvedFootprint {
  /** Ordered [SW, SE, NE, NW] corners in [lonDeg, latDeg] */
  corners: [[number, number], [number, number], [number, number], [number, number]];
  /** Aspect ratios relative to short side: [width / minDim, height / minDim] */
  aspect: [number, number];
  /** True if corners were derived from center + GSD*px or bounds + orientation */
  derived: boolean;
}

/**
 * Resolve true 4-corner footprint [SW, SE, NE, NW] in lon/lat degrees.
 * Uses real footprintGeoJson corners when non-degenerate; if corners are missing or
 * axis-aligned with a non-zero orientationDeg, derives from center + GSD*px (or bounds)
 * rotated by orientationDeg.
 */
export function resolveFootprintCorners(reg: SpatialRegistrationMetadata): ResolvedFootprint {
  const [w, s, e, n] = reg.boundsLonLatDeg;
  const ring = reg.footprintGeoJson?.coordinates?.[0];
  const latRad = (reg.centerLatDeg * Math.PI) / 180;
  const cosLat = Math.max(0.15, Math.cos(latRad));
  const degPerM_Lat = 180 / (Math.PI * LUNAR_RADIUS_M);
  const degPerM_Lon = degPerM_Lat / cosLat;

  // Check if ring has 4 distinct corners with non-axis-aligned geometry
  const uniquePts: Array<[number, number]> = [];
  if (Array.isArray(ring)) {
    for (const pt of ring) {
      if (!Array.isArray(pt) || pt.length < 2) continue;
      const lon = Number(pt[0]);
      const lat = Number(pt[1]);
      if (!Number.isFinite(lon) || !Number.isFinite(lat)) continue;
      const dup = uniquePts.some((p) => Math.abs(p[0] - lon) < 1e-9 && Math.abs(p[1] - lat) < 1e-9);
      if (!dup) uniquePts.push([lon, lat]);
    }
  }

  let corners: [[number, number], [number, number], [number, number], [number, number]];
  let derived = false;

  const isAxisAlignedRing =
    uniquePts.length === 4 &&
    uniquePts.every(
      ([lon, lat]) =>
        (Math.abs(lon - w) < 1e-7 || Math.abs(lon - e) < 1e-7) &&
        (Math.abs(lat - s) < 1e-7 || Math.abs(lat - n) < 1e-7)
    );

  if (uniquePts.length === 4 && (!isAxisAlignedRing || Math.abs(reg.orientationDeg || 0) < 0.01)) {
    // Order counter-clockwise starting from bottom-left (SW, SE, NE, NW) by angle around centroid
    const cx = uniquePts.reduce((acc, p) => acc + p[0], 0) / 4;
    const cy = uniquePts.reduce((acc, p) => acc + p[1], 0) / 4;
    const sorted = [...uniquePts].sort(
      (a, b) => Math.atan2(a[1] - cy, (a[0] - cx) * cosLat) - Math.atan2(b[1] - cy, (b[0] - cx) * cosLat)
    );
    // In atan2 order from -PI to +PI: SW (~-3pi/4), SE (~-pi/4), NE (~+pi/4), NW (~+3pi/4)
    corners = [sorted[0], sorted[1], sorted[2], sorted[3]];
    derived = isAxisAlignedRing;
  } else {
    derived = true;
    let halfWM: number;
    let halfHM: number;
    if (
      reg.resolutionMPerPx &&
      reg.resolutionMPerPx > 0 &&
      reg.widthPx > 0 &&
      reg.heightPx > 0
    ) {
      halfWM = 0.5 * reg.widthPx * reg.resolutionMPerPx;
      halfHM = 0.5 * reg.heightPx * reg.resolutionMPerPx;
    } else {
      halfWM = 0.5 * Math.abs(e - w) / degPerM_Lon;
      halfHM = 0.5 * Math.abs(n - s) / degPerM_Lat;
    }
    const rad = ((reg.orientationDeg || 0) * Math.PI) / 180;
    const c = Math.cos(rad);
    const sn = Math.sin(rad);
    const rot = (xM: number, yM: number): [number, number] => [
      reg.centerLonDeg + (xM * c - yM * sn) * degPerM_Lon,
      reg.centerLatDeg + (xM * sn + yM * c) * degPerM_Lat,
    ];
    corners = [
      rot(-halfWM, -halfHM), // SW
      rot(halfWM, -halfHM),  // SE
      rot(halfWM, halfHM),   // NE
      rot(-halfWM, halfHM),  // NW
    ];
  }

  const widthM = Math.hypot(
    (corners[1][0] - corners[0][0]) / degPerM_Lon,
    (corners[1][1] - corners[0][1]) / degPerM_Lat
  );
  const heightM = Math.hypot(
    (corners[3][0] - corners[0][0]) / degPerM_Lon,
    (corners[3][1] - corners[0][1]) / degPerM_Lat
  );
  const minDim = Math.max(1, Math.min(widthM, heightM));
  return {
    corners,
    aspect: [widthM / minDim, heightM / minDim],
    derived,
  };
}

/**
 * Build a 16x16 tessellated quad mesh draped on Ellipsoid.MOON at radius * (1 + 1e-5) + extraHeightM.
 */
export function buildDrapedTileGeometry(
  Cesium: typeof CesiumNS,
  corners: [[number, number], [number, number], [number, number], [number, number]],
  segments = 16,
  extraHeightM = 0
): CesiumNS.Geometry {
  const [sw, se, ne, nw] = corners;
  const heightM = LUNAR_RADIUS_M * 1e-5 + extraHeightM; // ~17.37 m above lunar reference sphere
  const vertsPerSide = segments + 1;
  const positions = new Float64Array(vertsPerSide * vertsPerSide * 3);
  const sts = new Float32Array(vertsPerSide * vertsPerSide * 2);
  const normals = new Float32Array(vertsPerSide * vertsPerSide * 3);
  const indices = new Uint16Array(segments * segments * 6);

  const scratchPos = new Cesium.Cartesian3();
  const scratchNorm = new Cesium.Cartesian3();

  let pIdx = 0;
  let stIdx = 0;
  for (let iy = 0; iy <= segments; iy++) {
    const v = iy / segments; // 0 = bottom (SW..SE), 1 = top (NW..NE)
    for (let ix = 0; ix <= segments; ix++) {
      const u = ix / segments; // 0 = left (SW..NW), 1 = right (SE..NE)
      const lon =
        (1 - u) * (1 - v) * sw[0] +
        u * (1 - v) * se[0] +
        u * v * ne[0] +
        (1 - u) * v * nw[0];
      const lat =
        (1 - u) * (1 - v) * sw[1] +
        u * (1 - v) * se[1] +
        u * v * ne[1] +
        (1 - u) * v * nw[1];

      Cesium.Cartesian3.fromDegrees(lon, lat, heightM, Cesium.Ellipsoid.MOON, scratchPos);
      Cesium.Ellipsoid.MOON.geodeticSurfaceNormal(scratchPos, scratchNorm);

      positions[pIdx] = scratchPos.x;
      positions[pIdx + 1] = scratchPos.y;
      positions[pIdx + 2] = scratchPos.z;

      normals[pIdx] = scratchNorm.x;
      normals[pIdx + 1] = scratchNorm.y;
      normals[pIdx + 2] = scratchNorm.z;
      pIdx += 3;

      sts[stIdx] = u;
      sts[stIdx + 1] = v;
      stIdx += 2;
    }
  }

  let iIdx = 0;
  for (let iy = 0; iy < segments; iy++) {
    for (let ix = 0; ix < segments; ix++) {
      const a = iy * vertsPerSide + ix;
      const b = a + 1;
      const c = a + vertsPerSide;
      const d = c + 1;
      indices[iIdx++] = a;
      indices[iIdx++] = b;
      indices[iIdx++] = d;
      indices[iIdx++] = a;
      indices[iIdx++] = d;
      indices[iIdx++] = c;
    }
  }

  const attributes = new Cesium.GeometryAttributes();
  attributes.position = new Cesium.GeometryAttribute({
    componentDatatype: Cesium.ComponentDatatype.DOUBLE,
    componentsPerAttribute: 3,
    values: positions,
  });
  attributes.normal = new Cesium.GeometryAttribute({
    componentDatatype: Cesium.ComponentDatatype.FLOAT,
    componentsPerAttribute: 3,
    values: normals,
  });
  attributes.st = new Cesium.GeometryAttribute({
    componentDatatype: Cesium.ComponentDatatype.FLOAT,
    componentsPerAttribute: 2,
    values: sts,
  });

  return new Cesium.Geometry({
    attributes,
    indices,
    primitiveType: Cesium.PrimitiveType.TRIANGLES,
    boundingSphere: Cesium.BoundingSphere.fromVertices(Array.from(positions)),
  });
}

/**
 * Draped tile GLSL material (MaterialAppearance with flat: true -> no double lighting):
 * - Photometric match: gain/gamma so border ring luminance matches base mu_b,
 *   preserving internal contrast and tinting grayscale to local base hue.
 * - Feathered, noise-warped irregular edge (10% of short side, ~15% low-freq noise warp).
 * - Multi-scale altitude cross-fade:
 *   >200 km: 0; 200-60 km: faint mean-tone tint; 60-10 km: cross-fade in; <10 km: full res.
 * - Seamless OFF: raw hard-edged unmatched reference tile.
 */
export const DISCOVERY_TILE_MATERIAL_GLSL = /* glsl */ `
uniform sampler2D u_image;
uniform float u_altM;
uniform float u_seamless;
uniform float u_layerOpacity;
uniform vec2 u_aspect;
uniform float u_seed;
uniform float u_tileMeanLum;
uniform float u_tileBorderLum;
uniform float u_baseMeanLum;
uniform vec3 u_baseHueRgb;

float tile_hash(vec2 p) {
  p = fract(p * vec2(127.1, 311.7));
  p += dot(p, p + 34.5);
  return fract(p.x * p.y);
}

float tile_vnoise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(tile_hash(i), tile_hash(i + vec2(1.0, 0.0)), f.x),
    mix(tile_hash(i + vec2(0.0, 1.0)), tile_hash(i + vec2(1.0, 1.0)), f.x),
    f.y
  );
}

float tile_fbm2(vec2 p) {
  return 0.65 * tile_vnoise(p) + 0.35 * tile_vnoise(p * 2.13 + vec2(11.4, 7.9));
}

czm_material czm_getMaterial(czm_materialInput materialInput) {
  czm_material m = czm_getDefaultMaterial(materialInput);
  vec2 st = materialInput.st;
  vec4 tex = texture(u_image, st);

  // Raw reference view when Seamless Blending is OFF
  if (u_seamless < 0.5) {
    float rawFade = smoothstep(200000.0, 40000.0, u_altM);
    m.diffuse = tex.rgb;
    m.alpha = tex.a * u_layerOpacity * rawFade;
    return m;
  }

  // Multi-scale altitude cross-fade (all smoothstep, never a switch)
  float tintFade = smoothstep(200000.0, 60000.0, u_altM);
  float fullFade = smoothstep(60000.0, 10000.0, u_altM);
  if (tintFade <= 0.001) {
    m.diffuse = vec3(0.0);
    m.alpha = 0.0;
    return m;
  }

  // Distance to edge normalized to the footprint's short side
  float dx = min(st.x, 1.0 - st.x) * u_aspect.x;
  float dy = min(st.y, 1.0 - st.y) * u_aspect.y;
  float distToEdge = min(dx, dy);

  // Irregular low-frequency noise warp (~15-20% of feather band) so edge never reads as a straight rectangle
  float featherF = 0.14;
  float nWarp = (tile_fbm2(st * 5.2 + vec2(u_seed, u_seed * 1.37)) - 0.5) * (featherF * 0.55);
  float warpedDist = distToEdge + nWarp;
  float edgeAlpha = smoothstep(0.0, featherF, warpedDist);

  // Soft organic corner attenuation
  vec2 centered = (st - 0.5) * 2.0;
  float cornerR = length(pow(abs(centered), vec2(2.2))) + nWarp * 1.2;
  edgeAlpha *= 1.0 - smoothstep(0.84, 1.08, cornerR);

  // Photometric match: match border ring luminance to the locally-matched base surround while preserving interior contrast
  float rawLum = dot(tex.rgb, vec3(0.299, 0.587, 0.114));
  float safeBorder = max(u_tileBorderLum, 0.05);
  // Surround within 1x radius is pulled ~92% toward u_tileMeanLum; align tile border to that exact surround tone
  float surroundLum = mix(u_baseMeanLum * 0.78, u_tileMeanLum, 0.85);
  float targetLum = clamp(surroundLum, 0.14, 0.65);
  float ratio = clamp(targetLum / safeBorder, 0.65, 1.75);
  float gammaExp = clamp(log(targetLum) / log(safeBorder), 0.78, 1.28);
  float matchedLum = mix(pow(max(rawLum, 1e-4), gammaExp), rawLum * ratio, 0.45);
  // Preserve full interior micro-contrast relative to tile mean
  float detailDelta = (rawLum - u_tileMeanLum) * mix(0.85, 1.05, edgeAlpha);
  float finalLum = clamp(matchedLum + detailDelta * 0.12, 0.02, 0.96);

  // Grayscale-tinted to the base's local hue
  vec3 tileRgb = vec3(finalLum) * u_baseHueRgb;
  vec3 tintRgb = vec3(mix(u_baseMeanLum, u_tileMeanLum, 0.35)) * u_baseHueRgb;

  // Blend between 200-60 km mean-tone tint and 60-10 km full tile
  vec3 outRgb = mix(tintRgb, tileRgb, fullFade);
  float outAlpha = mix(tintFade * 0.26, 1.0, fullFade) * edgeAlpha * tex.a * u_layerOpacity;

  m.diffuse = outRgb;
  m.alpha = clamp(outAlpha, 0.0, 1.0);
  return m;
}
`;

/** Scale 4 footprint corners [SW, SE, NE, NW] around their centroid by `scale` while preserving rotation. */
export function scaleFootprintCorners(
  corners: [[number, number], [number, number], [number, number], [number, number]],
  scale: number
): [[number, number], [number, number], [number, number], [number, number]] {
  const cx = (corners[0][0] + corners[1][0] + corners[2][0] + corners[3][0]) * 0.25;
  const cy = (corners[0][1] + corners[1][1] + corners[2][1] + corners[3][1]) * 0.25;
  const s = (pt: [number, number]): [number, number] => [
    cx + (pt[0] - cx) * scale,
    Math.max(-89.5, Math.min(89.5, cy + (pt[1] - cy) * scale)),
  ];
  return [s(corners[0]), s(corners[1]), s(corners[2]), s(corners[3])];
}

/** Compute approximate metric width & height of a 4-corner footprint on Ellipsoid.MOON. */
export function computeFootprintSpanMeters(
  corners: [[number, number], [number, number], [number, number], [number, number]],
  centerLatDeg: number
): { widthM: number; heightM: number } {
  const cosLat = Math.max(0.15, Math.cos((centerLatDeg * Math.PI) / 180));
  const mPerDegLat = (Math.PI * LUNAR_RADIUS_M) / 180;
  const mPerDegLon = mPerDegLat * cosLat;
  const widthM = Math.hypot(
    (corners[1][0] - corners[0][0]) * mPerDegLon,
    (corners[1][1] - corners[0][1]) * mPerDegLat
  );
  const heightM = Math.hypot(
    (corners[3][0] - corners[0][0]) * mPerDegLon,
    (corners[3][1] - corners[0][1]) * mPerDegLat
  );
  return { widthM: Math.max(30, widthM), heightM: Math.max(30, heightM) };
}

/**
 * GLSL material for draped worker-baked context patches (inner 3x Laplacian-blended tile + outer 8x surround).
 * Softly feathers the outer edge radially into the underlying real Tier 1/2 base map across altitude smoothsteps.
 */
export const DISCOVERY_CONTEXT_PATCH_MATERIAL_GLSL = /* glsl */ `
uniform sampler2D u_image;
uniform float u_altM;
uniform float u_layerOpacity;
uniform float u_fadeStartM;
uniform float u_fadeEndM;
uniform float u_featherInner;
uniform float u_seed;

float ctx_hash(vec2 p) {
  p = fract(p * vec2(127.1, 311.7));
  p += dot(p, p + 34.5);
  return fract(p.x * p.y);
}

float ctx_vnoise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(ctx_hash(i), ctx_hash(i + vec2(1.0, 0.0)), f.x),
    mix(ctx_hash(i + vec2(0.0, 1.0)), ctx_hash(i + vec2(1.0, 1.0)), f.x),
    f.y
  );
}

czm_material czm_getMaterial(czm_materialInput materialInput) {
  czm_material m = czm_getDefaultMaterial(materialInput);
  float altFade = smoothstep(u_fadeStartM, u_fadeEndM, u_altM);
  if (altFade <= 0.001) {
    m.diffuse = vec3(0.0);
    m.alpha = 0.0;
    return m;
  }

  vec2 st = materialInput.st;
  vec4 tex = texture(u_image, st);

  // Smooth noise-warped radial outer fade so the context patch dissolves invisibly into the real base map
  vec2 c = (st - 0.5) * 2.0;
  float r = length(c);
  float n = (ctx_vnoise(st * 4.2 + vec2(u_seed, u_seed * 1.3)) - 0.5) * 0.10;
  float radialAlpha = 1.0 - smoothstep(u_featherInner, 0.98, r + n);

  m.diffuse = tex.rgb;
  m.alpha = clamp(tex.a * radialAlpha * altFade * u_layerOpacity, 0.0, 1.0);
  return m;
}
`;
