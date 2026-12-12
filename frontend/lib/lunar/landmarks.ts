export interface LunarLandmark {
  id: string;
  name: string;
  category: "mare" | "crater" | "landing_site";
  latDeg: number;
  lonDeg: number;
  detail: string;
  radiusDeg?: number;
  recommendedAltitudeM?: number;
}

/** Authentic IAU / NASA selenographic coordinates (degrees East, -180..180). */
export const LUNAR_MARIA: LunarLandmark[] = [
  { id: "mare_imbrium", name: "Mare Imbrium", category: "mare", latDeg: 32.8, lonDeg: -15.6, detail: "1,146 km basaltic impact basin", radiusDeg: 18, recommendedAltitudeM: 950_000 },
  { id: "mare_serenitatis", name: "Mare Serenitatis", category: "mare", latDeg: 28.0, lonDeg: 17.5, detail: "674 km Sea of Serenity", radiusDeg: 11, recommendedAltitudeM: 700_000 },
  { id: "mare_tranquillitatis", name: "Mare Tranquillitatis", category: "mare", latDeg: 8.5, lonDeg: 31.4, detail: "873 km Sea of Tranquility", radiusDeg: 13, recommendedAltitudeM: 780_000 },
  { id: "oceanus_procellarum", name: "Oceanus Procellarum", category: "mare", latDeg: 18.4, lonDeg: -57.4, detail: "2,568 km Ocean of Storms", radiusDeg: 24, recommendedAltitudeM: 1_250_000 },
  { id: "mare_crisium", name: "Mare Crisium", category: "mare", latDeg: 17.0, lonDeg: 59.1, detail: "555 km Sea of Crises", radiusDeg: 9, recommendedAltitudeM: 620_000 },
  { id: "mare_nectaris", name: "Mare Nectaris", category: "mare", latDeg: -15.2, lonDeg: 34.6, detail: "333 km Sea of Nectar", radiusDeg: 7, recommendedAltitudeM: 520_000 },
  { id: "mare_orientale", name: "Mare Orientale", category: "mare", latDeg: -19.4, lonDeg: -92.8, detail: "930 km multi-ring basin", radiusDeg: 11, recommendedAltitudeM: 820_000 },
  { id: "spa_basin", name: "South Pole–Aitken Basin", category: "mare", latDeg: -53.0, lonDeg: -169.0, detail: "2,500 km farside impact basin", radiusDeg: 26, recommendedAltitudeM: 1_350_000 },
];

export const LUNAR_CRATERS: LunarLandmark[] = [
  { id: "crater_tycho", name: "Tycho", category: "crater", latDeg: -43.31, lonDeg: -11.36, detail: "85 km bright-ray highland crater", recommendedAltitudeM: 95_000 },
  { id: "crater_copernicus", name: "Copernicus", category: "crater", latDeg: 9.62, lonDeg: -20.08, detail: "93 km terraced impact crater", recommendedAltitudeM: 180_000 },
  { id: "crater_kepler", name: "Kepler", category: "crater", latDeg: 8.12, lonDeg: -38.01, detail: "31 km rayed crater", recommendedAltitudeM: 130_000 },
  { id: "crater_aristarchus", name: "Aristarchus", category: "crater", latDeg: 23.73, lonDeg: -47.49, detail: "40 km high-albedo crater", recommendedAltitudeM: 140_000 },
  { id: "crater_plato", name: "Plato", category: "crater", latDeg: 51.62, lonDeg: -9.38, detail: "101 km lava-flooded crater", recommendedAltitudeM: 190_000 },
  { id: "crater_clavius", name: "Clavius", category: "crater", latDeg: -58.62, lonDeg: -14.73, detail: "231 km southern highland basin", recommendedAltitudeM: 320_000 },
  { id: "crater_shackleton", name: "Shackleton", category: "crater", latDeg: -89.54, lonDeg: 129.78, detail: "21 km lunar south pole crater", recommendedAltitudeM: 85_000 },
  { id: "crater_tsiolkovskiy", name: "Tsiolkovskiy", category: "crater", latDeg: -20.38, lonDeg: 128.97, detail: "184 km farside dark-floor crater", recommendedAltitudeM: 280_000 },
];

export const LUNAR_LANDING_SITES: LunarLandmark[] = [
  { id: "apollo_11", name: "Apollo 11", category: "landing_site", latDeg: 0.674, lonDeg: 23.473, detail: "Mare Tranquillitatis (1969)", recommendedAltitudeM: 65_000 },
  { id: "apollo_12", name: "Apollo 12", category: "landing_site", latDeg: -3.012, lonDeg: -23.422, detail: "Oceanus Procellarum (1969)", recommendedAltitudeM: 110_000 },
  { id: "apollo_14", name: "Apollo 14", category: "landing_site", latDeg: -3.645, lonDeg: -17.471, detail: "Fra Mauro (1971)", recommendedAltitudeM: 110_000 },
  { id: "apollo_15", name: "Apollo 15", category: "landing_site", latDeg: 26.132, lonDeg: 3.634, detail: "Hadley–Apennine (1971)", recommendedAltitudeM: 65_000 },
  { id: "apollo_16", name: "Apollo 16", category: "landing_site", latDeg: -8.973, lonDeg: 15.500, detail: "Descartes Highlands (1972)", recommendedAltitudeM: 65_000 },
  { id: "apollo_17", name: "Apollo 17", category: "landing_site", latDeg: 20.191, lonDeg: 30.772, detail: "Taurus–Littrow (1972)", recommendedAltitudeM: 3_500 },
  { id: "change_4", name: "Chang'e-4", category: "landing_site", latDeg: -45.445, lonDeg: 177.599, detail: "Von Kármán Crater (2019)", recommendedAltitudeM: 130_000 },
];

export const ALL_LUNAR_LANDMARKS: LunarLandmark[] = [
  ...LUNAR_LANDING_SITES,
  ...LUNAR_CRATERS,
  ...LUNAR_MARIA,
];

export function findLandmarkById(id: string): LunarLandmark | null {
  return ALL_LUNAR_LANDMARKS.find((lm) => lm.id === id) ?? null;
}

export function getRecommendedAltitudeM(lm: LunarLandmark): number {
  if (lm.recommendedAltitudeM) return lm.recommendedAltitudeM;
  if (lm.category === "landing_site") return 80_000;
  if (lm.category === "crater") return 180_000;
  return 750_000;
}
