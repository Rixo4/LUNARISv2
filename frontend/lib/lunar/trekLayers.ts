export interface TrekScientificLayerSpec {
  id: string;
  name: string;
  category: "topography" | "slope" | "hillshade" | "optical";
  wmtsLayerId: string;
  urlTemplate: string;
  capabilitiesUrl: string;
  instrument: string;
  resolutionPpd: number;
  resolutionApproxM: string;
  coverage: string;
  legendLabel: string;
  legendGradient: string;
  minLabel: string;
  maxLabel: string;
  defaultEnabled: boolean;
  defaultOpacity: number;
  maxLevel: number;
  bounds: [number, number, number, number];
}

export const TREK_SCIENTIFIC_LAYERS: TrekScientificLayerSpec[] = [
  {
    id: "wac_mosaic",
    name: "LRO WAC Optical Illumination Mosaic",
    category: "optical",
    wmtsLayerId: "LRO_WAC_Mosaic_Global_303ppd_v02",
    urlTemplate:
      "https://trek.nasa.gov/tiles/Moon/EQ/LRO_WAC_Mosaic_Global_303ppd_v02/1.0.0/default/default028mm/{TileMatrix}/{TileRow}/{TileCol}.png",
    capabilitiesUrl:
      "https://trek.nasa.gov/tiles/Moon/EQ/LRO_WAC_Mosaic_Global_303ppd_v02/1.0.0/WMTSCapabilities.xml",
    instrument: "LRO Wide Angle Camera (WAC)",
    resolutionPpd: 303,
    resolutionApproxM: "~100 m/px",
    coverage: "Global (90°N – 90°S)",
    legendLabel: "Normalized Optical Albedo (643 nm)",
    legendGradient: "linear-gradient(90deg, #1b1f26 0%, #7d8591 55%, #e5eaf2 100%)",
    minLabel: "Dark Mare",
    maxLabel: "Bright Highlands",
    defaultEnabled: true,
    defaultOpacity: 1.0,
    maxLevel: 8,
    bounds: [-180, -90, 180, 90],
  },
  {
    id: "lola_clr_shade",
    name: "LOLA Color-Shaded Topography",
    category: "topography",
    wmtsLayerId: "LRO_LOLA_ClrShade_Global_128ppd_v04",
    urlTemplate:
      "https://trek.nasa.gov/tiles/Moon/EQ/LRO_LOLA_ClrShade_Global_128ppd_v04/1.0.0/default/default028mm/{TileMatrix}/{TileRow}/{TileCol}.png",
    capabilitiesUrl:
      "https://trek.nasa.gov/tiles/Moon/EQ/LRO_LOLA_ClrShade_Global_128ppd_v04/1.0.0/WMTSCapabilities.xml",
    instrument: "LRO Laser Altimeter (LOLA)",
    resolutionPpd: 128,
    resolutionApproxM: "~237 m/px",
    coverage: "Global (90°N – 90°S)",
    legendLabel: "Elevation Relative to 1,737.4 km Reference Sphere",
    legendGradient: "linear-gradient(90deg, #2b3a8c 0%, #2a9d8f 35%, #e9c46a 68%, #d62828 100%)",
    minLabel: "-9.1 km",
    maxLabel: "+10.8 km",
    defaultEnabled: true,
    defaultOpacity: 0.72,
    maxLevel: 5,
    bounds: [-180, -90, 180, 90],
  },
  {
    id: "lola_kaguya_slope",
    name: "LOLA + Kaguya Slope Distribution",
    category: "slope",
    wmtsLayerId: "LRO_LOLAKaguya_Slope_60N60S_512ppd",
    urlTemplate:
      "https://trek.nasa.gov/tiles/Moon/EQ/LRO_LOLAKaguya_Slope_60N60S_512ppd/1.0.0/default/default028mm/{TileMatrix}/{TileRow}/{TileCol}.png",
    capabilitiesUrl:
      "https://trek.nasa.gov/tiles/Moon/EQ/LRO_LOLAKaguya_Slope_60N60S_512ppd/1.0.0/WMTSCapabilities.xml",
    instrument: "LRO LOLA + SELENE Kaguya TC",
    resolutionPpd: 512,
    resolutionApproxM: "~59 m/px",
    coverage: "Equatorial Band (60°N – 60°S)",
    legendLabel: "Surface Slope (visual color scale)",
    legendGradient: "linear-gradient(90deg, #1d3557 0%, #457b9d 35%, #f4a261 70%, #e63946 100%)",
    minLabel: "Flat (0°)",
    maxLabel: "Steep (>30°)",
    defaultEnabled: false,
    defaultOpacity: 0.75,
    maxLevel: 10,
    bounds: [-180, -60, 180, 60],
  },
  {
    id: "lola_hillshade",
    name: "LOLA Global Hillshade",
    category: "hillshade",
    wmtsLayerId: "LRO_LOLA_Shade_Global_128ppd_v04",
    urlTemplate:
      "https://trek.nasa.gov/tiles/Moon/EQ/LRO_LOLA_Shade_Global_128ppd_v04/1.0.0/default/default028mm/{TileMatrix}/{TileRow}/{TileCol}.png",
    capabilitiesUrl:
      "https://trek.nasa.gov/tiles/Moon/EQ/LRO_LOLA_Shade_Global_128ppd_v04/1.0.0/WMTSCapabilities.xml",
    instrument: "LRO Laser Altimeter (LOLA)",
    resolutionPpd: 128,
    resolutionApproxM: "~237 m/px",
    coverage: "Global (90°N – 90°S)",
    legendLabel: "Synthetic Shaded Relief",
    legendGradient: "linear-gradient(90deg, #11161d 0%, #7a828e 50%, #edf2f7 100%)",
    minLabel: "Shaded",
    maxLabel: "Sunlit",
    defaultEnabled: false,
    defaultOpacity: 0.65,
    maxLevel: 5,
    bounds: [-180, -90, 180, 90],
  },
  {
    id: "lola_kaguya_dem",
    name: "LOLA + Kaguya Merged DEM (60°N–60°S)",
    category: "topography",
    wmtsLayerId: "LRO_LOLAKaguya_DEM_60N60S_512ppd",
    urlTemplate:
      "https://trek.nasa.gov/tiles/Moon/EQ/LRO_LOLAKaguya_DEM_60N60S_512ppd/1.0.0/default/default028mm/{TileMatrix}/{TileRow}/{TileCol}.png",
    capabilitiesUrl:
      "https://trek.nasa.gov/tiles/Moon/EQ/LRO_LOLAKaguya_DEM_60N60S_512ppd/1.0.0/WMTSCapabilities.xml",
    instrument: "LRO LOLA + SELENE Kaguya TC",
    resolutionPpd: 512,
    resolutionApproxM: "~59 m/px",
    coverage: "Equatorial Band (60°N – 60°S)",
    legendLabel: "Grayscale Merged Topography",
    legendGradient: "linear-gradient(90deg, #141820 0%, #7c8594 50%, #f1f5f9 100%)",
    minLabel: "Low Basin",
    maxLabel: "High Rim",
    defaultEnabled: false,
    defaultOpacity: 0.75,
    maxLevel: 10,
    bounds: [-180, -60, 180, 60],
  },
];
