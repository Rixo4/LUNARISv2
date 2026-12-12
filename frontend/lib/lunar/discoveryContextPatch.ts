/**
 * Main-thread manager for the Discovery Mode Web Worker context-patch bakery.
 * Maintains a strict LRU cache (max 4 tiles), converts baked ArrayBuffers into
 * canvas textures, and falls back silently if Workers are unavailable or time out.
 */

import {
  bakeContextPatchSync,
  type ContextPatchRequest,
  type ContextPatchResult,
  type WorkerBoulderInput,
} from "@/lib/lunar/discoveryTerrainWorker";

export interface BakedContextPatch {
  imageId: string;
  innerUrl: string;
  outerUrl: string;
  innerScale: number;
  outerScale: number;
  spectralSlope: number;
  bakeMs: number;
}

const MAX_LRU_ENTRIES = 4;
const WORKER_TIMEOUT_MS = 6000;

class DiscoveryContextPatchManager {
  private worker: Worker | null = null;
  private workerBroken = false;
  private nextReqId = 1;
  private pending = new Map<
    number,
    {
      resolve: (res: ContextPatchResult | null) => void;
      timer: ReturnType<typeof setTimeout>;
    }
  >();
  private lru = new Map<string, BakedContextPatch>();
  private inFlight = new Map<string, Promise<BakedContextPatch | null>>();

  private ensureWorker(): Worker | null {
    if (this.workerBroken || typeof window === "undefined" || typeof Worker === "undefined") {
      return null;
    }
    if (!this.worker) {
      try {
        const w = new Worker(new URL("./discoveryTerrainWorker.ts", import.meta.url), {
          type: "module",
        });
        w.onmessage = (ev: MessageEvent<ContextPatchResult & { error?: string }>) => {
          const data = ev.data;
          const slot = this.pending.get(data.requestId);
          if (!slot) return;
          clearTimeout(slot.timer);
          this.pending.delete(data.requestId);
          if (data.error) {
            slot.resolve(null);
          } else {
            slot.resolve(data);
          }
        };
        w.onerror = () => {
          this.workerBroken = true;
          this.flushPendingNull();
          this.worker?.terminate();
          this.worker = null;
        };
        this.worker = w;
      } catch {
        this.workerBroken = true;
        return null;
      }
    }
    return this.worker;
  }

  private flushPendingNull() {
    for (const [, slot] of this.pending) {
      clearTimeout(slot.timer);
      slot.resolve(null);
    }
    this.pending.clear();
  }

  private async rgbaToBlobUrl(buffer: ArrayBuffer, size: number): Promise<string> {
    const canvas = document.createElement("canvas");
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext("2d");
    if (ctx) {
      const imgData = new ImageData(new Uint8ClampedArray(buffer), size, size);
      ctx.putImageData(imgData, 0, 0);
    }
    return new Promise<string>((resolve) => {
      canvas.toBlob(
        (blob) => {
          if (blob) {
            resolve(URL.createObjectURL(blob));
          } else {
            resolve(canvas.toDataURL("image/png"));
          }
        },
        "image/png"
      );
    });
  }

  private touchLru(key: string, entry: BakedContextPatch) {
    this.lru.delete(key);
    this.lru.set(key, entry);
    while (this.lru.size > MAX_LRU_ENTRIES) {
      const oldestKey = this.lru.keys().next().value;
      if (!oldestKey) break;
      const old = this.lru.get(oldestKey);
      if (old) {
        if (old.innerUrl.startsWith("blob:")) URL.revokeObjectURL(old.innerUrl);
        if (old.outerUrl.startsWith("blob:")) URL.revokeObjectURL(old.outerUrl);
      }
      this.lru.delete(oldestKey);
    }
  }

  getCached(cacheKey: string): BakedContextPatch | null {
    const hit = this.lru.get(cacheKey);
    if (!hit) return null;
    this.lru.delete(cacheKey);
    this.lru.set(cacheKey, hit);
    return hit;
  }

  async bakePatch(params: {
    imageId: string;
    tileImg: HTMLImageElement;
    tileWidthM: number;
    tileHeightM: number;
    gsdMPerPx: number;
    sunAzimuthDeg: number;
    sunIncidenceDeg: number;
    baseMeanLum: number;
    baseHueRgb: [number, number, number];
    boulderCount: number;
    boulders: WorkerBoulderInput[];
  }): Promise<BakedContextPatch | null> {
    if (typeof document === "undefined") return null;

    const cacheKey = `${params.imageId}|${params.boulderCount}|${Math.round(params.sunAzimuthDeg)}`;
    const cached = this.getCached(cacheKey);
    if (cached) return cached;

    const existingFlight = this.inFlight.get(cacheKey);
    if (existingFlight) return existingFlight;

    const promise = (async (): Promise<BakedContextPatch | null> => {
      // Extract tile RGBA on a small offscreen canvas (<= 512px) for fast zero-copy transfer
      const natW = params.tileImg.naturalWidth || params.tileImg.width || 256;
      const natH = params.tileImg.naturalHeight || params.tileImg.height || 256;
      const maxDim = 512;
      const scale = Math.min(1, maxDim / Math.max(natW, natH));
      const tw = Math.max(32, Math.round(natW * scale));
      const th = Math.max(32, Math.round(natH * scale));

      const tmpCanvas = document.createElement("canvas");
      tmpCanvas.width = tw;
      tmpCanvas.height = th;
      const ctx = tmpCanvas.getContext("2d");
      if (!ctx) return null;
      ctx.drawImage(params.tileImg, 0, 0, tw, th);
      let imgData: ImageData;
      try {
        imgData = ctx.getImageData(0, 0, tw, th);
      } catch {
        return null;
      }

      const requestId = this.nextReqId++;
      const tileBuf = imgData.data.buffer.slice(0);
      const worker = this.ensureWorker();

      let res: ContextPatchResult | null = null;
      if (worker) {
        const req: ContextPatchRequest = {
          requestId,
          imageId: params.imageId,
          tileWidthPx: tw,
          tileHeightPx: th,
          tileRgba: tileBuf,
          tileWidthM: params.tileWidthM,
          tileHeightM: params.tileHeightM,
          gsdMPerPx: params.gsdMPerPx,
          sunAzimuthDeg: params.sunAzimuthDeg,
          sunIncidenceDeg: params.sunIncidenceDeg,
          baseMeanLum: params.baseMeanLum,
          baseHueRgb: params.baseHueRgb,
          boulderCount: params.boulderCount,
          boulders: params.boulders,
          innerScale: 3.0,
          outerScale: 8.0,
          innerSize: 1024,
          outerSize: 512,
        };

        res = await new Promise<ContextPatchResult | null>((resolve) => {
          const timer = setTimeout(() => {
            this.pending.delete(requestId);
            resolve(null);
          }, WORKER_TIMEOUT_MS);
          this.pending.set(requestId, { resolve, timer });
          try {
            worker.postMessage(req, [tileBuf]);
          } catch {
            clearTimeout(timer);
            this.pending.delete(requestId);
            resolve(null);
          }
        });
      }

      // Yielded main-thread fallback if Web Worker was unavailable or failed to load
      if (!res) {
        res = await new Promise<ContextPatchResult | null>((resolve) => {
          setTimeout(() => {
            try {
              const fallbackBuf = imgData.data.buffer.slice(0);
              resolve(
                bakeContextPatchSync({
                  requestId,
                  imageId: params.imageId,
                  tileWidthPx: tw,
                  tileHeightPx: th,
                  tileRgba: fallbackBuf,
                  tileWidthM: params.tileWidthM,
                  tileHeightM: params.tileHeightM,
                  gsdMPerPx: params.gsdMPerPx,
                  sunAzimuthDeg: params.sunAzimuthDeg,
                  sunIncidenceDeg: params.sunIncidenceDeg,
                  baseMeanLum: params.baseMeanLum,
                  baseHueRgb: params.baseHueRgb,
                  boulderCount: params.boulderCount,
                  boulders: params.boulders,
                  innerScale: 3.0,
                  outerScale: 8.0,
                  innerSize: 768,
                  outerSize: 384,
                })
              );
            } catch {
              resolve(null);
            }
          }, 0);
        });
      }

      if (!res) return null;

      const [innerUrl, outerUrl] = await Promise.all([
        this.rgbaToBlobUrl(res.innerRgba, res.innerSize),
        this.rgbaToBlobUrl(res.outerRgba, res.outerSize),
      ]);

      const baked: BakedContextPatch = {
        imageId: res.imageId,
        innerUrl,
        outerUrl,
        innerScale: res.innerScale,
        outerScale: res.outerScale,
        spectralSlope: res.spectralSlope,
        bakeMs: res.bakeMs,
      };
      this.touchLru(cacheKey, baked);
      return baked;
    })().finally(() => {
      this.inFlight.delete(cacheKey);
    });

    this.inFlight.set(cacheKey, promise);
    return promise;
  }

  dispose() {
    this.flushPendingNull();
    this.inFlight.clear();
    for (const entry of this.lru.values()) {
      if (entry.innerUrl.startsWith("blob:")) URL.revokeObjectURL(entry.innerUrl);
      if (entry.outerUrl.startsWith("blob:")) URL.revokeObjectURL(entry.outerUrl);
    }
    this.lru.clear();
    if (this.worker) {
      this.worker.terminate();
      this.worker = null;
    }
  }
}

export const discoveryContextPatchManager = new DiscoveryContextPatchManager();
