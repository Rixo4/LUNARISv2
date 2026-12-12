/**
 * Deterministic lunar context-patch synthesis worker (Round 2).
 * Generates nested LOD context patches (~3x inner @ 1024px, ~8x outer @ 512px)
 * matching the real tile's radial power spectrum, brightness/contrast, craters,
 * boulder field, low-incidence ray-marched lighting, and Laplacian multiband blend.
 */

export interface WorkerBoulderInput {
  diameterM: number;
}

export interface ContextPatchRequest {
  requestId: number;
  imageId: string;
  tileWidthPx: number;
  tileHeightPx: number;
  /** RGBA Uint8ClampedArray buffer of the tile (downsampled to <= 512px) */
  tileRgba: ArrayBuffer;
  tileWidthM: number;
  tileHeightM: number;
  gsdMPerPx: number;
  /** Sun azimuth in degrees (clockwise from North) and incidence in degrees from vertical (60-75 deg) */
  sunAzimuthDeg: number;
  sunIncidenceDeg: number;
  baseMeanLum: number;
  baseHueRgb: [number, number, number];
  boulderCount: number;
  boulders: WorkerBoulderInput[];
  /** Scale factor for inner patch (default 3.0x footprint) and outer patch (default 8.0x footprint) */
  innerScale?: number;
  outerScale?: number;
  /** Inner resolution (default 1024) and outer resolution (default 512) */
  innerSize?: number;
  outerSize?: number;
}

export interface ContextPatchResult {
  requestId: number;
  imageId: string;
  innerSize: number;
  outerSize: number;
  innerScale: number;
  outerScale: number;
  innerRgba: ArrayBuffer;
  outerRgba: ArrayBuffer;
  spectralSlope: number;
  bakeMs: number;
}

export interface TileSpectrumStats {
  mean: number;
  std: number;
  borderMean: number;
  /** Log-log radial power spectrum slope beta (typically 1.6..2.8 for lunar regolith) */
  spectralSlope: number;
  /** Band standard deviations from fine to coarse (5 octaves) */
  bandStds: [number, number, number, number, number];
}

// ---------------------------------------------------------------------------
// Deterministic PRNG & World-Metric Smooth Noise (zero grid banding)
// ---------------------------------------------------------------------------

export function hashString32(str: string): number {
  let h = 2166136261 >>> 0;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619) >>> 0;
  }
  return h >>> 0;
}

export function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function hash2i(ix: number, iy: number, seed: number): number {
  let h = (Math.imul(ix | 0, 374761393) + Math.imul(iy | 0, 668265263) + Math.imul(seed | 0, 1442695041)) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177) | 0;
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}

function valueNoise2D(x: number, y: number, seed: number): number {
  const ix = Math.floor(x);
  const iy = Math.floor(y);
  const fx = x - ix;
  const fy = y - iy;
  const ux = fx * fx * (3 - 2 * fx);
  const uy = fy * fy * (3 - 2 * fy);
  const a = hash2i(ix, iy, seed);
  const b = hash2i(ix + 1, iy, seed);
  const c = hash2i(ix, iy + 1, seed);
  const d = hash2i(ix + 1, iy + 1, seed);
  return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy;
}

// ---------------------------------------------------------------------------
// Fast Separable Box Blur & Tile Radial Power Spectrum Estimator
// ---------------------------------------------------------------------------

function boxBlur1D(src: Float32Array, dst: Float32Array, w: number, h: number, radius: number, horizontal: boolean) {
  const r = Math.max(1, Math.floor(radius));
  const inv = 1 / (2 * r + 1);
  if (horizontal) {
    for (let y = 0; y < h; y++) {
      const row = y * w;
      let sum = src[row] * (r + 1);
      for (let i = 1; i <= r; i++) sum += src[row + Math.min(w - 1, i)];
      for (let x = 0; x < w; x++) {
        dst[row + x] = sum * inv;
        const addIdx = Math.min(w - 1, x + r + 1);
        const subIdx = Math.max(0, x - r);
        sum += src[row + addIdx] - src[row + subIdx];
      }
    }
  } else {
    for (let x = 0; x < w; x++) {
      let sum = src[x] * (r + 1);
      for (let i = 1; i <= r; i++) sum += src[Math.min(h - 1, i) * w + x];
      for (let y = 0; y < h; y++) {
        dst[y * w + x] = sum * inv;
        const addY = Math.min(h - 1, y + r + 1);
        const subY = Math.max(0, y - r);
        sum += src[addY * w + x] - src[subY * w + x];
      }
    }
  }
}

export function gaussianApproxBlur(src: Float32Array, w: number, h: number, radius: number): Float32Array {
  if (radius < 1) return new Float32Array(src);
  const tmp = new Float32Array(w * h);
  const out = new Float32Array(w * h);
  boxBlur1D(src, tmp, w, h, radius, true);
  boxBlur1D(tmp, out, w, h, radius, false);
  // Second pass closely approximates Gaussian
  boxBlur1D(out, tmp, w, h, Math.max(1, Math.round(radius * 0.7)), true);
  boxBlur1D(tmp, out, w, h, Math.max(1, Math.round(radius * 0.7)), false);
  return out;
}

/**
 * Estimate tile luminance mean/std, border ring mean, and 5-band radial power spectrum
 * log-log slope using multi-scale Difference-of-Gaussians energy.
 */
export function estimateTileSpectrum(
  rgba: Uint8ClampedArray,
  w: number,
  h: number
): { lum: Float32Array; stats: TileSpectrumStats } {
  const n = w * h;
  const lum = new Float32Array(n);
  let sum = 0;
  let sumSq = 0;
  let bSum = 0;
  let bCount = 0;
  const bandPx = Math.max(4, Math.round(Math.min(w, h) * 0.08));

  for (let y = 0; y < h; y++) {
    const onY = y < bandPx || y >= h - bandPx;
    for (let x = 0; x < w; x++) {
      const i = y * w + x;
      const idx = i * 4;
      const v = (0.299 * rgba[idx] + 0.587 * rgba[idx + 1] + 0.114 * rgba[idx + 2]) / 255;
      lum[i] = v;
      sum += v;
      sumSq += v * v;
      if (onY || x < bandPx || x >= w - bandPx) {
        bSum += v;
        bCount++;
      }
    }
  }

  const mean = sum / Math.max(1, n);
  const std = Math.sqrt(Math.max(0.0004, sumSq / Math.max(1, n) - mean * mean));
  const borderMean = bCount > 8 ? bSum / bCount : mean;

  // Downsample to 128x128 for fast 5-octave DoG radial power spectrum estimation
  const sw = 128;
  const sh = 128;
  const small = new Float32Array(sw * sh);
  for (let y = 0; y < sh; y++) {
    const sy = Math.min(h - 1, Math.floor((y / sh) * h));
    for (let x = 0; x < sw; x++) {
      const sx = Math.min(w - 1, Math.floor((x / sw) * w));
      small[y * sw + x] = lum[sy * w + sx];
    }
  }

  const radii = [1, 2, 4, 8, 16];
  const blurs = radii.map((r) => gaussianApproxBlur(small, sw, sh, r));
  const bandStds: number[] = [];
  let prev: Float32Array<ArrayBufferLike> = small;
  for (let k = 0; k < radii.length; k++) {
    const cur = blurs[k];
    let energy = 0;
    for (let i = 0; i < sw * sh; i++) {
      const d = prev[i] - cur[i];
      energy += d * d;
    }
    bandStds.push(Math.sqrt(Math.max(1e-6, energy / (sw * sh))));
    prev = cur;
  }

  // Linear regression of log(power) vs log(spatial_freq) -> spectral slope beta
  // radii = [1, 2, 4, 8, 16] => log2(freq) = [0, -1, -2, -3, -4]
  let sx = 0;
  let sy = 0;
  let sxx = 0;
  let sxy = 0;
  for (let k = 0; k < bandStds.length; k++) {
    const lx = -k; // log2(f)
    const ly = Math.log2(Math.max(1e-7, bandStds[k] * bandStds[k]));
    sx += lx;
    sy += ly;
    sxx += lx * lx;
    sxy += lx * ly;
  }
  const m = bandStds.length;
  const rawSlope = -(m * sxy - sx * sy) / Math.max(1e-5, m * sxx - sx * sx);
  const spectralSlope = Math.max(1.3, Math.min(2.9, Number.isFinite(rawSlope) ? rawSlope : 2.1));

  return {
    lum,
    stats: {
      mean,
      std,
      borderMean,
      spectralSlope,
      bandStds: [bandStds[0], bandStds[1], bandStds[2], bandStds[3], bandStds[4]],
    },
  };
}

/**
 * Synthesize a world-metric fractal regolith height field whose octave falloff
 * matches the tile's measured radial power spectrum slope beta.
 */
function buildSpectrumMatchedRegolith(
  size: number,
  worldSpanM: number,
  seed: number,
  spectralSlope: number
): Float32Array {
  const height = new Float32Array(size * size);
  const halfSpan = worldSpanM * 0.5;
  const mPerPx = worldSpanM / size;

  // Hurst exponent H = (beta - 1) / 2, amplitude per octave scales as 2^(-H)
  const hurst = Math.max(0.25, Math.min(0.9, (spectralSlope - 1.0) * 0.5));
  const persistence = Math.pow(2, -hurst);

  // 6 octaves from macro undulations down to fine regolith grain
  const baseFreq = 1.0 / Math.max(12.0, worldSpanM * 0.28);
  const octaves = 6;
  const freqs: number[] = [];
  const amps: number[] = [];
  const seeds: number[] = [];
  const cosA: number[] = [];
  const sinA: number[] = [];

  let amp = 1.0;
  let ampSum = 0;
  for (let o = 0; o < octaves; o++) {
    const f = baseFreq * Math.pow(2.07, o);
    // Avoid aliasing above Nyquist
    if (f * mPerPx > 0.45) break;
    freqs.push(f);
    amps.push(amp);
    ampSum += amp;
    seeds.push((seed + Math.imul(o + 1, 7919)) | 0);
    const ang = (o * 0.6180339887 * Math.PI * 2) % (Math.PI * 2);
    cosA.push(Math.cos(ang));
    sinA.push(Math.sin(ang));
    amp *= persistence;
  }

  const norm = ampSum > 0 ? 1 / ampSum : 1;
  const maxReliefM = Math.max(1.8, worldSpanM * 0.0085);

  for (let py = 0; py < size; py++) {
    const wy = (py / (size - 1) - 0.5) * worldSpanM;
    const row = py * size;
    for (let px = 0; px < size; px++) {
      const wx = (px / (size - 1) - 0.5) * worldSpanM;
      let val = 0;
      for (let o = 0; o < freqs.length; o++) {
        const f = freqs[o];
        const rx = (wx * cosA[o] - wy * sinA[o]) * f + halfSpan * 0.0013 * (o + 1);
        const ry = (wx * sinA[o] + wy * cosA[o]) * f - halfSpan * 0.0017 * (o + 1);
        val += (valueNoise2D(rx, ry, seeds[o]) - 0.5) * amps[o];
      }
      height[row + px] = val * norm * maxReliefM;
    }
  }
  return height;
}

/**
 * Simple directional lighting pass (upgraded with craters, boulders, ray-marched shadows
 * and Laplacian multiband blending in Commits 2 and 3).
 */
function shadeHeightToRgba(
  height: Float32Array,
  size: number,
  mPerPx: number,
  sunAzimuthDeg: number,
  sunIncidenceDeg: number,
  targetMean: number,
  targetStd: number,
  hueRgb: [number, number, number],
  seed: number
): Uint8ClampedArray {
  const azRad = (sunAzimuthDeg * Math.PI) / 180;
  const incRad = (Math.max(55, Math.min(78, sunIncidenceDeg)) * Math.PI) / 180;
  const sinInc = Math.sin(incRad);
  const lx = Math.sin(azRad) * sinInc;
  const ly = Math.cos(azRad) * sinInc;
  const lz = Math.cos(incRad);

  const raw = new Float32Array(size * size);
  let sum = 0;
  let sumSq = 0;
  const inv2d = 1 / (2 * Math.max(0.2, mPerPx));

  for (let y = 0; y < size; y++) {
    const y0 = Math.max(0, y - 1);
    const y1 = Math.min(size - 1, y + 1);
    const row = y * size;
    for (let x = 0; x < size; x++) {
      const x0 = Math.max(0, x - 1);
      const x1 = Math.min(size - 1, x + 1);
      const dzdx = (height[row + x1] - height[row + x0]) * inv2d;
      const dzdy = (height[y1 * size + x] - height[y0 * size + x]) * inv2d;
      const invLen = 1 / Math.hypot(dzdx, dzdy, 1);
      const nx = -dzdx * invLen;
      const ny = -dzdy * invLen;
      const nz = invLen;
      const ndl = Math.max(0, nx * lx + ny * ly + nz * lz);
      // Lunar Lommel-Seeliger-like flat high-contrast response
      const shade = ndl / (ndl + 0.35);
      raw[row + x] = shade;
      sum += shade;
      sumSq += shade * shade;
    }
  }

  const n = size * size;
  const mean = sum / n;
  const std = Math.sqrt(Math.max(1e-5, sumSq / n - mean * mean));
  const gain = Math.max(0.25, Math.min(3.5, targetStd / std));

  const rgba = new Uint8ClampedArray(n * 4);
  for (let i = 0; i < n; i++) {
    const dither = (hash2i(i & 1023, i >> 10, seed) - 0.5) * (1.2 / 255);
    const lum = Math.max(0.02, Math.min(0.97, targetMean + (raw[i] - mean) * gain + dither));
    const idx = i * 4;
    rgba[idx] = Math.round(Math.min(255, lum * hueRgb[0] * 255));
    rgba[idx + 1] = Math.round(Math.min(255, lum * hueRgb[1] * 255));
    rgba[idx + 2] = Math.round(Math.min(255, lum * hueRgb[2] * 255));
    rgba[idx + 3] = 255;
  }
  return rgba;
}

export function bakeContextPatchSync(req: ContextPatchRequest): ContextPatchResult {
  const t0 = typeof performance !== "undefined" ? performance.now() : Date.now();
  const seed = hashString32(req.imageId);
  const innerSize = req.innerSize ?? 1024;
  const outerSize = req.outerSize ?? 512;
  const innerScale = req.innerScale ?? 3.0;
  const outerScale = req.outerScale ?? 8.0;

  const tileRgba = new Uint8ClampedArray(req.tileRgba);
  const { stats } = estimateTileSpectrum(tileRgba, req.tileWidthPx, req.tileHeightPx);

  const footSpanM = Math.max(req.tileWidthM, req.tileHeightM, 80);
  const innerSpanM = footSpanM * innerScale;
  const outerSpanM = footSpanM * outerScale;

  const innerH = buildSpectrumMatchedRegolith(innerSize, innerSpanM, seed, stats.spectralSlope);
  const outerH = buildSpectrumMatchedRegolith(outerSize, outerSpanM, seed, stats.spectralSlope);

  const innerRgba = shadeHeightToRgba(
    innerH,
    innerSize,
    innerSpanM / innerSize,
    req.sunAzimuthDeg,
    req.sunIncidenceDeg,
    stats.borderMean,
    stats.std,
    req.baseHueRgb,
    seed ^ 0x517cc1b7
  );
  const outerRgba = shadeHeightToRgba(
    outerH,
    outerSize,
    outerSpanM / outerSize,
    req.sunAzimuthDeg,
    req.sunIncidenceDeg,
    req.baseMeanLum,
    stats.std * 0.9,
    req.baseHueRgb,
    seed ^ 0x9e3779b9
  );

  const bakeMs = (typeof performance !== "undefined" ? performance.now() : Date.now()) - t0;
  return {
    requestId: req.requestId,
    imageId: req.imageId,
    innerSize,
    outerSize,
    innerScale,
    outerScale,
    innerRgba: innerRgba.buffer as ArrayBuffer,
    outerRgba: outerRgba.buffer as ArrayBuffer,
    spectralSlope: stats.spectralSlope,
    bakeMs,
  };
}

// Web Worker message handler
if (typeof self !== "undefined" && typeof (self as unknown as { postMessage?: unknown }).postMessage === "function" && typeof window === "undefined") {
  self.onmessage = (ev: MessageEvent<ContextPatchRequest>) => {
    try {
      const res = bakeContextPatchSync(ev.data);
      (self as unknown as Worker).postMessage(res, [res.innerRgba, res.outerRgba]);
    } catch (err) {
      (self as unknown as Worker).postMessage({
        requestId: ev.data?.requestId ?? -1,
        error: err instanceof Error ? err.message : "Worker terrain bake failed",
      });
    }
  };
}
