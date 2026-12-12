/**
 * Client-side seamless geospatial imagery blending for Discovery Mode.
 * Applies resolution-aware edge feathering and localized tonal matching strictly
 * to the visualization texture without altering original uploaded imagery or coordinates.
 */

const _blendedUrlCache = new Map<string, string>();
const _inFlightCache = new Map<string, Promise<string>>();

function smoothstep01(t: number): number {
  const c = Math.max(0, Math.min(1, t));
  return c * c * (3 - 2 * c);
}

export interface SeamlessBlendOptions {
  /** Fraction of min(width, height) feathered at all 4 edges (default 0.14). */
  featherFraction?: number;
  /** Target surrounding lunar basemap luminance [0..255] (default 90 for balanced LROC WAC). */
  targetMeanLum?: number;
}

export async function buildBlendedDiscoveryImageUrl(
  sourceUrl: string,
  options: SeamlessBlendOptions = {}
): Promise<string> {
  if (typeof document === "undefined" || !sourceUrl) return sourceUrl;

  const featherFraction = options.featherFraction ?? 0.14;
  const targetMeanLum = options.targetMeanLum ?? 90;
  const cacheKey = `${sourceUrl}|${featherFraction.toFixed(3)}|${targetMeanLum}`;

  const cached = _blendedUrlCache.get(cacheKey);
  if (cached) return cached;

  const inflight = _inFlightCache.get(cacheKey);
  if (inflight) return inflight;

  const promise = new Promise<string>((resolve) => {
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      try {
        const w = img.naturalWidth || img.width;
        const h = img.naturalHeight || img.height;
        if (w < 8 || h < 8) {
          resolve(sourceUrl);
          return;
        }
        const canvas = document.createElement("canvas");
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext("2d");
        if (!ctx) {
          resolve(sourceUrl);
          return;
        }
        ctx.drawImage(img, 0, 0, w, h);
        const imgData = ctx.getImageData(0, 0, w, h);
        const data = imgData.data;

        const featherPx = Math.max(6, Math.round(Math.min(w, h) * featherFraction));
        const borderBand = Math.max(3, Math.round(Math.min(w, h) * 0.08));

        // Sample outer border luminance & contrast for localized tonal matching
        let sumLum = 0;
        let sumSq = 0;
        let count = 0;
        const step = Math.max(1, Math.floor(Math.min(w, h) / 128));
        for (let y = 0; y < h; y += step) {
          const onYEdge = y < borderBand || y >= h - borderBand;
          for (let x = 0; x < w; x += step) {
            if (!onYEdge && x >= borderBand && x < w - borderBand) continue;
            const idx = (y * w + x) * 4;
            if (data[idx + 3] < 16) continue;
            const lum = 0.299 * data[idx] + 0.587 * data[idx + 1] + 0.114 * data[idx + 2];
            sumLum += lum;
            sumSq += lum * lum;
            count++;
          }
        }

        let gain = 1.0;
        let offset = 0.0;
        if (count > 16) {
          const meanLum = sumLum / count;
          const variance = Math.max(0, sumSq / count - meanLum * meanLum);
          const stdLum = Math.sqrt(variance);
          const targetStd = 34;
          if (stdLum > 6) {
            const rawGain = targetStd / stdLum;
            gain = 1.0 + 0.45 * (Math.max(0.7, Math.min(1.45, rawGain)) - 1.0);
          }
          offset = targetMeanLum - meanLum * gain;
        }

        // Precompute 1D edge-feather ramps + soft radial corner falloff
        const rampX = new Float32Array(w);
        for (let x = 0; x < w; x++) {
          const d = Math.min(x, w - 1 - x) / featherPx;
          rampX[x] = d >= 1 ? 1.0 : smoothstep01(d);
        }
        const rampY = new Float32Array(h);
        for (let y = 0; y < h; y++) {
          const d = Math.min(y, h - 1 - y) / featherPx;
          rampY[y] = d >= 1 ? 1.0 : smoothstep01(d);
        }

        const halfW = w * 0.5;
        const halfH = h * 0.5;

        for (let y = 0; y < h; y++) {
          const ay = rampY[y];
          const ny = (y - halfH) / Math.max(1, halfH);
          const ny2 = ny * ny;
          const rowOff = y * w * 4;
          for (let x = 0; x < w; x++) {
            const idx = rowOff + x * 4;
            const origAlpha = data[idx + 3];
            if (origAlpha === 0) continue;

            const nx = (x - halfW) / Math.max(1, halfW);
            // Soft super-elliptical corner attenuation prevents boxy 90-degree silhouettes
            const r4 = nx * nx * nx * nx + ny2 * ny2;
            const cornerAlpha = r4 <= 0.72 ? 1.0 : smoothstep01((1.05 - Math.sqrt(r4)) / 0.22);
            const featherAlpha = Math.min(rampX[x] * ay, cornerAlpha);

            if (gain !== 1.0 || offset !== 0.0) {
              // Strong tonal match in outer feather band, gentle in interior to keep crisp crater/boulder detail
              const edgeWeight = 0.22 + 0.63 * (1.0 - featherAlpha);
              const g = 1.0 + (gain - 1.0) * edgeWeight;
              const o = offset * edgeWeight;
              data[idx] = Math.max(0, Math.min(255, Math.round(data[idx] * g + o)));
              data[idx + 1] = Math.max(0, Math.min(255, Math.round(data[idx + 1] * g + o)));
              data[idx + 2] = Math.max(0, Math.min(255, Math.round(data[idx + 2] * g + o)));
            }
            data[idx + 3] = Math.round(origAlpha * featherAlpha);
          }
        }

        ctx.putImageData(imgData, 0, 0);
        canvas.toBlob(
          (blob) => {
            if (!blob) {
              resolve(sourceUrl);
              return;
            }
            const blobUrl = URL.createObjectURL(blob);
            _blendedUrlCache.set(cacheKey, blobUrl);
            resolve(blobUrl);
          },
          "image/png"
        );
      } catch {
        resolve(sourceUrl);
      }
    };
    img.onerror = () => resolve(sourceUrl);
    img.src = sourceUrl;
  }).finally(() => {
    _inFlightCache.delete(cacheKey);
  });

  _inFlightCache.set(cacheKey, promise);
  return promise;
}
