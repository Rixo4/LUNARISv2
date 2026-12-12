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

// ---------------------------------------------------------------------------
// Realistic Lunar Crater Population, Secondary Chains & Boulder Field
// ---------------------------------------------------------------------------

interface SynthCrater {
  wx: number;
  wy: number;
  radiusM: number;
  depthM: number;
  rimHeightM: number;
  /** 0 = brand new fresh, 1 = heavily degraded old */
  age: number;
  /** 5-10% ellipticity */
  ecc: number;
  cosRot: number;
  sinRot: number;
  ejectaRays: boolean;
  seed: number;
}

interface SynthBoulder {
  wx: number;
  wy: number;
  radiusM: number;
  heightM: number;
}

function generateCraterPopulation(
  outerSpanM: number,
  seed: number
): SynthCrater[] {
  const rng = mulberry32(seed ^ 0x243f6a88);
  const craters: SynthCrater[] = [];
  const halfSpan = outerSpanM * 0.54;
  const dMin = 3.2;
  const dMax = Math.min(300, outerSpanM * 0.24);
  // Cumulative power-law N(>D) ~ D^-2, capped near equilibrium density
  const areaKm2 = (outerSpanM * outerSpanM) / 1e6;
  const totalCount = Math.max(90, Math.min(320, Math.round(160 + areaKm2 * 22)));

  const invDMin2 = 1 / (dMin * dMin);
  const invDMax2 = 1 / (dMax * dMax);

  const pushCrater = (wx: number, wy: number, diamM: number, age: number) => {
    const r = diamM * 0.5;
    // Morphology by degradation state: fresh ~0.20, mid ~0.12, old ~0.055
    const depthRatio = age < 0.25 ? 0.195 - age * 0.16 : age < 0.65 ? 0.145 - (age - 0.25) * 0.12 : 0.065 - (age - 0.65) * 0.06;
    const rimRatio = age < 0.25 ? 0.042 : age < 0.65 ? 0.022 : 0.008;
    const rot = rng() * Math.PI * 2;
    craters.push({
      wx,
      wy,
      radiusM: r,
      depthM: diamM * Math.max(0.035, depthRatio),
      rimHeightM: diamM * rimRatio,
      age,
      ecc: 1.0 + (rng() - 0.5) * 0.16, // 5-10% ellipticity
      cosRot: Math.cos(rot),
      sinRot: Math.sin(rot),
      ejectaRays: age < 0.08 && diamM >= 14,
      seed: (seed + Math.imul(craters.length + 1, 2654435761)) | 0,
    });
  };

  for (let i = 0; i < totalCount; i++) {
    const u = rng();
    const invD2 = invDMax2 + u * (invDMin2 - invDMax2);
    const diamM = Math.max(dMin, Math.min(dMax, 1 / Math.sqrt(invD2)));
    const wx = (rng() * 2 - 1) * halfSpan;
    const wy = (rng() * 2 - 1) * halfSpan;
    const age = Math.pow(rng(), 0.85);
    pushCrater(wx, wy, diamM, age);
  }

  // Occasional secondary crater chains/clusters (2 chains of 5-8 small craters)
  for (let c = 0; c < 2; c++) {
    const chainLen = 5 + Math.floor(rng() * 4);
    const cx = (rng() * 2 - 1) * halfSpan * 0.7;
    const cy = (rng() * 2 - 1) * halfSpan * 0.7;
    const dir = rng() * Math.PI * 2;
    const stepM = 10 + rng() * 14;
    const chainAge = 0.15 + rng() * 0.35;
    for (let k = 0; k < chainLen; k++) {
      const jitterX = (rng() - 0.5) * stepM * 0.45;
      const jitterY = (rng() - 0.5) * stepM * 0.45;
      const diam = 4.5 + rng() * 9.5;
      pushCrater(
        cx + Math.cos(dir) * k * stepM + jitterX,
        cy + Math.sin(dir) * k * stepM + jitterY,
        diam,
        chainAge
      );
    }
  }

  // Sort oldest-to-youngest so younger craters cut older rims cleanly
  craters.sort((a, b) => b.age - a.age);
  return craters;
}

function generateBoulderField(
  innerSpanM: number,
  tileWidthM: number,
  tileHeightM: number,
  boulderCount: number,
  realBoulders: WorkerBoulderInput[],
  craters: SynthCrater[],
  seed: number
): SynthBoulder[] {
  const rng = mulberry32(seed ^ 0x85ebca6b);
  const tileArea = Math.max(2500, tileWidthM * tileHeightM);
  const patchArea = innerSpanM * innerSpanM;
  const density = Math.max(12, boulderCount || 30) / tileArea;
  const targetCount = Math.max(40, Math.min(480, Math.round(density * (patchArea - tileArea))));

  const sampleDiam = (): number => {
    if (realBoulders.length >= 5) {
      const pick = realBoulders[Math.floor(rng() * realBoulders.length)];
      return Math.max(1.2, Math.min(12.0, pick.diameterM * (0.85 + rng() * 0.3)));
    }
    // Lunar boulder size-frequency power law (1.5m .. 8m)
    return 1.5 * Math.pow(Math.max(0.08, rng()), -0.45);
  };

  const freshCraters = craters.filter((c) => c.age < 0.32 && c.radiusM >= 6 && c.radiusM <= innerSpanM * 0.35);
  const halfInner = innerSpanM * 0.49;
  const halfTileW = tileWidthM * 0.49;
  const halfTileH = tileHeightM * 0.49;
  const out: SynthBoulder[] = [];

  for (let i = 0; i < targetCount; i++) {
    let wx: number;
    let wy: number;
    // 38% clustered near fresh crater rims
    if (freshCraters.length > 0 && rng() < 0.38) {
      const cr = freshCraters[Math.floor(rng() * freshCraters.length)];
      const ang = rng() * Math.PI * 2;
      const dist = cr.radiusM * (0.95 + rng() * 0.85);
      wx = cr.wx + Math.cos(ang) * dist;
      wy = cr.wy + Math.sin(ang) * dist;
    } else {
      wx = (rng() * 2 - 1) * halfInner;
      wy = (rng() * 2 - 1) * halfInner;
    }
    if (Math.abs(wx) > halfInner || Math.abs(wy) > halfInner) continue;
    // Never draw the tile's own boulders twice
    if (Math.abs(wx) < halfTileW && Math.abs(wy) < halfTileH) continue;

    const diamM = Math.min(10.0, sampleDiam());
    out.push({
      wx,
      wy,
      radiusM: diamM * 0.5,
      heightM: diamM * (0.35 + rng() * 0.2),
    });
  }
  return out;
}

function stampCratersAndBoulders(
  height: Float32Array,
  albedoDelta: Float32Array,
  size: number,
  worldSpanM: number,
  craters: SynthCrater[],
  boulders: SynthBoulder[]
) {
  const halfSpan = worldSpanM * 0.5;
  const mPerPx = worldSpanM / size;
  const invMPerPx = 1 / mPerPx;

  for (let ci = 0; ci < craters.length; ci++) {
    const cr = craters[ci];
    const outerR = cr.radiusM * (cr.ejectaRays ? 2.4 : 1.75);
    if (
      Math.abs(cr.wx) - outerR > halfSpan ||
      Math.abs(cr.wy) - outerR > halfSpan ||
      cr.radiusM < mPerPx * 0.75
    ) {
      continue;
    }

    const minX = Math.max(0, Math.floor((cr.wx - outerR + halfSpan) * invMPerPx));
    const maxX = Math.min(size - 1, Math.ceil((cr.wx + outerR + halfSpan) * invMPerPx));
    const minY = Math.max(0, Math.floor((cr.wy - outerR + halfSpan) * invMPerPx));
    const maxY = Math.min(size - 1, Math.ceil((cr.wy + outerR + halfSpan) * invMPerPx));

    const isLarge = cr.radiusM >= 50; // >100m diameter -> flatter floor + slumped walls
    const rimBlend = cr.age < 0.25 ? 0.92 : cr.age < 0.65 ? 0.7 : 0.45;
    const invR = 1 / cr.radiusM;

    for (let py = minY; py <= maxY; py++) {
      const wy = (py + 0.5) * mPerPx - halfSpan;
      const dy = wy - cr.wy;
      const row = py * size;
      for (let px = minX; px <= maxX; px++) {
        const wx = (px + 0.5) * mPerPx - halfSpan;
        const dx = wx - cr.wx;

        // Slight ellipticity (5-10%)
        const rx = (dx * cr.cosRot + dy * cr.sinRot) * cr.ecc;
        const ry = (-dx * cr.sinRot + dy * cr.cosRot) / cr.ecc;
        const dist = Math.hypot(rx, ry);
        if (dist > outerR) continue;

        let u = dist * invR;
        // Organic rim irregularity
        const rimWarp = (valueNoise2D(wx * invR * 2.4, wy * invR * 2.4, cr.seed) - 0.5) * 0.085;
        u = Math.max(0, u + rimWarp);

        const idx = row + px;
        if (u < 1.0) {
          // Inside crater bowl: younger craters cut older rims cleanly
          let bowlProfile: number;
          if (isLarge) {
            // Flatter floor + slumped inner terrace wall
            const floor = u < 0.42 ? -1.0 : -1.0 + Math.pow((u - 0.42) / 0.58, 2.2);
            const terrace = Math.sin(u * Math.PI * 5.0) * 0.025 * Math.max(0, u - 0.45);
            bowlProfile = floor + terrace;
          } else {
            const p = cr.age < 0.25 ? 2.1 : cr.age < 0.65 ? 2.5 : 3.0;
            bowlProfile = Math.pow(u, p) - 1.0;
          }
          const targetH = bowlProfile * cr.depthM + Math.pow(u, 4.0) * cr.rimHeightM;
          height[idx] = height[idx] * (1 - rimBlend * (1 - u * 0.45)) + targetH;
          if (cr.age < 0.25 && u > 0.72) {
            // Fresh exposed inner rim wall is slightly brighter
            albedoDelta[idx] += (0.25 - cr.age) * 0.35 * (u - 0.72);
          }
        } else {
          // Outer rim & ejecta blanket
          const t = u - 1.0;
          const rimH = cr.rimHeightM * Math.exp(-t * t * 14.0);
          height[idx] += rimH;

          // Bright ejecta halo for fresh craters + rare bright radial streaks
          if (cr.age < 0.28 && t < 1.35) {
            let halo = (0.28 - cr.age) * 0.24 * Math.exp(-t * 2.6);
            if (cr.ejectaRays) {
              const ang = Math.atan2(ry, rx);
              const ray = Math.pow(Math.max(0, Math.sin(ang * 7.0 + cr.seed * 0.01) * Math.cos(ang * 3.0)), 3.0);
              halo += ray * 0.11 * Math.exp(-t * 1.1);
            }
            albedoDelta[idx] += halo;
          }
        }
      }
    }
  }

  // Stamp surrounding boulders (small crisp rock mounds with sunlit highlight)
  for (let bi = 0; bi < boulders.length; bi++) {
    const b = boulders[bi];
    const rPx = b.radiusM * invMPerPx;
    if (rPx < 0.45) continue;
    const rad = Math.ceil(rPx * 1.4);
    const cx = Math.round((b.wx + halfSpan) * invMPerPx);
    const cy = Math.round((b.wy + halfSpan) * invMPerPx);
    if (cx < -rad || cx >= size + rad || cy < -rad || cy >= size + rad) continue;

    for (let dy = -rad; dy <= rad; dy++) {
      const py = cy + dy;
      if (py < 0 || py >= size) continue;
      const row = py * size;
      for (let dx = -rad; dx <= rad; dx++) {
        const px = cx + dx;
        if (px < 0 || px >= size) continue;
        const d = Math.hypot(dx, dy) / Math.max(0.6, rPx);
        if (d >= 1.0) continue;
        const dome = (1.0 - d * d) * b.heightM;
        height[row + px] += dome;
        albedoDelta[row + px] += (1.0 - d) * 0.08;
      }
    }
  }
}

/**
 * Physical lunar lighting: low-incidence Lommel-Seeliger/Lambert high-contrast response,
 * 12-step horizon ray-marching for hard-edged cast shadows, slope-dependent albedo,
 * zero ambient fill, and subtle hash dithering.
 */
function shadeHeightToRgba(
  height: Float32Array,
  albedoDelta: Float32Array,
  size: number,
  mPerPx: number,
  sunAzimuthDeg: number,
  sunIncidenceDeg: number,
  targetMean: number,
  targetStd: number,
  hueRgb: [number, number, number],
  seed: number
): { rgba: Uint8ClampedArray; lum: Float32Array } {
  const azRad = (sunAzimuthDeg * Math.PI) / 180;
  // Low incidence (60-75 deg from vertical) is what makes lunar terrain read as real
  const incRad = (Math.max(60, Math.min(76, sunIncidenceDeg)) * Math.PI) / 180;
  const sinInc = Math.sin(incRad);
  const lx = Math.sin(azRad) * sinInc;
  const ly = Math.cos(azRad) * sinInc;
  const lz = Math.cos(incRad);

  // Unit horizontal ray direction toward the sun for horizon shadow scan
  const rayDirX = Math.sin(azRad);
  const rayDirY = Math.cos(azRad);
  const tanElev = lz / Math.max(0.05, sinInc);
  // 12 exponentially spaced ray-march steps for crisp crater & boulder shadows
  const marchSteps = [1, 2, 3, 4.5, 6, 8, 10.5, 13.5, 17, 21, 26, 32];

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
      const idx = row + x;
      const h0 = height[idx];
      const dzdx = (height[row + x1] - height[row + x0]) * inv2d;
      const dzdy = (height[y1 * size + x] - height[y0 * size + x]) * inv2d;
      const slopeMag = Math.hypot(dzdx, dzdy);
      const invLen = 1 / Math.hypot(dzdx, dzdy, 1);
      const nx = -dzdx * invLen;
      const ny = -dzdy * invLen;
      const nz = invLen;
      const ndl = Math.max(0, nx * lx + ny * ly + nz * lz);

      // Short horizon-scan ray-march for hard-edged cast shadows
      let shadow = 1.0;
      if (ndl > 0.005) {
        for (let si = 0; si < marchSteps.length; si++) {
          const s = marchSteps[si];
          const sx = Math.round(x + rayDirX * s);
          const sy = Math.round(y + rayDirY * s);
          if (sx < 0 || sx >= size || sy < 0 || sy >= size) break;
          const dh = height[sy * size + sx] - h0;
          const rayH = s * mPerPx * tanElev;
          if (dh > rayH) {
            // Hard-edged lunar shadow with crisp penumbra
            const excess = (dh - rayH) / Math.max(0.25, mPerPx * 0.45);
            shadow = Math.min(shadow, Math.max(0.0, 1.0 - excess));
            if (shadow <= 0.02) {
              shadow = 0.0;
              break;
            }
          }
        }
      } else {
        shadow = 0.0;
      }

      // Flat high-contrast lunar Lommel-Seeliger/Lambert response, no ambient fill
      const ls = ndl / (ndl + 0.30);
      // Slope-dependent albedo (steeper sun-facing walls slightly brighter)
      const slopeTint = 1.0 + Math.min(0.22, slopeMag * 0.25) * (ndl > 0.2 ? 1.0 : -0.6);
      const al = Math.max(0.55, Math.min(1.45, (1.0 + albedoDelta[idx]) * slopeTint));
      const shade = (0.04 + 0.96 * ls * shadow) * al;
      raw[idx] = shade;
      sum += shade;
      sumSq += shade * shade;
    }
  }

  const n = size * size;
  const mean = sum / n;
  const std = Math.sqrt(Math.max(1e-5, sumSq / n - mean * mean));
  const gain = Math.max(0.3, Math.min(2.8, targetStd / std));

  const lumOut = new Float32Array(n);
  const rgba = new Uint8ClampedArray(n * 4);
  for (let i = 0; i < n; i++) {
    const dither = (hash2i(i & 1023, i >> 10, seed) - 0.5) * (1.4 / 255);
    const lum = Math.max(0.02, Math.min(0.97, targetMean + (raw[i] - mean) * gain + dither));
    lumOut[i] = lum;
    const idx = i * 4;
    rgba[idx] = Math.round(Math.min(255, lum * hueRgb[0] * 255));
    rgba[idx + 1] = Math.round(Math.min(255, lum * hueRgb[1] * 255));
    rgba[idx + 2] = Math.round(Math.min(255, lum * hueRgb[2] * 255));
    rgba[idx + 3] = 255;
  }
  return { rgba, lum: lumOut };
}

/**
 * 4-band Laplacian pyramid blend of the real tile into the synthetic inner context patch.
 * Low frequencies blend over ~40% of footprint width; high frequencies over ~6% with a
 * noise-warped irregular contour. Interior of the real tile stays 100% true pixel data.
 */
function laplacianMultibandBlend(
  synthLum: Float32Array,
  tileLum: Float32Array,
  tileW: number,
  tileH: number,
  innerSize: number,
  innerScale: number,
  hueRgb: [number, number, number],
  seed: number
): Uint8ClampedArray {
  const n = innerSize * innerSize;
  const tileFull = new Float32Array(n);
  const mask0 = new Float32Array(n);

  // Real tile occupies the central [0.5 - halfFrac .. 0.5 + halfFrac] of the inner patch
  const halfFrac = 0.5 / innerScale;
  const startPx = (0.5 - halfFrac) * innerSize;
  const spanPx = (2 * halfFrac) * innerSize;
  const invSpan = 1 / Math.max(1, spanPx);

  // Fill tileFull by bilinearly sampling the real tile inside its box and clamping border outward
  // so coarse Gaussian blurs never bleed zeros across the seam.
  for (let py = 0; py < innerSize; py++) {
    const vRaw = (py - startPx) * invSpan;
    const vClamped = Math.max(0, Math.min(1, vRaw));
    const ty = vClamped * (tileH - 1);
    const ty0 = Math.floor(ty);
    const ty1 = Math.min(tileH - 1, ty0 + 1);
    const fy = ty - ty0;

    const row = py * innerSize;
    for (let px = 0; px < innerSize; px++) {
      const uRaw = (px - startPx) * invSpan;
      const uClamped = Math.max(0, Math.min(1, uRaw));
      const tx = uClamped * (tileW - 1);
      const tx0 = Math.floor(tx);
      const tx1 = Math.min(tileW - 1, tx0 + 1);
      const fx = tx - tx0;

      const s00 = tileLum[ty0 * tileW + tx0];
      const s10 = tileLum[ty0 * tileW + tx1];
      const s01 = tileLum[ty1 * tileW + tx0];
      const s11 = tileLum[ty1 * tileW + tx1];
      const val = s00 * (1 - fx) * (1 - fy) + s10 * fx * (1 - fy) + s01 * (1 - fx) * fy + s11 * fx * fy;
      tileFull[row + px] = val;

      // Noise-warped irregular footprint mask (never a straight rectangle)
      const warp = (valueNoise2D(uRaw * 5.5 + 3.1, vRaw * 5.5 + 7.4, seed ^ 0x45d9f3b) - 0.5) * 0.085;
      const du = Math.min(uRaw, 1 - uRaw) + warp;
      const dv = Math.min(vRaw, 1 - vRaw) + warp;
      const dEdge = Math.min(du, dv);
      // Slight corner rounding
      const cx = (uRaw - 0.5) * 2;
      const cy = (vRaw - 0.5) * 2;
      const corner = Math.pow(Math.abs(cx), 3.0) + Math.pow(Math.abs(cy), 3.0);
      mask0[row + px] = dEdge > 0.025 && corner < 1.05 ? 1.0 : 0.0;
    }
  }

  // 4-band radii relative to tile footprint width in inner patch pixels:
  // r0 (~3% radius -> ~6% feather) for high freq, r1 (~10%) mid, r2 (~22% radius -> ~40% feather) low freq
  const r0 = Math.max(2, Math.round(spanPx * 0.028));
  const r1 = Math.max(5, Math.round(spanPx * 0.095));
  const r2 = Math.max(12, Math.round(spanPx * 0.21));

  const tG1 = gaussianApproxBlur(tileFull, innerSize, innerSize, r0);
  const tG2 = gaussianApproxBlur(tG1, innerSize, innerSize, r1);
  const tG3 = gaussianApproxBlur(tG2, innerSize, innerSize, r2);

  const sG1 = gaussianApproxBlur(synthLum, innerSize, innerSize, r0);
  const sG2 = gaussianApproxBlur(sG1, innerSize, innerSize, r1);
  const sG3 = gaussianApproxBlur(sG2, innerSize, innerSize, r2);

  const m0 = gaussianApproxBlur(mask0, innerSize, innerSize, r0);
  const m1 = gaussianApproxBlur(m0, innerSize, innerSize, r1);
  const m2 = gaussianApproxBlur(m1, innerSize, innerSize, r2);

  const rgba = new Uint8ClampedArray(n * 4);
  for (let i = 0; i < n; i++) {
    const tL0 = tileFull[i] - tG1[i];
    const tL1 = tG1[i] - tG2[i];
    const tL2 = tG2[i] - tG3[i];
    const tL3 = tG3[i];

    const sL0 = synthLum[i] - sG1[i];
    const sL1 = sG1[i] - sG2[i];
    const sL2 = sG2[i] - sG3[i];
    const sL3 = sG3[i];

    const w0 = m0[i];
    const w1 = m1[i];
    const w2 = m2[i];

    const lum = Math.max(
      0.015,
      Math.min(
        0.97,
        (tL0 * w0 + sL0 * (1 - w0)) +
          (tL1 * w1 + sL1 * (1 - w1)) +
          (tL2 * w2 + sL2 * (1 - w2)) +
          (tL3 * w2 + sL3 * (1 - w2))
      )
    );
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
  const { lum: tileLum, stats } = estimateTileSpectrum(tileRgba, req.tileWidthPx, req.tileHeightPx);

  const footSpanM = Math.max(req.tileWidthM, req.tileHeightM, 80);
  const innerSpanM = footSpanM * innerScale;
  const outerSpanM = footSpanM * outerScale;

  // Shared world-metric crater & boulder population across both LOD rings
  const craters = generateCraterPopulation(outerSpanM, seed);
  const boulders = generateBoulderField(
    innerSpanM,
    req.tileWidthM,
    req.tileHeightM,
    req.boulderCount,
    req.boulders,
    craters,
    seed
  );

  const innerH = buildSpectrumMatchedRegolith(innerSize, innerSpanM, seed, stats.spectralSlope);
  const innerAlbedo = new Float32Array(innerSize * innerSize);
  stampCratersAndBoulders(innerH, innerAlbedo, innerSize, innerSpanM, craters, boulders);

  const outerH = buildSpectrumMatchedRegolith(outerSize, outerSpanM, seed, stats.spectralSlope);
  const outerAlbedo = new Float32Array(outerSize * outerSize);
  stampCratersAndBoulders(outerH, outerAlbedo, outerSize, outerSpanM, craters, []);

  const innerShaded = shadeHeightToRgba(
    innerH,
    innerAlbedo,
    innerSize,
    innerSpanM / innerSize,
    req.sunAzimuthDeg,
    req.sunIncidenceDeg,
    stats.borderMean,
    stats.std,
    req.baseHueRgb,
    seed ^ 0x517cc1b7
  );
  const outerShaded = shadeHeightToRgba(
    outerH,
    outerAlbedo,
    outerSize,
    outerSpanM / outerSize,
    req.sunAzimuthDeg,
    req.sunIncidenceDeg,
    stats.borderMean * 0.72 + req.baseMeanLum * 0.28,
    stats.std * 0.92,
    req.baseHueRgb,
    seed ^ 0x9e3779b9
  );

  // Laplacian multiband blend of the real tile directly into the inner context patch
  const blendedInnerRgba = laplacianMultibandBlend(
    innerShaded.lum,
    tileLum,
    req.tileWidthPx,
    req.tileHeightPx,
    innerSize,
    innerScale,
    req.baseHueRgb,
    seed
  );

  const bakeMs = (typeof performance !== "undefined" ? performance.now() : Date.now()) - t0;
  return {
    requestId: req.requestId,
    imageId: req.imageId,
    innerSize,
    outerSize,
    innerScale,
    outerScale,
    innerRgba: blendedInnerRgba.buffer as ArrayBuffer,
    outerRgba: outerShaded.rgba.buffer as ArrayBuffer,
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
