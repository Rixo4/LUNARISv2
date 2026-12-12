/**
 * LUNARIS V3.1 Planetary Moon (IAU_2015:30100) Coordinate Transformation Engine
 * Locked Spherical Radius R = 1,737,400.0 m, Planetocentric Latitude, East-Positive Longitude [-180, 180).
 * Never uses Earth WGS84 or Earth Web Mercator (EPSG:3857).
 */

export const LUNAR_RADIUS_M = 1_737_400.0;
export const LUNAR_CRS_ID = "IAU_2015:30100";

export const APOLLO17_REFERENCE_CRS = {
  crsId: LUNAR_CRS_ID,
  radiusM: LUNAR_RADIUS_M,
  centralMeridianDeg: 180.0,
  standardParallel1Deg: 20.0,
  boundsProjectedM: [-4252458.0, 612000.0, -4251954.0, 612504.0] as [number, number, number, number],
  boundsLonLatDeg: [30.762821, 20.182466, 30.780508, 20.199087] as [number, number, number, number],
  centerLonLatDeg: [30.771665, 20.190777] as [number, number],
};

export interface EquirectangularSpec {
  radiusM?: number;
  centralMeridianDeg?: number;
  standardParallel1Deg?: number;
  falseEastingM?: number;
  falseNorthingM?: number;
}

const DEG2RAD = Math.PI / 180.0;
const RAD2DEG = 180.0 / Math.PI;

/** Normalize East-positive longitude into [-180, 180). */
export function normalizeLonEast180(lonDeg: number): number {
  if (!Number.isFinite(lonDeg)) {
    throw new RangeError(`Non-finite longitude: ${lonDeg}`);
  }
  let v = ((lonDeg + 180.0) % 360.0 + 360.0) % 360.0 - 180.0;
  if (Object.is(v, -0) || Math.abs(v - 180.0) < 1e-12) {
    v = -180.0;
  }
  return v;
}

/** Normalize East-positive longitude into [0, 360). */
export function normalizeLonEast360(lonDeg: number): number {
  if (!Number.isFinite(lonDeg)) {
    throw new RangeError(`Non-finite longitude: ${lonDeg}`);
  }
  const v = ((lonDeg % 360.0) + 360.0) % 360.0;
  return v >= 360.0 ? 0.0 : v;
}

/** Validate finite lunar geographic coordinates [-180, 180), [-90, 90]. */
export function isValidLunarLonLat(lonDeg: number, latDeg: number): boolean {
  return Number.isFinite(lonDeg) && Number.isFinite(latDeg) && latDeg >= -90.0 && latDeg <= 90.0;
}

/** Forward Spherical Equirectangular projection matching PROJ +proj=eqc on Moon. */
export function lonLatToProjectedEquirectangular(
  lonDeg: number,
  latDeg: number,
  spec: EquirectangularSpec = {}
): [number, number] {
  if (!isValidLunarLonLat(lonDeg, latDeg)) {
    throw new RangeError(`Invalid lunar coordinates (${lonDeg}, ${latDeg})`);
  }
  const R = spec.radiusM ?? LUNAR_RADIUS_M;
  const lon0 = spec.centralMeridianDeg ?? 180.0;
  const latTs = spec.standardParallel1Deg ?? 20.0;
  const fe = spec.falseEastingM ?? 0.0;
  const fn = spec.falseNorthingM ?? 0.0;

  const dLonRad = normalizeLonEast180(lonDeg - lon0) * DEG2RAD;
  const latRad = latDeg * DEG2RAD;
  const x = R * Math.cos(latTs * DEG2RAD) * dLonRad + fe;
  const y = R * latRad + fn;
  return [x, y];
}

/** Inverse Spherical Equirectangular projection back to planetocentric [-180, 180) East-positive lon/lat. */
export function projectedEquirectangularToLonLat(
  xM: number,
  yM: number,
  spec: EquirectangularSpec = {}
): [number, number] {
  if (!Number.isFinite(xM) || !Number.isFinite(yM)) {
    throw new RangeError(`Non-finite projected coordinates (${xM}, ${yM})`);
  }
  const R = spec.radiusM ?? LUNAR_RADIUS_M;
  const lon0 = spec.centralMeridianDeg ?? 180.0;
  const latTs = spec.standardParallel1Deg ?? 20.0;
  const fe = spec.falseEastingM ?? 0.0;
  const fn = spec.falseNorthingM ?? 0.0;

  const cosTs = Math.cos(latTs * DEG2RAD);
  if (Math.abs(cosTs) < 1e-9) {
    throw new RangeError(`Invalid equirectangular standard_parallel_1=${latTs}`);
  }
  const latDeg = ((yM - fn) / R) * RAD2DEG;
  const lonDeg = normalizeLonEast180(lon0 + ((xM - fe) / (R * cosTs)) * RAD2DEG);
  return [lonDeg, latDeg];
}

/** Great-circle surface distance on spherical Moon (R = 1,737,400 m). */
export function lunarGeodesicDistanceM(
  lat1Deg: number,
  lon1Deg: number,
  lat2Deg: number,
  lon2Deg: number,
  radiusM: number = LUNAR_RADIUS_M
): number {
  const phi1 = lat1Deg * DEG2RAD;
  const phi2 = lat2Deg * DEG2RAD;
  const dPhi = (lat2Deg - lat1Deg) * DEG2RAD;
  const dLam = normalizeLonEast180(lon2Deg - lon1Deg) * DEG2RAD;
  const sinDPhi = Math.sin(dPhi * 0.5);
  const sinDLam = Math.sin(dLam * 0.5);
  const a = sinDPhi * sinDPhi + Math.cos(phi1) * Math.cos(phi2) * sinDLam * sinDLam;
  return 2.0 * radiusM * Math.asin(Math.min(1.0, Math.sqrt(Math.max(0.0, a))));
}

/** Convert planetocentric lunar lon/lat/height into 3D Moon-centered Cartesian (x, y, z) metres. */
export function lunarLonLatToCartesianM(
  lonDeg: number,
  latDeg: number,
  heightM = 0.0,
  radiusM: number = LUNAR_RADIUS_M
): [number, number, number] {
  const r = radiusM + heightM;
  const lam = lonDeg * DEG2RAD;
  const phi = latDeg * DEG2RAD;
  const cosPhi = Math.cos(phi);
  return [r * cosPhi * Math.cos(lam), r * cosPhi * Math.sin(lam), r * Math.sin(phi)];
}

/** Convert 3D Moon-centered Cartesian (x, y, z) metres back to planetocentric [-180, 180) lon/lat/height. */
export function cartesianToLunarLonLatM(
  xM: number,
  yM: number,
  zM: number,
  radiusM: number = LUNAR_RADIUS_M
): [number, number, number] {
  const r = Math.hypot(xM, yM, zM);
  if (r <= 1e-6) {
    throw new RangeError("Zero Cartesian vector cannot convert to lunar lon/lat.");
  }
  const latDeg = Math.asin(Math.max(-1.0, Math.min(1.0, zM / r))) * RAD2DEG;
  const lonDeg = normalizeLonEast180(Math.atan2(yM, xM) * RAD2DEG);
  return [lonDeg, latDeg, r - radiusM];
}

/** Raster pixel <-> projected metres matching AREA_OR_POINT="Area" north-up bounds. */
export function pixelToProjectedCorner(
  pxX: number,
  pxY: number,
  widthPx: number,
  heightPx: number,
  boundsProjectedM: [number, number, number, number]
): [number, number] {
  const [xmin, ymin, xmax, ymax] = boundsProjectedM;
  const xM = xmin + (pxX / widthPx) * (xmax - xmin);
  const yM = ymax - (pxY / heightPx) * (ymax - ymin);
  return [xM, yM];
}

export function projectedToPixelCorner(
  xM: number,
  yM: number,
  widthPx: number,
  heightPx: number,
  boundsProjectedM: [number, number, number, number]
): [number, number] {
  const [xmin, ymin, xmax, ymax] = boundsProjectedM;
  const pxX = ((xM - xmin) / (xmax - xmin)) * widthPx;
  const pxY = ((ymax - yM) / (ymax - ymin)) * heightPx;
  return [pxX, pxY];
}

/** Unwrap antimeridian-crossing polygon rings smoothly for 2D rendering. */
export function unwrapAntimeridianRing(ringLonLat: Array<[number, number]>): Array<[number, number]> {
  if (ringLonLat.length === 0) return [];
  const out: Array<[number, number]> = [[normalizeLonEast180(ringLonLat[0][0]), ringLonLat[0][1]]];
  for (let i = 1; i < ringLonLat.length; i++) {
    const prevLon = out[i - 1][0];
    let curLon = normalizeLonEast180(ringLonLat[i][0]);
    const diff = curLon - prevLon;
    if (diff > 180.0) curLon -= 360.0;
    else if (diff < -180.0) curLon += 360.0;
    out.push([curLon, ringLonLat[i][1]]);
  }
  return out;
}
