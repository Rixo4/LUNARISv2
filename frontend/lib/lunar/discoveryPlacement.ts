/**
 * Display-only placement resolver for Discovery Mode (Round 2).
 * Tiers:
 *   1. registered   - real stored footprint from backend localization
 *   2. approximate  - online NASA PDS ODE LROC NAC product centroid lookup (cached in IndexedDB `lunaris.geoLookup.v1`)
 *   3. illustrative - deterministic hashed offset (1-3 km from nearest registered tile, or near-side hash)
 *
 * Strictly display-only: never written to analysis data, stores, exports, or reports.
 */

import { LUNAR_RADIUS_M, normalizeLonEast180 } from "@/lib/lunar/coordinates";
import type { RegisteredDiscoveryRecord } from "@/lib/lunar/discoveryLocalization";
import { hashString32 } from "@/lib/lunar/discoveryTerrainWorker";

export type PlacementTier = "registered" | "approximate" | "illustrative";

export interface CatalogLookupCacheEntry {
  productToken: string;
  found: boolean;
  centerLonDeg: number | null;
  centerLatDeg: number | null;
  gsdMPerPx: number | null;
  fetchedAtUtc: string;
}

export interface UnlocatedAtlasInput {
  datasetId: string;
  name: string;
  analysisId: string | null;
  widthPx: number | null;
  heightPx: number | null;
  createdUtc: string;
  previewUrl: string | null;
}

export interface DisplayPlacementResult {
  record: RegisteredDiscoveryRecord;
  placementTier: PlacementTier;
  catalogProductToken?: string;
}

const IDB_NAME = "lunaris.geoLookup.v1";
const IDB_STORE = "ode_lookups";
const LROC_TOKEN_RE = /\b(M\d{9})\b|(M\d{9})/i;

// In-memory mirror prevents duplicate fetches within the same session
const sessionLookupCache = new Map<string, Promise<CatalogLookupCacheEntry | null>>();

export function extractLrocProductToken(text: string | null | undefined): string | null {
  if (!text) return null;
  const m = LROC_TOKEN_RE.exec(text);
  if (!m) return null;
  return (m[1] || m[2] || "").toUpperCase() || null;
}

function openLookupDb(): Promise<IDBDatabase | null> {
  if (typeof indexedDB === "undefined") return Promise.resolve(null);
  return new Promise((resolve) => {
    try {
      const req = indexedDB.open(IDB_NAME, 1);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(IDB_STORE)) {
          db.createObjectStore(IDB_STORE, { keyPath: "productToken" });
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => resolve(null);
    } catch {
      resolve(null);
    }
  });
}

async function readIdbCache(token: string): Promise<CatalogLookupCacheEntry | null> {
  const db = await openLookupDb();
  if (!db) return null;
  return new Promise((resolve) => {
    try {
      const tx = db.transaction(IDB_STORE, "readonly");
      const req = tx.objectStore(IDB_STORE).get(token);
      req.onsuccess = () => resolve((req.result as CatalogLookupCacheEntry) ?? null);
      req.onerror = () => resolve(null);
    } catch {
      resolve(null);
    }
  });
}

async function writeIdbCache(entry: CatalogLookupCacheEntry): Promise<void> {
  const db = await openLookupDb();
  if (!db) return;
  return new Promise((resolve) => {
    try {
      const tx = db.transaction(IDB_STORE, "readwrite");
      tx.objectStore(IDB_STORE).put(entry);
      tx.oncomplete = () => resolve();
      tx.onerror = () => resolve();
    } catch {
      resolve();
    }
  });
}

/**
 * Query NASA PDS Geosciences Node ODE REST API (live2) for an LROC NAC product's
 * published footprint centroid. Strict 3 s timeout, silent skip when offline.
 */
export async function lookupLrocCatalogCentroid(
  productToken: string,
  timeoutMs = 3000
): Promise<CatalogLookupCacheEntry | null> {
  const token = productToken.toUpperCase();
  const inFlight = sessionLookupCache.get(token);
  if (inFlight) return inFlight;

  const task = (async (): Promise<CatalogLookupCacheEntry | null> => {
    const cached = await readIdbCache(token);
    if (cached) return cached;

    if (typeof navigator !== "undefined" && navigator.onLine === false) {
      return null;
    }

    for (const pt of ["CDRNAC4", "EDRNAC4"]) {
      const url =
        `https://oderest.rsl.wustl.edu/live2/?query=product&results=cmf&output=JSON` +
        `&target=moon&ihid=LRO&iid=LROC&pt=${pt}&pdsid=*${encodeURIComponent(token)}*`;
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), timeoutMs);
      try {
        const resp = await fetch(url, {
          method: "GET",
          mode: "cors",
          signal: controller.signal,
        });
        clearTimeout(timer);
        if (!resp.ok) continue;
        const data = (await resp.json()) as {
          ODEResults?: {
            Products?: {
              Product?: Record<string, unknown> | Array<Record<string, unknown>>;
            };
          };
        };
        const rawProd = data?.ODEResults?.Products?.Product;
        const prod = Array.isArray(rawProd) ? rawProd[0] : rawProd;
        if (!prod) continue;

        const cLat = Number(prod.Center_latitude);
        const cLonRaw = Number(prod.Center_longitude);
        if (!Number.isFinite(cLat) || !Number.isFinite(cLonRaw)) continue;
        const cLon = normalizeLonEast180(cLonRaw);
        const mapRes = Number(prod.Map_resolution);
        const gsdMPerPx =
          Number.isFinite(mapRes) && mapRes > 0
            ? Number(((Math.PI * LUNAR_RADIUS_M) / (180 * mapRes)).toFixed(3))
            : null;

        const entry: CatalogLookupCacheEntry = {
          productToken: token,
          found: true,
          centerLonDeg: Number(cLon.toFixed(5)),
          centerLatDeg: Number(cLat.toFixed(5)),
          gsdMPerPx: gsdMPerPx && gsdMPerPx > 0.1 && gsdMPerPx < 50 ? gsdMPerPx : 0.75,
          fetchedAtUtc: new Date().toISOString(),
        };
        await writeIdbCache(entry);
        return entry;
      } catch {
        clearTimeout(timer);
        // Silent failure: timeout, offline, or CORS -> fall through to illustrative placement
      }
    }

    const miss: CatalogLookupCacheEntry = {
      productToken: token,
      found: false,
      centerLonDeg: null,
      centerLatDeg: null,
      gsdMPerPx: null,
      fetchedAtUtc: new Date().toISOString(),
    };
    await writeIdbCache(miss);
    return miss;
  })();

  sessionLookupCache.set(token, task);
  return task;
}

function buildDisplayRecordAtCenter(params: {
  item: UnlocatedAtlasInput;
  centerLonDeg: number;
  centerLatDeg: number;
  gsdMPerPx: number;
  methodLabel: string;
}): RegisteredDiscoveryRecord {
  const { item, centerLonDeg, centerLatDeg, gsdMPerPx, methodLabel } = params;
  const wPx = item.widthPx && item.widthPx > 0 ? item.widthPx : 500;
  const hPx = item.heightPx && item.heightPx > 0 ? item.heightPx : 500;
  const halfWM = 0.5 * wPx * gsdMPerPx;
  const halfHM = 0.5 * hPx * gsdMPerPx;

  const cosLat = Math.max(0.15, Math.cos((centerLatDeg * Math.PI) / 180));
  const degPerMLat = 180 / (Math.PI * LUNAR_RADIUS_M);
  const degPerMLon = degPerMLat / cosLat;

  const dLon = halfWM * degPerMLon;
  const dLat = halfHM * degPerMLat;
  const w = Number((centerLonDeg - dLon).toFixed(6));
  const e = Number((centerLonDeg + dLon).toFixed(6));
  const s = Number(Math.max(-89, centerLatDeg - dLat).toFixed(6));
  const n = Number(Math.min(89, centerLatDeg + dLat).toFixed(6));

  return {
    id: `disc_unloc_${item.datasetId}`,
    datasetId: item.datasetId,
    datasetName: item.name,
    analysisId: item.analysisId,
    previewUrl: item.previewUrl,
    registration: {
      crsId: "IAU_2015:30100",
      projectionMode: "lunar_georeferenced",
      resolutionMPerPx: gsdMPerPx,
      widthPx: wPx,
      heightPx: hPx,
      boundsLonLatDeg: [w, s, e, n],
      boundsProjectedM: null,
      orientationDeg: 0,
      centerLonDeg: Number(centerLonDeg.toFixed(5)),
      centerLatDeg: Number(centerLatDeg.toFixed(5)),
      footprintGeoJson: {
        type: "Polygon",
        coordinates: [[[w, s], [e, s], [e, n], [w, n], [w, s]]],
      },
      source: "ai_localized",
      methodLabel,
      confidence: 0,
    },
    registeredAtUtc: item.createdUtc,
    visible: true,
  };
}

/**
 * Compute deterministic illustrative placement (1-3 km from nearest registered tile,
 * or deterministic near-side lon/lat if no registered tiles exist).
 */
export function buildIllustrativePlacement(
  item: UnlocatedAtlasInput,
  registeredAnchors: RegisteredDiscoveryRecord[],
  slotIndex = 0
): DisplayPlacementResult {
  const h = hashString32(item.datasetId || item.name);
  let centerLonDeg: number;
  let centerLatDeg: number;

  if (registeredAnchors.length > 0) {
    const anchor = registeredAnchors[h % registeredAnchors.length];
    const distM = 1200 + ((h >>> 8) % 1600); // 1.2 - 2.8 km deterministic offset
    const angleRad = (((h & 0xff) / 256) * Math.PI * 2) + slotIndex * 1.15;
    const cosLat = Math.max(0.15, Math.cos((anchor.registration.centerLatDeg * Math.PI) / 180));
    const degPerMLat = 180 / (Math.PI * LUNAR_RADIUS_M);
    const degPerMLon = degPerMLat / cosLat;

    centerLonDeg = normalizeLonEast180(
      anchor.registration.centerLonDeg + Math.cos(angleRad) * distM * degPerMLon
    );
    centerLatDeg = Math.max(
      -85,
      Math.min(85, anchor.registration.centerLatDeg + Math.sin(angleRad) * distM * degPerMLat)
    );
  } else {
    // Deterministic near-side position if no registered tile exists
    centerLonDeg = -32 + ((h & 0xffff) / 65535) * 64;
    centerLatDeg = -22 + (((h >>> 16) & 0xffff) / 65535) * 44;
  }

  return {
    record: buildDisplayRecordAtCenter({
      item,
      centerLonDeg,
      centerLatDeg,
      gsdMPerPx: 0.75,
      methodLabel: "illustrative_placement",
    }),
    placementTier: "illustrative",
  };
}

/**
 * Resolve display-only placement for an unlocated image:
 *   - tries NASA PDS ODE catalog lookup for M######### LROC NAC tokens (cached in IndexedDB)
 *   - falls back silently to deterministic illustrative placement
 */
export async function resolveDisplayPlacement(
  item: UnlocatedAtlasInput,
  registeredAnchors: RegisteredDiscoveryRecord[],
  slotIndex = 0
): Promise<DisplayPlacementResult> {
  const token = extractLrocProductToken(item.name) ?? extractLrocProductToken(item.datasetId);
  if (token) {
    const lookup = await lookupLrocCatalogCentroid(token, 3000);
    if (lookup && lookup.found && lookup.centerLonDeg != null && lookup.centerLatDeg != null) {
      return {
        record: buildDisplayRecordAtCenter({
          item,
          centerLonDeg: lookup.centerLonDeg,
          centerLatDeg: lookup.centerLatDeg,
          gsdMPerPx: lookup.gsdMPerPx ?? 0.75,
          methodLabel: "ode_catalog_approximate",
        }),
        placementTier: "approximate",
        catalogProductToken: token,
      };
    }
  }
  return buildIllustrativePlacement(item, registeredAnchors, slotIndex);
}
