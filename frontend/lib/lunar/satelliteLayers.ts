export interface SatelliteLayerSpec {
  id: string;
  wmtsLayerId?: string;
  singleTilePath?: string;
  kind: "global_wac" | "regional_nac";
  name: string;
  regionLabel: string;
  resolutionLabel: string;
  resolutionMeters: number;
  source: string;
  observationNote: string;
  /** [westDeg, southDeg, eastDeg, northDeg] */
  bounds: [number, number, number, number];
  maxLevel: number;
  defaultEnabled: boolean;
  defaultOpacity: number;
}

export const SATELLITE_LAYERS: SatelliteLayerSpec[] = [
  {
    id: "wac_global",
    wmtsLayerId: "LRO_WAC_Mosaic_Global_303ppd_v02",
    kind: "global_wac",
    name: "LROC WAC Global Mosaic",
    regionLabel: "Global Moon (-90° to +90°)",
    resolutionLabel: "~100 m/px (303 ppd)",
    resolutionMeters: 100,
    source: "NASA GSFC / ASU / Moon Trek",
    observationNote: "Global monochrome 643 nm Wide Angle Camera mosaic; not upscaled beyond native LOD.",
    bounds: [-180, -90, 180, 90],
    maxLevel: 8,
    defaultEnabled: true,
    defaultOpacity: 1.0,
  },
  {
    id: "nac_apollo17",
    singleTilePath: "/v1/analyses/an_6fdfc243427e/layers/orthomosaic/preview",
    kind: "regional_nac",
    name: "Apollo 17 LROC NAC Orthomosaic",
    regionLabel: "Taurus–Littrow Valley (20.19°N, 30.77°E)",
    resolutionLabel: "0.6 m/px (Native NAC)",
    resolutionMeters: 0.6,
    source: "NASA LROC NAC / LUNARIS Local Asset",
    observationNote: "NAC_DTM_APOLLO17_2M_MOSAIC_60CM (840×840 px georeferenced regional ortho).",
    bounds: [30.762821, 20.182466, 30.780508, 20.199087],
    maxLevel: 16,
    defaultEnabled: true,
    defaultOpacity: 1.0,
  },
  {
    id: "nac_apollo15",
    wmtsLayerId: "LRO_NAC_Mosaic_26N004E_50cmp",
    kind: "regional_nac",
    name: "Apollo 15 LROC NAC Mosaic",
    regionLabel: "Hadley Rille (26.13°N, 3.63°E)",
    resolutionLabel: "0.5 m/px (50 cm/px)",
    resolutionMeters: 0.5,
    source: "NASA Moon Trek / LRO LROC NAC",
    observationNote: "Controlled Narrow Angle Camera regional mosaic over Hadley–Apennine.",
    bounds: [2.9307878, 25.4463744, 4.399092, 26.7660726],
    maxLevel: 14,
    defaultEnabled: true,
    defaultOpacity: 1.0,
  },
  {
    id: "nac_apollo16",
    wmtsLayerId: "LRO_NAC_Mosaic_09S015E_50cmp",
    kind: "regional_nac",
    name: "Apollo 16 LROC NAC Mosaic",
    regionLabel: "Descartes Highlands (8.97°S, 15.50°E)",
    resolutionLabel: "0.5 m/px (50 cm/px)",
    resolutionMeters: 0.5,
    source: "NASA Moon Trek / LRO LROC NAC",
    observationNote: "Controlled Narrow Angle Camera regional mosaic over Descartes.",
    bounds: [14.8050654, -9.6331583, 16.1412216, -8.3134448],
    maxLevel: 14,
    defaultEnabled: true,
    defaultOpacity: 1.0,
  },
  {
    id: "nac_apollo11",
    wmtsLayerId: "LRO_NAC_Apollo11_Mosaic_p",
    kind: "regional_nac",
    name: "Apollo 11 LROC NAC Mosaic",
    regionLabel: "Mare Tranquillitatis (0.67°N, 23.47°E)",
    resolutionLabel: "0.5 m/px (Native NAC)",
    resolutionMeters: 0.5,
    source: "NASA Moon Trek / LRO LROC NAC",
    observationNote: "High-resolution Narrow Angle Camera mosaic of Tranquility Base.",
    bounds: [23.4484977, 0.1464484, 23.5396839, 1.1149051],
    maxLevel: 14,
    defaultEnabled: true,
    defaultOpacity: 1.0,
  },
  {
    id: "nac_tycho",
    wmtsLayerId: "LRO_NAC_Mosaic_43S349E_50cmp",
    kind: "regional_nac",
    name: "Tycho Crater LROC NAC Mosaic",
    regionLabel: "Tycho Central Peak (43.31°S, 11.36°W)",
    resolutionLabel: "0.5 m/px (50 cm/px)",
    resolutionMeters: 0.5,
    source: "NASA Moon Trek / LRO LROC NAC",
    observationNote: "Controlled Narrow Angle Camera regional mosaic of Tycho Crater.",
    bounds: [-12.10517, -43.6431726, -10.3007028, -42.3234729],
    maxLevel: 14,
    defaultEnabled: true,
    defaultOpacity: 1.0,
  },
  {
    id: "nac_aristarchus",
    wmtsLayerId: "LRO_NAC_Mosaic_25N311E_50cmp",
    kind: "regional_nac",
    name: "Aristarchus Plateau LROC NAC",
    regionLabel: "Aristarchus (24.7°N, 48.7°W)",
    resolutionLabel: "0.5 m/px (50 cm/px)",
    resolutionMeters: 0.5,
    source: "NASA Moon Trek / LRO LROC NAC",
    observationNote: "Controlled Narrow Angle Camera regional mosaic of Aristarchus Plateau.",
    bounds: [-49.0411832, 24.0892345, -48.4352215, 25.2896692],
    maxLevel: 14,
    defaultEnabled: true,
    defaultOpacity: 1.0,
  },
];

export const REGIONAL_NAC_LAYERS = SATELLITE_LAYERS.filter(
  (layer) => layer.kind === "regional_nac",
);

export function findHighResCoverageAt(
  lonDeg: number,
  latDeg: number,
  enabledMap?: Record<string, boolean>,
): SatelliteLayerSpec | null {
  for (const layer of REGIONAL_NAC_LAYERS) {
    if (enabledMap && enabledMap[layer.id] === false) continue;
    const [west, south, east, north] = layer.bounds;
    if (lonDeg >= west && lonDeg <= east && latDeg >= south && latDeg <= north) {
      return layer;
    }
  }
  return null;
}

export function findNearestHighResRegion(
  lonDeg: number,
  latDeg: number,
): { layer: SatelliteLayerSpec; approxKm: number } | null {
  let best: { layer: SatelliteLayerSpec; approxKm: number } | null = null;
  for (const layer of REGIONAL_NAC_LAYERS) {
    const [w, s, e, n] = layer.bounds;
    const cLon = (w + e) / 2;
    const cLat = (s + n) / 2;
    const dLat = ((cLat - latDeg) * Math.PI) / 180;
    const dLon = ((cLon - lonDeg) * Math.PI) / 180;
    const a =
      Math.sin(dLat / 2) ** 2 +
      Math.cos((latDeg * Math.PI) / 180) *
        Math.cos((cLat * Math.PI) / 180) *
        Math.sin(dLon / 2) ** 2;
    const approxKm = 2 * 1737.4 * Math.asin(Math.min(1, Math.sqrt(a)));
    if (!best || approxKm < best.approxKm) {
      best = { layer, approxKm };
    }
  }
  return best;
}
