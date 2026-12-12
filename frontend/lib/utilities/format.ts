/**
 * Scientific formatting helpers preserving strict null/missing honesty.
 * Missing values are NEVER coerced to "0" or "0.0".
 */

export function formatNullableNumber(
  value: number | null | undefined,
  decimals = 2,
  suffix = "",
  unavailableLabel = "Unavailable"
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return unavailableLabel;
  }
  const formatted = value.toFixed(decimals);
  return suffix ? `${formatted} ${suffix}` : formatted;
}

export function formatHeightHonest(heightM: number | null | undefined): string {
  if (heightM === null || heightM === undefined || !Number.isFinite(heightM)) {
    return "Unavailable (solar geometry missing)";
  }
  return `${heightM.toFixed(2)} m`;
}

export function formatPercent(value: number | null | undefined, decimals = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "Unavailable";
  }
  return `${value.toFixed(decimals)}%`;
}

export function formatLunarLonLat(lonDeg: number | null | undefined, latDeg: number | null | undefined): string {
  if (
    lonDeg === null ||
    lonDeg === undefined ||
    latDeg === null ||
    latDeg === undefined ||
    !Number.isFinite(lonDeg) ||
    !Number.isFinite(latDeg)
  ) {
    return "Image-local (no lunar lon/lat)";
  }
  const latHemi = latDeg >= 0 ? "N" : "S";
  const lonStr = `${lonDeg.toFixed(5)} deg E`;
  const latStr = `${Math.abs(latDeg).toFixed(5)} deg ${latHemi}`;
  return `${latStr}, ${lonStr}`;
}

export function formatProjectedXY(xM: number | null | undefined, yM: number | null | undefined): string {
  if (xM === null || xM === undefined || yM === null || yM === undefined || !Number.isFinite(xM) || !Number.isFinite(yM)) {
    return "Unavailable";
  }
  return `X ${xM.toFixed(1)} m, Y ${yM.toFixed(1)} m`;
}

export function shortHash(sha: string | null | undefined, length = 12): string {
  if (!sha) return "unavailable";
  return sha.slice(0, length);
}
