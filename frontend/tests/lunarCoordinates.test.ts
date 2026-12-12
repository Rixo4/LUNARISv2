import { describe, expect, it } from "vitest";
import {
  APOLLO17_REFERENCE_CRS,
  LUNAR_RADIUS_M,
  cartesianToLunarLonLatM,
  lonLatToProjectedEquirectangular,
  lunarGeodesicDistanceM,
  lunarLonLatToCartesianM,
  normalizeLonEast180,
  normalizeLonEast360,
  pixelToProjectedCorner,
  projectedEquirectangularToLonLat,
  projectedToPixelCorner,
  unwrapAntimeridianRing,
} from "@/lib/lunar/coordinates";

describe("Lunar Geospatial Coordinate Math (IAU_2015:30100)", () => {
  it("normalizes longitudes cleanly into [-180, 180) and [0, 360)", () => {
    expect(normalizeLonEast180(180)).toBe(-180);
    expect(normalizeLonEast180(359.5)).toBeCloseTo(-0.5, 6);
    expect(normalizeLonEast180(-181)).toBeCloseTo(179, 6);
    expect(normalizeLonEast360(-30)).toBeCloseTo(330, 6);
  });

  it("matches Apollo 17 backend reference center & bounds to sub-metre accuracy", () => {
    const [xmin, ymin, xmax, ymax] = APOLLO17_REFERENCE_CRS.boundsProjectedM;
    const midX = 0.5 * (xmin + xmax);
    const midY = 0.5 * (ymin + ymax);
    const [lon, lat] = projectedEquirectangularToLonLat(midX, midY);

    expect(lon).toBeCloseTo(APOLLO17_REFERENCE_CRS.centerLonLatDeg[0], 4);
    expect(lat).toBeCloseTo(APOLLO17_REFERENCE_CRS.centerLonLatDeg[1], 4);

    const [fx, fy] = lonLatToProjectedEquirectangular(lon, lat);
    expect(Math.abs(fx - midX)).toBeLessThan(0.01);
    expect(Math.abs(fy - midY)).toBeLessThan(0.01);
  });

  it("round-trips pixel corners <-> projected metres accurately", () => {
    const bounds = APOLLO17_REFERENCE_CRS.boundsProjectedM;
    const [xm, ym] = pixelToProjectedCorner(420, 420, 840, 840, bounds);
    expect(xm).toBeCloseTo(-4252206.0, 3);
    expect(ym).toBeCloseTo(612252.0, 3);

    const [pxX, pxY] = projectedToPixelCorner(xm, ym, 840, 840, bounds);
    expect(pxX).toBeCloseTo(420, 5);
    expect(pxY).toBeCloseTo(420, 5);
  });

  it("round-trips 3D Moon sphere Cartesian <-> geographic using R=1,737,400 m (never WGS84)", () => {
    const [x, y, z] = lunarLonLatToCartesianM(30.771665, 20.190777, 15.0);
    expect(Math.hypot(x, y, z)).toBeCloseTo(LUNAR_RADIUS_M + 15.0, 4);
    const [lon, lat, h] = cartesianToLunarLonLatM(x, y, z);
    expect(lon).toBeCloseTo(30.771665, 6);
    expect(lat).toBeCloseTo(20.190777, 6);
    expect(h).toBeCloseTo(15.0, 4);
  });

  it("computes lunar geodesic distance & unwraps antimeridian rings smoothly", () => {
    const [west, south, , north] = APOLLO17_REFERENCE_CRS.boundsLonLatDeg;
    const heightSpanM = lunarGeodesicDistanceM(south, west, north, west);
    expect(heightSpanM).toBeGreaterThan(500);
    expect(heightSpanM).toBeLessThan(510);

    const unwrapped = unwrapAntimeridianRing([
      [179.9, 10],
      [-179.9, 10],
      [-179.9, 11],
      [179.9, 11],
    ]);
    expect(unwrapped[1][0]).toBeCloseTo(180.1, 4);
  });
});
