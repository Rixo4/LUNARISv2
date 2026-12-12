import { LUNAR_RADIUS_M } from "@/lib/lunar/coordinates";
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
uniform vec3 u_sunDirWorld;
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
      vec2 dir = dist > 0.0001 ? (d / dist) : vec2(0.0, 1.0);
      // Directional shading from the SAME sun vector projected into local ENU plane
      float sunAlign = dot(dir, sun2D);

      // Bowl interior: shadowed on sunward inner wall, lit on opposite inner wall
      float bowlMask = 1.0 - smoothstep(0.62, 1.0, nr);
      float bowlShade = -sunAlign * bowlMask * smoothstep(0.0, 0.55, nr) * 0.52 - bowlMask * 0.08;

      // Raised crater rim: lit on sun-facing outer slope, slightly darkened on leeward slope
      float rimProfile = exp(-pow((nr - 1.02) / 0.16, 2.0));
      float rimShade = sunAlign * rimProfile * 0.34;

      delta += (bowlShade + rimShade) * mix(0.6, 1.0, r / 0.42);
    }
  }
  return clamp(delta, -0.55, 0.45);
}

czm_material czm_getMaterial(czm_materialInput materialInput) {
  czm_material m = czm_getDefaultMaterial(materialInput);
  vec3 nEC = normalize(materialInput.normalEC);
  vec3 sunEC = normalize(czm_viewRotation * u_sunDirWorld);

  vec3 shadedNormal = nEC;
  if (u_useNormalMap > 0.5) {
    vec3 mapN = texture(u_normalMap, materialInput.st).xyz * 2.0 - 1.0;
    mapN.xy *= 1.35;
    shadedNormal = normalize(materialInput.tangentToEyeMatrix * normalize(mapN));
  }

  float ndl = max(dot(shadedNormal, sunEC), 0.0);
  float illum = mix(1.0, 0.22 + 0.92 * ndl, u_shadingStrength);

  // Procedural detail synthesis below 60 km (fades in smoothly, fully on by ~8 km)
  float detailFade = u_detailEnabled * smoothstep(60000.0, 8000.0, u_altM);
  float delta = 0.0;
  float statsPullW = 0.0;

  if (detailFade > 0.001) {
    vec3 fragPosEC = -materialInput.positionToEyeEC;
    vec3 relEC = fragPosEC - u_anchorPosEC;
    vec2 localM = vec2(dot(relEC, u_anchorEastEC), dot(relEC, u_anchorNorthEC));

    // Project the SAME sun direction into the anchor ENU plane
    vec2 sun2D = normalize(vec2(dot(sunEC, u_anchorEastEC), dot(sunEC, u_anchorNorthEC)) + vec2(1e-5, 0.0));

    // 4-5 octave fractal regolith grain (+/- 8% albedo modulation)
    vec2 grainCoord = (localM + u_anchorFrac25) / 14.0 + u_anchorCell25 * 1.7857;
    float grain = (disc_fbm(grainCoord) - 0.5) * 0.16;

    // 3 crater size bands (~120m, ~25m, ~5m) fading smoothly with altitude
    float w120 = smoothstep(60000.0, 15000.0, u_altM);
    float w25  = smoothstep(22000.0, 5500.0, u_altM);
    float w5   = smoothstep(6500.0, 1600.0, u_altM);

    float c120 = w120 > 0.01 ? disc_craterBand(localM, 120.0, u_anchorCell120, u_anchorFrac120, sun2D, 1.0, 11.0) * w120 : 0.0;
    float c25  = w25  > 0.01 ? disc_craterBand(localM, 25.0,  u_anchorCell25,  u_anchorFrac25,  sun2D, u_boulderScale, 37.0) * w25 : 0.0;
    float c5   = w5   > 0.01 ? disc_craterBand(localM, 5.0,   u_anchorCell5,   u_anchorFrac5,   sun2D, u_boulderScale, 83.0) * w5 : 0.0;

    float contrastBoost = 1.0;
    if (u_statsActive > 0.5 && u_tileRadiusM > 1.0) {
      float distToTile = length(fragPosEC - u_tilePosEC);
      statsPullW = smoothstep(u_tileRadiusM * 3.2, u_tileRadiusM * 0.85, distToTile) * detailFade;
      contrastBoost = mix(1.0, clamp(u_tileStdLum / 0.11, 0.7, 1.45), statsPullW);
    }

    delta = (grain + (c120 * 0.55 + c25 * 0.42 + c5 * 0.30)) * contrastBoost * detailFade;
  }

  // Combine global illumination, procedural detail, and local tile statistics matching
  float lumScale = illum * (1.0 + delta);
  if (statsPullW > 0.001) {
    float targetRatio = clamp(u_tileMeanLum / max(u_baseMeanLum, 0.08), 0.35, 1.85);
    lumScale *= mix(1.0, targetRatio, statsPullW * 0.82);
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
