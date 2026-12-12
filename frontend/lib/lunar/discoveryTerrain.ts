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
