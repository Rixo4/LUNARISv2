"use client";

import React, { useEffect, useRef, useState } from "react";
import type * as CesiumNS from "cesium";
import { AlertTriangle, Loader2 } from "lucide-react";
import { DEFAULT_BACKEND_URL } from "@/lib/api/client";
import { LUNAR_RADIUS_M, normalizeLonEast180 } from "@/lib/lunar/coordinates";
import { isValidLonLatBounds, type RegisteredDiscoveryRecord } from "@/lib/lunar/discoveryLocalization";
import { formatLunarLonLat } from "@/lib/utilities/format";
import {
  buildDrapedTileGeometry,
  computeBoulderDensityScale,
  computeFootprintSpanMeters,
  computeMetricAnchorSplit,
  DISCOVERY_CONTEXT_PATCH_MATERIAL_GLSL,
  DISCOVERY_GLOBE_MATERIAL_GLSL,
  DISCOVERY_TILE_MATERIAL_GLSL,
  formatBaseProvenance,
  LUNAR_SUN_DIR_FIXED,
  measureTilePhotometricStats,
  probeTier1Online,
  resolveFootprintCorners,
  sampleBaseStatsAt,
  scaleFootprintCorners,
  selectOfflineMoonAlbedoUrl,
  TIER1_HILLSHADE_SPEC,
  TIER1_WAC_SPEC,
  TIER2_ALBEDO_2K,
  TIER2_NORMAL_4K,
  type BaseTerrainTier,
} from "@/lib/lunar/discoveryTerrain";
import { discoveryContextPatchManager } from "@/lib/lunar/discoveryContextPatch";
import type { PlacementTier } from "@/lib/lunar/discoveryPlacement";

export interface DiscoveryBoulderItem {
  boulder_id: string;
  lon_deg: number;
  lat_deg: number;
  diameter_m: number | null;
  confidence: number;
  dem_slope_deg: number | null;
  polygon_lonlat: number[][];
}

export interface DiscoveryRasterOverlayItem {
  layer_id: string;
  title: string;
  availability_status: string;
  preview_url: string;
  terrain_provenance: "measured_dem" | "ai_estimated" | "derived_analysis";
}

export interface DiscoveryIntelligencePayload {
  dataset_id: string;
  analysis_id: string | null;
  revision_id: string | null;
  has_measured_dem: boolean;
  terrain_source: "measured_dem" | "ai_estimated" | "none";
  bounds_lonlat_deg: [number, number, number, number];
  registration_confidence: number;
  registration_method: string;
  boulder_count: number;
  boulders: DiscoveryBoulderItem[];
  overlays: DiscoveryRasterOverlayItem[];
  mission: {
    landing_candidates: Array<Record<string, unknown>>;
    rover_routes: Array<Record<string, unknown>>;
  };
}

export interface DiscoveryOverlayToggles {
  imagery: boolean;
  density: boolean;
  hazard: boolean;
  terrain: boolean;
  uncertainty: boolean;
}

export interface DiscoveryOverlayOpacities {
  imagery: number;
  density: number;
  hazard: number;
  terrain: number;
}

export interface DiscoveryGlobeViewerProps {
  discoveries: RegisteredDiscoveryRecord[];
  selectedDiscoveryId: string | null;
  currentDiscoveryId: string | null;
  currentImageOnly: boolean;
  placementById?: Record<string, PlacementTier>;
  blendingMode?: "seamless" | "original";
  showFootprints?: boolean;
  intelligence: DiscoveryIntelligencePayload | null;
  intelligenceByDataset?: Record<string, DiscoveryIntelligencePayload>;
  onViewportDatasetsChange?: (datasetIds: string[]) => void;
  overlayEnabled: DiscoveryOverlayToggles;
  overlayOpacities: DiscoveryOverlayOpacities;
  showCoordinateGrid: boolean;
  cameraCommand: { kind: "reset" | "zoom_in" | "zoom_out"; seq: number } | null;
  flyToDiscovery: { record: RegisteredDiscoveryRecord; seq: number } | null;
  onCameraChange: (readout: { lonDeg: number | null; latDeg: number | null; altitudeM: number | null }) => void;
  onBaseSourceChange?: (sourceLabel: string) => void;
  onInspectCoordinate?: (coord: { lonDeg: number; latDeg: number }) => void;
  onSelectDiscovery?: (id: string) => void;
}

let cesiumLoadPromise: Promise<typeof CesiumNS> | null = null;

function ensureCesiumLoaded(): Promise<typeof CesiumNS> {
  if (typeof window === "undefined") {
    return Promise.reject(new Error("CesiumJS requires a browser environment."));
  }
  const win = window as unknown as {
    Cesium?: typeof CesiumNS;
    CESIUM_BASE_URL?: string;
  };
  win.CESIUM_BASE_URL = "/cesium";

  if (win.Cesium) return Promise.resolve(win.Cesium);

  if (!document.querySelector('link[data-lunaris-cesium-css="1"]')) {
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = "/cesium/Widgets/widgets.css";
    link.dataset.lunarisCesiumCss = "1";
    document.head.appendChild(link);
  }

  if (!cesiumLoadPromise) {
    cesiumLoadPromise = new Promise<typeof CesiumNS>((resolve, reject) => {
      const finish = () => {
        if (win.Cesium) resolve(win.Cesium);
        else {
          cesiumLoadPromise = null;
          reject(new Error("Cesium global did not initialize."));
        }
      };
      const existing = document.querySelector<HTMLScriptElement>('script[data-lunaris-cesium-js="1"]');
      if (existing) {
        existing.addEventListener("load", finish, { once: true });
        existing.addEventListener("error", () => {
          cesiumLoadPromise = null;
          reject(new Error("Failed to load /cesium/Cesium.js"));
        }, { once: true });
        return;
      }
      const script = document.createElement("script");
      script.src = "/cesium/Cesium.js";
      script.async = true;
      script.dataset.lunarisCesiumJs = "1";
      script.onload = finish;
      script.onerror = () => {
        cesiumLoadPromise = null;
        reject(new Error("Failed to load /cesium/Cesium.js"));
      };
      document.head.appendChild(script);
    });
  }
  return cesiumLoadPromise;
}

function buildDiscoveryPreviewUrl(previewUrl: string, maxDim: number): string {
  if (!previewUrl) return previewUrl;
  const sep = previewUrl.includes("?") ? "&" : "?";
  if (/max_dim=\d+/i.test(previewUrl)) {
    return previewUrl.replace(/max_dim=\d+/i, `max_dim=${maxDim}`);
  }
  return `${previewUrl}${sep}max_dim=${maxDim}`;
}

function rectsIntersect(
  a: [number, number, number, number],
  b: [number, number, number, number]
): boolean {
  return a[0] <= b[2] && a[2] >= b[0] && a[1] <= b[3] && a[3] >= b[1];
}

export default function DiscoveryGlobeViewer({
  discoveries,
  selectedDiscoveryId,
  currentDiscoveryId,
  currentImageOnly,
  placementById,
  blendingMode = "seamless",
  showFootprints = false,
  intelligence,
  intelligenceByDataset,
  onViewportDatasetsChange,
  overlayEnabled,
  overlayOpacities,
  showCoordinateGrid,
  cameraCommand,
  flyToDiscovery,
  onCameraChange,
  onBaseSourceChange,
  onInspectCoordinate,
  onSelectDiscovery,
}: DiscoveryGlobeViewerProps) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const cesiumRef = useRef<typeof CesiumNS | null>(null);
  const viewerRef = useRef<CesiumNS.Viewer | null>(null);
  const gridDsRef = useRef<CesiumNS.CustomDataSource | null>(null);
  const footprintDsRef = useRef<CesiumNS.CustomDataSource | null>(null);
  const tilePrimitiveMapRef = useRef<
    Map<string, { primitive: CesiumNS.Primitive; material: CesiumNS.Material; hiRes: boolean; url: string }>
  >(new Map());
  const contextPatchMapRef = useRef<
    Map<
      string,
      {
        innerPrim: CesiumNS.Primitive;
        innerMat: CesiumNS.Material;
        outerPrim: CesiumNS.Primitive;
        outerMat: CesiumNS.Material;
        key: string;
      }
    >
  >(new Map());
  const scienceLayerMapRef = useRef<Map<string, CesiumNS.ImageryLayer>>(new Map());
  const surfaceMaterialRef = useRef<CesiumNS.Material | null>(null);
  const selectedTileWorldRef = useRef<CesiumNS.Cartesian3 | null>(null);
  const beaconElRef = useRef<HTMLDivElement | null>(null);
  const beaconTargetRef = useRef<{
    centerWorld: CesiumNS.Cartesian3;
    centerNormal: CesiumNS.Cartesian3;
    swWorld: CesiumNS.Cartesian3;
    neWorld: CesiumNS.Cartesian3;
  } | null>(null);
  const baseTierRef = useRef<BaseTerrainTier>("tier3_fallback");
  const detailActiveRef = useRef<boolean>(false);
  const discoveriesRef = useRef(discoveries);
  discoveriesRef.current = discoveries;
  const onBaseSourceRef = useRef(onBaseSourceChange);
  onBaseSourceRef.current = onBaseSourceChange;
  const onInspectRef = useRef(onInspectCoordinate);
  onInspectRef.current = onInspectCoordinate;
  const onSelectRef = useRef(onSelectDiscovery);
  onSelectRef.current = onSelectDiscovery;
  const onViewportDatasetsRef = useRef(onViewportDatasetsChange);
  onViewportDatasetsRef.current = onViewportDatasetsChange;

  const [ready, setReady] = useState(false);
  const [hoveredDiscoveryId, setHoveredDiscoveryId] = useState<string | null>(null);
  const [cameraAltM, setCameraAltM] = useState(4_200_000);
  const [cameraViewBounds, setCameraViewBounds] = useState<[number, number, number, number] | null>(null);
  const [initError, setInitError] = useState<string | null>(null);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;
    let cancelled = false;
    let teardown: (() => void) | null = null;
    const tileMap = tilePrimitiveMapRef.current;
    const patchMap = contextPatchMapRef.current;
    const sciMap = scienceLayerMapRef.current;

    void ensureCesiumLoaded()
      .then((Cesium) => {
        if (cancelled || !hostRef.current) return;
        const prevDefaultEllipsoid = Cesium.Ellipsoid.default;
        Cesium.Ellipsoid.default = Cesium.Ellipsoid.MOON;
        cesiumRef.current = Cesium;

        const creditDiv = document.createElement("div");
        creditDiv.style.display = "none";

        const blankMoonGlobe = new Cesium.Globe(Cesium.Ellipsoid.MOON);
        // Tier 3 minimal fallback: flat-grey lit lunar sphere (never a black screen)
        blankMoonGlobe.baseColor = Cesium.Color.fromCssColorString("#6a6f78");
        blankMoonGlobe.enableLighting = false;
        blankMoonGlobe.dynamicAtmosphereLighting = false;
        blankMoonGlobe.showGroundAtmosphere = false;
        blankMoonGlobe.maximumScreenSpaceError = 2.0;
        blankMoonGlobe.tileCacheSize = 192;
        blankMoonGlobe.preloadAncestors = true;
        blankMoonGlobe.loadingDescendantLimit = 12;

        const viewer = new Cesium.Viewer(host, {
          globe: blankMoonGlobe,
          mapProjection: new Cesium.GeographicProjection(Cesium.Ellipsoid.MOON),
          baseLayer: false,
          baseLayerPicker: false,
          geocoder: false,
          homeButton: false,
          infoBox: false,
          selectionIndicator: false,
          sceneModePicker: false,
          timeline: false,
          animation: false,
          navigationHelpButton: false,
          fullscreenButton: false,
          creditContainer: creditDiv,
          skyBox: false,
          skyAtmosphere: false,
          shadows: false,
          requestRenderMode: true,
          maximumRenderTimeChange: Infinity,
          msaaSamples: 1,
        });

        viewer.scene.backgroundColor = Cesium.Color.fromCssColorString("#05070c");
        viewer.scene.postProcessStages.fxaa.enabled = true;
        viewer.scene.logarithmicDepthBuffer = true;
        if (typeof window !== "undefined") {
          viewer.resolutionScale = Math.min(window.devicePixelRatio || 1, 1.5);
        }
        Cesium.RequestScheduler.maximumRequestsPerServer = 12;

        // Unified directional sun light (roughness 1, no atmosphere)
        const sunDirWorld = new Cesium.Cartesian3(
          LUNAR_SUN_DIR_FIXED[0],
          LUNAR_SUN_DIR_FIXED[1],
          LUNAR_SUN_DIR_FIXED[2]
        );
        viewer.scene.light = new Cesium.DirectionalLight({
          direction: Cesium.Cartesian3.negate(sunDirWorld, new Cesium.Cartesian3()),
          intensity: 1.35,
        });

        // Surface lighting + Tier 2 normal-map relief + deterministic procedural detail synthesis
        const surfaceMaterial = new Cesium.Material({
          fabric: {
            type: "LunarisDiscoverySurface",
            uniforms: {
              u_normalMap: TIER2_NORMAL_4K,
              u_useNormalMap: 0.0,
              u_shadingStrength: 1.0,
              u_sunDirEC: new Cesium.Cartesian3(0.5, 0.4, 0.75),
              u_altM: 4_200_000.0,
              u_anchorPosEC: new Cesium.Cartesian3(0, 0, 0),
              u_anchorEastEC: new Cesium.Cartesian3(1, 0, 0),
              u_anchorNorthEC: new Cesium.Cartesian3(0, 1, 0),
              u_anchorCell120: new Cesium.Cartesian2(0, 0),
              u_anchorFrac120: new Cesium.Cartesian2(0, 0),
              u_anchorCell25: new Cesium.Cartesian2(0, 0),
              u_anchorFrac25: new Cesium.Cartesian2(0, 0),
              u_anchorCell5: new Cesium.Cartesian2(0, 0),
              u_anchorFrac5: new Cesium.Cartesian2(0, 0),
              u_detailEnabled: 0.0,
              u_suppressDimples: 0.0,
              u_boulderScale: 1.0,
              u_statsActive: 0.0,
              u_tilePosEC: new Cesium.Cartesian3(0, 0, 0),
              u_tileRadiusM: 500.0,
              u_tileMeanLum: 0.25,
              u_tileStdLum: 0.11,
              u_baseMeanLum: 0.36,
            },
            source: DISCOVERY_GLOBE_MATERIAL_GLSL,
          },
          translucent: true,
        });
        blankMoonGlobe.material = surfaceMaterial;
        surfaceMaterialRef.current = surfaceMaterial;

        const updateBaseTier = (tier: BaseTerrainTier) => {
          baseTierRef.current = tier;
          surfaceMaterial.uniforms.u_useNormalMap = tier === "tier2_offline" ? 1.0 : 0.0;
          surfaceMaterial.uniforms.u_shadingStrength = tier === "tier1_online" ? 0.25 : 1.0;
          surfaceMaterial.uniforms.u_detailEnabled = tier === "tier3_fallback" ? 0.0 : 1.0;
          onBaseSourceRef.current?.(formatBaseProvenance(tier, detailActiveRef.current));
        };
        updateBaseTier("tier3_fallback");

        // Per-frame double-precision anchor & tile EC uniform update for jitter-free detail synthesis
        const scratchAnchorWorld = new Cesium.Cartesian3();
        const scratchAnchorEC = new Cesium.Cartesian3();
        const scratchEastWorld = new Cesium.Cartesian3();
        const scratchNorthWorld = new Cesium.Cartesian3();
        const scratchEastEC = new Cesium.Cartesian3();
        const scratchNorthEC = new Cesium.Cartesian3();
        const scratchTileEC = new Cesium.Cartesian3();
        const scratchSunEC = new Cesium.Cartesian3();
        const scratchEnu = new Cesium.Matrix4();
        let lastAnchorKey = "";
        let cachedAnchorWorld = new Cesium.Cartesian3();
        let cachedEastWorld = new Cesium.Cartesian3(1, 0, 0);
        let cachedNorthWorld = new Cesium.Cartesian3(0, 1, 0);

        const removePreRender = viewer.scene.preRender.addEventListener(() => {
          if (viewer.isDestroyed()) return;
          const viewMat = viewer.camera.viewMatrix;
          Cesium.Matrix4.multiplyByPointAsVector(viewMat, sunDirWorld, scratchSunEC);
          Cesium.Cartesian3.normalize(scratchSunEC, scratchSunEC);
          surfaceMaterial.uniforms.u_sunDirEC = Cesium.Cartesian3.clone(scratchSunEC);

          const carto = Cesium.Ellipsoid.MOON.cartesianToCartographic(viewer.camera.position);
          if (!carto) return;
          const altM = Math.max(10, carto.height);
          surfaceMaterial.uniforms.u_altM = altM;
          for (const entry of tileMap.values()) {
            entry.material.uniforms.u_altM = altM;
          }
          for (const entry of patchMap.values()) {
            entry.innerMat.uniforms.u_altM = altM;
            entry.outerMat.uniforms.u_altM = altM;
          }

          const detailNow = altM < 60_000 && baseTierRef.current !== "tier3_fallback";
          if (detailNow !== detailActiveRef.current) {
            detailActiveRef.current = detailNow;
            onBaseSourceRef.current?.(formatBaseProvenance(baseTierRef.current, detailNow));
          }

          if (altM < 65_000 && baseTierRef.current !== "tier3_fallback") {
            const lonDeg = normalizeLonEast180(Cesium.Math.toDegrees(carto.longitude));
            const latDeg = Cesium.Math.toDegrees(carto.latitude);
            const anchorLon = Math.round(lonDeg * 4) / 4;
            const anchorLat = Math.max(-85, Math.min(85, Math.round(latDeg * 4) / 4));
            const key = `${anchorLon}|${anchorLat}`;
            if (key !== lastAnchorKey) {
              lastAnchorKey = key;
              Cesium.Cartesian3.fromDegrees(anchorLon, anchorLat, 0, Cesium.Ellipsoid.MOON, scratchAnchorWorld);
              cachedAnchorWorld = Cesium.Cartesian3.clone(scratchAnchorWorld, cachedAnchorWorld);
              Cesium.Transforms.eastNorthUpToFixedFrame(cachedAnchorWorld, Cesium.Ellipsoid.MOON, scratchEnu);
              Cesium.Matrix4.getColumn(scratchEnu, 0, scratchEastWorld as unknown as CesiumNS.Cartesian4);
              Cesium.Matrix4.getColumn(scratchEnu, 1, scratchNorthWorld as unknown as CesiumNS.Cartesian4);
              cachedEastWorld = Cesium.Cartesian3.normalize(scratchEastWorld, cachedEastWorld);
              cachedNorthWorld = Cesium.Cartesian3.normalize(scratchNorthWorld, cachedNorthWorld);

              const split = computeMetricAnchorSplit(anchorLon, anchorLat);
              surfaceMaterial.uniforms.u_anchorCell120 = new Cesium.Cartesian2(split.b120.cell[0], split.b120.cell[1]);
              surfaceMaterial.uniforms.u_anchorFrac120 = new Cesium.Cartesian2(split.b120.frac[0], split.b120.frac[1]);
              surfaceMaterial.uniforms.u_anchorCell25 = new Cesium.Cartesian2(split.b25.cell[0], split.b25.cell[1]);
              surfaceMaterial.uniforms.u_anchorFrac25 = new Cesium.Cartesian2(split.b25.frac[0], split.b25.frac[1]);
              surfaceMaterial.uniforms.u_anchorCell5 = new Cesium.Cartesian2(split.b5.cell[0], split.b5.cell[1]);
              surfaceMaterial.uniforms.u_anchorFrac5 = new Cesium.Cartesian2(split.b5.frac[0], split.b5.frac[1]);
            }

            Cesium.Matrix4.multiplyByPoint(viewMat, cachedAnchorWorld, scratchAnchorEC);
            Cesium.Matrix4.multiplyByPointAsVector(viewMat, cachedEastWorld, scratchEastEC);
            Cesium.Matrix4.multiplyByPointAsVector(viewMat, cachedNorthWorld, scratchNorthEC);
            Cesium.Cartesian3.normalize(scratchEastEC, scratchEastEC);
            Cesium.Cartesian3.normalize(scratchNorthEC, scratchNorthEC);
            surfaceMaterial.uniforms.u_anchorPosEC = Cesium.Cartesian3.clone(scratchAnchorEC);
            surfaceMaterial.uniforms.u_anchorEastEC = Cesium.Cartesian3.clone(scratchEastEC);
            surfaceMaterial.uniforms.u_anchorNorthEC = Cesium.Cartesian3.clone(scratchNorthEC);

            if (selectedTileWorldRef.current) {
              Cesium.Matrix4.multiplyByPoint(viewMat, selectedTileWorldRef.current, scratchTileEC);
              surfaceMaterial.uniforms.u_tilePosEC = Cesium.Cartesian3.clone(scratchTileEC);
            }
          }
        });

        // Mount Tier 2 (bundled NASA SVS CGI Moon Kit) immediately, then upgrade to Tier 1 (online WMTS) if reachable
        const glCtx = (viewer.scene as unknown as { context?: { _gl?: WebGLRenderingContext } }).context?._gl;
        const maxTexSize = glCtx ? Number(glCtx.getParameter(glCtx.MAX_TEXTURE_SIZE) || 4096) : 4096;
        const preferredTier2Url = selectOfflineMoonAlbedoUrl(maxTexSize);

        const mountTier2Offline = async (): Promise<boolean> => {
          const candidates = [preferredTier2Url, TIER2_ALBEDO_2K];
          for (const url of candidates) {
            if (cancelled || viewer.isDestroyed()) return false;
            try {
              const provider = await Cesium.SingleTileImageryProvider.fromUrl(url, {
                rectangle: Cesium.Rectangle.MAX_VALUE,
                ellipsoid: Cesium.Ellipsoid.MOON,
                credit: new Cesium.Credit("NASA's Scientific Visualization Studio (CGI Moon Kit)"),
              });
              if (cancelled || viewer.isDestroyed()) return false;
              const layer = viewer.imageryLayers.addImageryProvider(provider, 0);
              layer.minificationFilter = Cesium.TextureMinificationFilter.LINEAR;
              layer.magnificationFilter = Cesium.TextureMagnificationFilter.LINEAR;
              layer.brightness = 1.08;
              layer.contrast = 1.04;
              updateBaseTier("tier2_offline");
              return true;
            } catch {
              // Try next smaller bundled texture or remain on Tier 3
            }
          }
          return false;
        };

        const mountTier1Online = async (): Promise<void> => {
          const reachable = await probeTier1Online(3000);
          if (!reachable || cancelled || viewer.isDestroyed()) return;
          try {
            const geoScheme = new Cesium.GeographicTilingScheme({
              ellipsoid: Cesium.Ellipsoid.MOON,
              numberOfLevelZeroTilesX: 2,
              numberOfLevelZeroTilesY: 1,
            });
            const wacLabels = Array.from({ length: TIER1_WAC_SPEC.maxLevel + 1 }, (_, i) => String(i));
            const wacProvider = new Cesium.WebMapTileServiceImageryProvider({
              url: TIER1_WAC_SPEC.urlTemplate,
              layer: TIER1_WAC_SPEC.wmtsLayerId,
              style: "default",
              format: "image/png",
              tileMatrixSetID: "default028mm",
              tileMatrixLabels: wacLabels,
              tilingScheme: geoScheme,
              rectangle: Cesium.Rectangle.fromDegrees(...TIER1_WAC_SPEC.bounds),
              maximumLevel: TIER1_WAC_SPEC.maxLevel,
              ellipsoid: Cesium.Ellipsoid.MOON,
              credit: new Cesium.Credit(`NASA Moon Trek (${TIER1_WAC_SPEC.instrument})`),
            });

            let wacErrors = 0;
            let wacLayer: CesiumNS.ImageryLayer | null = null;
            let shadeLayer: CesiumNS.ImageryLayer | null = null;

            wacProvider.errorEvent.addEventListener(() => {
              wacErrors += 1;
              // Silently drop back to Tier 2 if online tiles fail repeatedly
              if (wacErrors >= 4 && !viewer.isDestroyed()) {
                if (wacLayer) viewer.imageryLayers.remove(wacLayer, true);
                if (shadeLayer) viewer.imageryLayers.remove(shadeLayer, true);
                wacLayer = null;
                shadeLayer = null;
                if (baseTierRef.current === "tier1_online") {
                  updateBaseTier("tier2_offline");
                }
              }
            });

            const insertIdx = viewer.imageryLayers.length > 0 ? 1 : 0;
            wacLayer = viewer.imageryLayers.addImageryProvider(wacProvider, insertIdx);
            wacLayer.alpha = 1.0;
            wacLayer.brightness = 1.15;
            wacLayer.contrast = 1.06;
            wacLayer.gamma = 1.02;

            // Optional LOLA shaded relief from Exploration Mode's trekLayers.ts
            if (TIER1_HILLSHADE_SPEC) {
              const shadeLabels = Array.from({ length: TIER1_HILLSHADE_SPEC.maxLevel + 1 }, (_, i) => String(i));
              const shadeProvider = new Cesium.WebMapTileServiceImageryProvider({
                url: TIER1_HILLSHADE_SPEC.urlTemplate,
                layer: TIER1_HILLSHADE_SPEC.wmtsLayerId,
                style: "default",
                format: "image/png",
                tileMatrixSetID: "default028mm",
                tileMatrixLabels: shadeLabels,
                tilingScheme: geoScheme,
                rectangle: Cesium.Rectangle.fromDegrees(...TIER1_HILLSHADE_SPEC.bounds),
                maximumLevel: TIER1_HILLSHADE_SPEC.maxLevel,
                ellipsoid: Cesium.Ellipsoid.MOON,
                credit: new Cesium.Credit(`NASA Moon Trek (${TIER1_HILLSHADE_SPEC.instrument})`),
              });
              shadeProvider.errorEvent.addEventListener(() => {
                // Silent ignore on optional relief layer
              });
              shadeLayer = viewer.imageryLayers.addImageryProvider(shadeProvider, insertIdx + 1);
              shadeLayer.alpha = 0.22;
            }

            updateBaseTier("tier1_online");
          } catch {
            // Silently remain on Tier 2 / Tier 3
          }
        };

        void mountTier2Offline().then(() => mountTier1Online());

        const ctrl = viewer.scene.screenSpaceCameraController;
        ctrl.enableRotate = true;
        ctrl.enableTranslate = true;
        ctrl.enableZoom = true;
        ctrl.enableTilt = true;
        ctrl.enableLook = true;
        ctrl.minimumZoomDistance = 120;
        ctrl.maximumZoomDistance = 15_000_000;

        const gridDs = new Cesium.CustomDataSource("lunaris-discovery-grid");
        void viewer.dataSources.add(gridDs);
        gridDsRef.current = gridDs;

        const fpDs = new Cesium.CustomDataSource("lunaris-discovery-footprints");
        void viewer.dataSources.add(fpDs);
        footprintDsRef.current = fpDs;

        viewerRef.current = viewer;
        (host as unknown as { __cesiumViewer?: CesiumNS.Viewer }).__cesiumViewer = viewer;

        viewer.camera.setView({
          destination: Cesium.Cartesian3.fromDegrees(0, 10, 4_200_000, Cesium.Ellipsoid.MOON),
          orientation: { heading: 0, pitch: Cesium.Math.toRadians(-90), roll: 0 },
        });

        const handleMove = () => {
          try {
            const carto = Cesium.Ellipsoid.MOON.cartesianToCartographic(viewer.camera.position);
            if (carto) {
              const lonDeg = normalizeLonEast180(Cesium.Math.toDegrees(carto.longitude));
              const latDeg = Cesium.Math.toDegrees(carto.latitude);
              setCameraAltM(carto.height);
              onCameraChange({
                lonDeg,
                latDeg,
                altitudeM: carto.height,
              });
              const rect = viewer.camera.computeViewRectangle(Cesium.Ellipsoid.MOON);
              if (rect) {
                const pad = Math.min(2.0, Math.max(0.05, carto.height / 150_000));
                setCameraViewBounds([
                  Cesium.Math.toDegrees(rect.west) - pad,
                  Cesium.Math.toDegrees(rect.south) - pad,
                  Cesium.Math.toDegrees(rect.east) + pad,
                  Cesium.Math.toDegrees(rect.north) + pad,
                ]);
              } else {
                const span = Math.max(0.25, carto.height / 50_000);
                setCameraViewBounds([lonDeg - span, latDeg - span, lonDeg + span, latDeg + span]);
              }
            }
          } catch {
            // Ignore transient teardown errors
          }
        };
        viewer.camera.percentageChanged = 0.05;
        const removeMove = viewer.camera.changed.addEventListener(handleMove);
        const removeMoveEnd = viewer.camera.moveEnd.addEventListener(handleMove);
        handleMove();

        const clickHandler = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas);
        clickHandler.setInputAction((movement: { position: CesiumNS.Cartesian2 }) => {
          const picked = viewer.scene.pick(movement.position) as { id?: { id?: string } } | undefined;
          const entityId = picked?.id?.id;
          if (typeof entityId === "string" && entityId.startsWith("disc_fp_")) {
            onSelectRef.current?.(entityId.slice("disc_fp_".length));
            return;
          }
          const ray = viewer.camera.getPickRay(movement.position);
          const cartesian = ray ? viewer.scene.globe.pick(ray, viewer.scene) : undefined;
          if (!cartesian) return;
          const carto = Cesium.Ellipsoid.MOON.cartesianToCartographic(cartesian);
          if (!carto) return;
          onInspectRef.current?.({
            lonDeg: Number(normalizeLonEast180(Cesium.Math.toDegrees(carto.longitude)).toFixed(4)),
            latDeg: Number(Cesium.Math.toDegrees(carto.latitude).toFixed(4)),
          });
        }, Cesium.ScreenSpaceEventType.LEFT_CLICK);

        clickHandler.setInputAction((movement: { endPosition: CesiumNS.Cartesian2 }) => {
          const picked = viewer.scene.pick(movement.endPosition) as { id?: { id?: string } } | undefined;
          const entityId = picked?.id?.id;
          if (typeof entityId === "string" && entityId.startsWith("disc_fp_")) {
            setHoveredDiscoveryId(entityId.slice("disc_fp_".length));
            return;
          }
          const ray = viewer.camera.getPickRay(movement.endPosition);
          const cartesian = ray ? viewer.scene.globe.pick(ray, viewer.scene) : undefined;
          if (!cartesian) {
            setHoveredDiscoveryId(null);
            return;
          }
          const carto = Cesium.Ellipsoid.MOON.cartesianToCartographic(cartesian);
          if (!carto) {
            setHoveredDiscoveryId(null);
            return;
          }
          const lon = normalizeLonEast180(Cesium.Math.toDegrees(carto.longitude));
          const lat = Cesium.Math.toDegrees(carto.latitude);
          const hit = discoveriesRef.current.find((d) => {
            const [w, s, e, n] = d.registration.boundsLonLatDeg;
            return d.visible && lon >= w && lon <= e && lat >= s && lat <= n;
          });
          setHoveredDiscoveryId(hit?.id ?? null);
        }, Cesium.ScreenSpaceEventType.MOUSE_MOVE);

        const scratchWinCenter = new Cesium.Cartesian2();
        const scratchWinSw = new Cesium.Cartesian2();
        const scratchWinNe = new Cesium.Cartesian2();
        const scratchToCenter = new Cesium.Cartesian3();

        const removePostRender = viewer.scene.postRender.addEventListener(() => {
          const el = beaconElRef.current;
          const target = beaconTargetRef.current;
          if (!el || !target || viewer.isDestroyed()) {
            if (el) el.style.opacity = "0";
            return;
          }

          // Horizon occlusion check: hide if target is on the far side of the Moon
          Cesium.Cartesian3.subtract(target.centerWorld, viewer.camera.positionWC, scratchToCenter);
          if (Cesium.Cartesian3.dot(scratchToCenter, target.centerNormal) > 0) {
            el.style.opacity = "0";
            return;
          }

          const winCenter = Cesium.SceneTransforms.worldToWindowCoordinates(
            viewer.scene,
            target.centerWorld,
            scratchWinCenter
          );
          if (!winCenter || !Number.isFinite(winCenter.x) || !Number.isFinite(winCenter.y)) {
            el.style.opacity = "0";
            return;
          }

          // Measure projected footprint size in screen pixels; fade beacon out smoothly above ~40 px
          let beaconAlpha = 1.0;
          const winSw = Cesium.SceneTransforms.worldToWindowCoordinates(
            viewer.scene,
            target.swWorld,
            scratchWinSw
          );
          const winNe = Cesium.SceneTransforms.worldToWindowCoordinates(
            viewer.scene,
            target.neWorld,
            scratchWinNe
          );
          if (winSw && winNe) {
            const diagPx = Math.hypot(winNe.x - winSw.x, winNe.y - winSw.y);
            // Smoothstep fade from 1 -> 0 across 28 px .. 52 px (midpoint 40 px)
            const t = Math.max(0, Math.min(1, (diagPx - 28) / 24));
            beaconAlpha = 1.0 - t * t * (3 - 2 * t);
          }

          el.style.transform = `translate3d(${winCenter.x.toFixed(1)}px, ${winCenter.y.toFixed(1)}px, 0)`;
          el.style.opacity = beaconAlpha > 0.01 ? beaconAlpha.toFixed(3) : "0";
        });

        const resizeObserver = new ResizeObserver(() => {
          if (!viewer.isDestroyed()) viewer.resize();
        });
        resizeObserver.observe(host);

        setReady(true);
        teardown = () => {
          clickHandler.destroy();
          resizeObserver.disconnect();
          removeMove();
          removeMoveEnd();
          removePreRender();
          removePostRender();
          for (const entry of tileMap.values()) {
            if (!viewer.isDestroyed()) viewer.scene.primitives.remove(entry.primitive);
          }
          tileMap.clear();
          for (const entry of patchMap.values()) {
            if (!viewer.isDestroyed()) {
              viewer.scene.primitives.remove(entry.innerPrim);
              viewer.scene.primitives.remove(entry.outerPrim);
            }
          }
          patchMap.clear();
          sciMap.clear();
          surfaceMaterialRef.current = null;
          selectedTileWorldRef.current = null;
          gridDsRef.current = null;
          footprintDsRef.current = null;
          viewerRef.current = null;
          delete (host as unknown as { __cesiumViewer?: CesiumNS.Viewer }).__cesiumViewer;
          Cesium.Ellipsoid.default = prevDefaultEllipsoid;
          if (!viewer.isDestroyed()) viewer.destroy();
        };
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setInitError(err instanceof Error ? err.message : "Failed to initialize Discovery Globe.");
        }
      });

    return () => {
      cancelled = true;
      setReady(false);
      if (teardown) teardown();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Measure selected tile & base statistics for local terrain brightness/contrast matching (~3x radius)
  useEffect(() => {
    const Cesium = cesiumRef.current;
    const mat = surfaceMaterialRef.current;
    if (!ready || !Cesium || !mat) return;

    const activeId = selectedDiscoveryId ?? currentDiscoveryId;
    const rec = discoveries.find((d) => d.id === activeId && d.visible) ?? null;
    if (!rec || blendingMode !== "seamless") {
      selectedTileWorldRef.current = null;
      mat.uniforms.u_statsActive = 0.0;
      mat.uniforms.u_boulderScale = 1.0;
      return;
    }

    let cancelled = false;
    const { centerLonDeg, centerLatDeg, boundsLonLatDeg } = rec.registration;
    const [w, s, e, n] = boundsLonLatDeg;
    const latRad = (centerLatDeg * Math.PI) / 180;
    const spanLonM = Math.abs(e - w) * (Math.PI / 180) * LUNAR_RADIUS_M * Math.max(0.15, Math.cos(latRad));
    const spanLatM = Math.abs(n - s) * (Math.PI / 180) * LUNAR_RADIUS_M;
    const radiusM = Math.max(120, Math.hypot(spanLonM, spanLatM) * 0.5);

    selectedTileWorldRef.current = Cesium.Cartesian3.fromDegrees(
      centerLonDeg,
      centerLatDeg,
      0,
      Cesium.Ellipsoid.MOON
    );
    mat.uniforms.u_tileRadiusM = radiusM;

    const intel =
      (intelligence?.dataset_id === rec.datasetId ? intelligence : null) ??
      intelligenceByDataset?.[rec.datasetId] ??
      null;
    mat.uniforms.u_boulderScale = computeBoulderDensityScale(intel?.boulder_count);

    void Promise.all([
      sampleBaseStatsAt(centerLonDeg, centerLatDeg),
      rec.previewUrl ? measureTilePhotometricStats(buildDiscoveryPreviewUrl(rec.previewUrl, 512)) : null,
    ]).then(([baseStats, tileStats]) => {
      if (cancelled || !surfaceMaterialRef.current) return;
      surfaceMaterialRef.current.uniforms.u_baseMeanLum = baseStats.meanLum;
      if (tileStats) {
        surfaceMaterialRef.current.uniforms.u_tileMeanLum = tileStats.meanLum;
        surfaceMaterialRef.current.uniforms.u_tileStdLum = tileStats.stdLum;
        surfaceMaterialRef.current.uniforms.u_statsActive = 1.0;
      } else {
        surfaceMaterialRef.current.uniforms.u_statsActive = 0.0;
      }
    });

    return () => {
      cancelled = true;
    };
  }, [ready, discoveries, selectedDiscoveryId, currentDiscoveryId, blendingMode, intelligence, intelligenceByDataset]);

  // Subtle lunar coordinate grid (30° meridians & parallels) on blank globe
  useEffect(() => {
    const Cesium = cesiumRef.current;
    const gridDs = gridDsRef.current;
    if (!ready || !Cesium || !gridDs) return;

    gridDs.entities.removeAll();
    if (!showCoordinateGrid) return;

    const gridColor = Cesium.Color.fromCssColorString("#38bdf8").withAlpha(0.16);
    const majorColor = Cesium.Color.fromCssColorString("#38bdf8").withAlpha(0.32);

    for (let lon = -150; lon <= 180; lon += 30) {
      const pts: CesiumNS.Cartesian3[] = [];
      for (let lat = -85; lat <= 85; lat += 5) {
        pts.push(Cesium.Cartesian3.fromDegrees(lon, lat, 1200, Cesium.Ellipsoid.MOON));
      }
      gridDs.entities.add({
        polyline: {
          positions: pts,
          width: lon === 0 ? 1.4 : 0.9,
          material: lon === 0 ? majorColor : gridColor,
        },
      });
    }

    for (let lat = -60; lat <= 60; lat += 30) {
      const pts: CesiumNS.Cartesian3[] = [];
      for (let lon = -180; lon <= 180; lon += 6) {
        pts.push(Cesium.Cartesian3.fromDegrees(lon, lat, 1200, Cesium.Ellipsoid.MOON));
      }
      gridDs.entities.add({
        polyline: {
          positions: pts,
          width: lat === 0 ? 1.4 : 0.9,
          material: lat === 0 ? majorColor : gridColor,
        },
      });
    }
  }, [ready, showCoordinateGrid]);

  // Dashed footprint outlines + 4 corner ticks (controlled by Borders toggle) + selected locator beacon target
  useEffect(() => {
    const Cesium = cesiumRef.current;
    const fpDs = footprintDsRef.current;
    if (!ready || !Cesium || !fpDs) return;

    fpDs.entities.removeAll();
    beaconTargetRef.current = null;

    // Smooth outline opacity fade below 2000 km; thins smoothly to 1 px below 10 km
    const altFadeT = Math.max(0, Math.min(1, (2_000_000 - cameraAltM) / 400_000));
    const outlineAltAlpha = altFadeT * altFadeT * (3 - 2 * altFadeT);
    const thinT = Math.max(0, Math.min(1, (cameraAltM - 5_000) / 25_000));
    const thinSmooth = thinT * thinT * (3 - 2 * thinT);

    for (const rec of discoveries) {
      const showThis = rec.visible && (!currentImageOnly || rec.id === currentDiscoveryId);
      if (!showThis || !isValidLonLatBounds(rec.registration.boundsLonLatDeg)) continue;

      const isCurrent = rec.id === currentDiscoveryId;
      const isSelected = rec.id === (selectedDiscoveryId ?? currentDiscoveryId);
      const isHovered = rec.id === hoveredDiscoveryId;
      const placementTier: PlacementTier = placementById?.[rec.id] ?? "registered";
      const isNonRegistered = placementTier !== "registered";
      const highlightCss = isNonRegistered
        ? "#e2e8f0"
        : isCurrent
          ? "#22d3ee"
          : "#f59e0b";
      const { corners } = resolveFootprintCorners(rec.registration);

      if (isSelected) {
        const centerWorld = Cesium.Cartesian3.fromDegrees(
          rec.registration.centerLonDeg,
          rec.registration.centerLatDeg,
          30,
          Cesium.Ellipsoid.MOON
        );
        const centerNormal = Cesium.Ellipsoid.MOON.geodeticSurfaceNormal(
          centerWorld,
          new Cesium.Cartesian3()
        );
        beaconTargetRef.current = {
          centerWorld,
          centerNormal,
          swWorld: Cesium.Cartesian3.fromDegrees(corners[0][0], corners[0][1], 30, Cesium.Ellipsoid.MOON),
          neWorld: Cesium.Cartesian3.fromDegrees(corners[2][0], corners[2][1], 30, Cesium.Ellipsoid.MOON),
        };
      }

      const showBorder = (showFootprints && outlineAltAlpha > 0.01) || isHovered;
      const tierAlphaMul = isNonRegistered ? 0.78 : 1.0;
      const baseAlpha =
        (isHovered || isSelected ? 1.0 : 0.78) * tierAlphaMul * (isHovered ? 1.0 : outlineAltAlpha);
      const outlineWidth = Math.max(1.8, 1.4 + thinSmooth * (isSelected || isHovered ? 1.2 : 0.6));
      const polyHeights = [
        corners[0][0], corners[0][1], 42,
        corners[1][0], corners[1][1], 42,
        corners[2][0], corners[2][1], 42,
        corners[3][0], corners[3][1], 42,
        corners[0][0], corners[0][1], 42,
      ];

      fpDs.entities.add({
        id: `disc_fp_${rec.id}`,
        polyline: {
          show: showBorder,
          positions: Cesium.Cartesian3.fromDegreesArrayHeights(polyHeights, Cesium.Ellipsoid.MOON),
          width: outlineWidth,
          material: new Cesium.PolylineDashMaterialProperty({
            color: Cesium.Color.fromCssColorString(highlightCss).withAlpha(baseAlpha),
            dashLength: 14,
            dashPattern: 0b1111000011110000,
          }),
        },
        position: Cesium.Cartesian3.fromDegrees(
          rec.registration.centerLonDeg,
          rec.registration.centerLatDeg,
          24,
          Cesium.Ellipsoid.MOON
        ),
        point: {
          show: !isSelected && cameraAltM > 200_000,
          pixelSize: isCurrent ? 7 : 6,
          color: Cesium.Color.fromCssColorString(highlightCss),
          outlineColor: Cesium.Color.WHITE,
          outlineWidth: 1.5,
          disableDepthTestDistance: Number.POSITIVE_INFINITY,
        },
      });

      // 4 crisp corner ticks along each edge of the footprint
      if (showBorder) {
        const tickFrac = 0.12;
        const tickColor = Cesium.Color.fromCssColorString(highlightCss).withAlpha(Math.min(1, baseAlpha + 0.1));
        for (let ci = 0; ci < 4; ci++) {
          const prev = corners[(ci + 3) % 4];
          const curr = corners[ci];
          const next = corners[(ci + 1) % 4];
          const pA: [number, number] = [
            curr[0] + (prev[0] - curr[0]) * tickFrac,
            curr[1] + (prev[1] - curr[1]) * tickFrac,
          ];
          const pB: [number, number] = [
            curr[0] + (next[0] - curr[0]) * tickFrac,
            curr[1] + (next[1] - curr[1]) * tickFrac,
          ];
          fpDs.entities.add({
            id: `disc_fp_tick_${rec.id}_${ci}`,
            polyline: {
              positions: Cesium.Cartesian3.fromDegreesArrayHeights(
                [pA[0], pA[1], 46, curr[0], curr[1], 46, pB[0], pB[1], 46],
                Cesium.Ellipsoid.MOON
              ),
              width: Math.max(1.2, outlineWidth + 0.4),
              material: tickColor,
            },
          });
        }
      }
    }
  }, [
    ready,
    discoveries,
    selectedDiscoveryId,
    hoveredDiscoveryId,
    currentDiscoveryId,
    currentImageOnly,
    placementById,
    showFootprints,
    cameraAltM,
  ]);

  // Draped 16x16 tessellated tile meshes with photometric matching, feathered irregular edges & multi-scale LOD
  useEffect(() => {
    const Cesium = cesiumRef.current;
    const viewer = viewerRef.current;
    if (!ready || !Cesium || !viewer || viewer.isDestroyed()) return;

    let cancelled = false;
    const tileMap = tilePrimitiveMapRef.current;

    const visibleIds = new Set<string>();
    for (const rec of discoveries) {
      const showThis = rec.visible && (!currentImageOnly || rec.id === currentDiscoveryId);
      if (showThis && overlayEnabled.imagery && rec.previewUrl) {
        visibleIds.add(rec.id);
      }
    }

    // Dispose primitives for hidden or removed discoveries immediately (prevents GPU memory growth)
    for (const [id, entry] of tileMap.entries()) {
      if (!visibleIds.has(id)) {
        viewer.scene.primitives.remove(entry.primitive);
        tileMap.delete(id);
      }
    }

    const seamlessFlag = blendingMode === "seamless" ? 1.0 : 0.0;
    const currentAlt =
      Cesium.Ellipsoid.MOON.cartesianToCartographic(viewer.camera.position)?.height ?? 4_200_000;

    void Promise.all(
      discoveries.map(async (rec) => {
        if (cancelled || viewer.isDestroyed()) return;
        if (!visibleIds.has(rec.id) || !rec.previewUrl) return;

        const isSelected = rec.id === selectedDiscoveryId || rec.id === currentDiscoveryId;
        const targetMaxDim = isSelected ? 2048 : 512;
        const targetUrl = buildDiscoveryPreviewUrl(rec.previewUrl, targetMaxDim);
        const geoKey = `${targetUrl}@${rec.registration.centerLonDeg.toFixed(5)},${rec.registration.centerLatDeg.toFixed(5)}`;
        const existing = tileMap.get(rec.id);

        if (existing && (existing.url === geoKey || (!isSelected && existing.hiRes && existing.url.endsWith(`@${rec.registration.centerLonDeg.toFixed(5)},${rec.registration.centerLatDeg.toFixed(5)}`)))) {
          const hasBakedPatch =
            blendingMode === "seamless" && contextPatchMapRef.current.has(rec.id);
          existing.primitive.show = !hasBakedPatch;
          existing.material.uniforms.u_seamless = seamlessFlag;
          existing.material.uniforms.u_layerOpacity = overlayOpacities.imagery;
          existing.material.uniforms.u_altM = currentAlt;
          return;
        }

        try {
          const [img, baseStats, tileStats] = await Promise.all([
            new Promise<HTMLImageElement>((resolve, reject) => {
              const el = new Image();
              el.crossOrigin = "anonymous";
              el.onload = () => resolve(el);
              el.onerror = () => reject(new Error("Tile image failed"));
              el.src = targetUrl;
            }),
            sampleBaseStatsAt(rec.registration.centerLonDeg, rec.registration.centerLatDeg),
            measureTilePhotometricStats(targetUrl),
          ]);
          if (cancelled || viewer.isDestroyed()) return;

          const latestExisting = tileMap.get(rec.id);
          if (latestExisting) {
            viewer.scene.primitives.remove(latestExisting.primitive);
            tileMap.delete(rec.id);
          }

          const { corners, aspect } = resolveFootprintCorners(rec.registration);
          const geometry = buildDrapedTileGeometry(Cesium, corners, 16, 2.5);
          const seed =
            Math.abs(rec.registration.centerLonDeg * 13.7 + rec.registration.centerLatDeg * 29.3) % 97.0;

          const material = new Cesium.Material({
            fabric: {
              type: "LunarisDiscoveryTile",
              uniforms: {
                u_image: img,
                u_altM: currentAlt,
                u_seamless: seamlessFlag,
                u_layerOpacity: overlayOpacities.imagery,
                u_aspect: new Cesium.Cartesian2(aspect[0], aspect[1]),
                u_seed: seed,
                u_tileMeanLum: tileStats.meanLum,
                u_tileBorderLum: tileStats.borderMeanLum,
                u_baseMeanLum: baseStats.meanLum,
                u_baseHueRgb: new Cesium.Cartesian3(
                  baseStats.hueRgb[0],
                  baseStats.hueRgb[1],
                  baseStats.hueRgb[2]
                ),
              },
              source: DISCOVERY_TILE_MATERIAL_GLSL,
            },
            translucent: true,
          });

          const appearance = new Cesium.MaterialAppearance({
            material,
            flat: true, // No double lighting: NAC imagery already carries its own solar shading
            translucent: true,
            faceForward: true,
            renderState: {
              depthTest: { enabled: true },
              depthMask: false,
            },
          });

          const primitive = new Cesium.Primitive({
            geometryInstances: new Cesium.GeometryInstance({ geometry }),
            appearance,
            asynchronous: false,
            releaseGeometryInstances: true,
          });

          const hasBakedPatch =
            blendingMode === "seamless" && contextPatchMapRef.current.has(rec.id);
          primitive.show = !hasBakedPatch;
          viewer.scene.primitives.add(primitive, 0);
          tileMap.set(rec.id, { primitive, material, hiRes: isSelected, url: geoKey });
        } catch {
          // Silently skip unreachable tile preview while keeping outline/beacon intact
        }
      })
    );

    return () => {
      cancelled = true;
    };
  }, [
    ready,
    discoveries,
    selectedDiscoveryId,
    currentDiscoveryId,
    currentImageOnly,
    blendingMode,
    overlayEnabled.imagery,
    overlayOpacities.imagery,
  ]);

  // Round-2 Web Worker baked context patches (spectrum-matched regolith, craters, boulders, Laplacian blend)
  // Baked only for the selected tile and nearby visible tiles (LRU 4); falls back silently to Round-1 look.
  useEffect(() => {
    const Cesium = cesiumRef.current;
    const viewer = viewerRef.current;
    if (!ready || !Cesium || !viewer || viewer.isDestroyed()) return;

    let cancelled = false;
    const patchMap = contextPatchMapRef.current;
    const tileMap = tilePrimitiveMapRef.current;
    const isSeamless = blendingMode === "seamless" && overlayEnabled.imagery;

    if (!isSeamless) {
      for (const [id, entry] of patchMap.entries()) {
        entry.innerPrim.show = false;
        entry.outerPrim.show = false;
        const raw = tileMap.get(id);
        if (raw) raw.primitive.show = true;
      }
      if (surfaceMaterialRef.current) {
        surfaceMaterialRef.current.uniforms.u_suppressDimples = 0.0;
      }
      return;
    }

    const activeId = selectedDiscoveryId ?? currentDiscoveryId;
    const activeRec = discoveries.find((d) => d.id === activeId && d.visible && d.previewUrl) ?? null;

    // Pick selected tile + any visible tile within ~3 footprint widths of the selected tile (max 4)
    const bakeTargets: RegisteredDiscoveryRecord[] = [];
    if (activeRec && (!currentImageOnly || activeRec.id === currentDiscoveryId)) {
      bakeTargets.push(activeRec);
      const { corners: ac } = resolveFootprintCorners(activeRec.registration);
      const aSpan = computeFootprintSpanMeters(ac, activeRec.registration.centerLatDeg);
      const nearRadiusM = Math.max(aSpan.widthM, aSpan.heightM) * 3.2;
      const cosLat = Math.max(0.15, Math.cos((activeRec.registration.centerLatDeg * Math.PI) / 180));
      const mPerDegLat = (Math.PI * LUNAR_RADIUS_M) / 180;
      const mPerDegLon = mPerDegLat * cosLat;

      for (const rec of discoveries) {
        if (bakeTargets.length >= 4) break;
        if (rec.id === activeRec.id || !rec.visible || !rec.previewUrl) continue;
        if (currentImageOnly && rec.id !== currentDiscoveryId) continue;
        const dM = Math.hypot(
          (rec.registration.centerLonDeg - activeRec.registration.centerLonDeg) * mPerDegLon,
          (rec.registration.centerLatDeg - activeRec.registration.centerLatDeg) * mPerDegLat
        );
        if (dM <= nearRadiusM) {
          bakeTargets.push(rec);
        }
      }
    }

    const targetIds = new Set(bakeTargets.map((r) => r.id));

    // Dispose evicted patches so GPU memory stays flat across selection changes
    for (const [id, entry] of patchMap.entries()) {
      if (!targetIds.has(id)) {
        viewer.scene.primitives.remove(entry.innerPrim);
        viewer.scene.primitives.remove(entry.outerPrim);
        patchMap.delete(id);
        const raw = tileMap.get(id);
        if (raw) raw.primitive.show = true;
      }
    }

    const currentAlt =
      Cesium.Ellipsoid.MOON.cartesianToCartographic(viewer.camera.position)?.height ?? 4_200_000;

    // Derive local sun azimuth from LUNAR_SUN_DIR_FIXED (default ~295 deg, low 68 deg incidence)
    const sunAzimuthDeg = 295;
    const sunIncidenceDeg = 68;

    void (async () => {
      for (const rec of bakeTargets) {
        if (cancelled || viewer.isDestroyed() || !rec.previewUrl) return;
        const intel =
          (intelligence?.dataset_id === rec.datasetId ? intelligence : null) ??
          intelligenceByDataset?.[rec.datasetId] ??
          null;
        const boulderCount = intel?.boulder_count ?? 35;
        const patchKey = `${rec.id}|${boulderCount}|${rec.registration.centerLonDeg.toFixed(5)},${rec.registration.centerLatDeg.toFixed(5)}`;
        const existing = patchMap.get(rec.id);

        if (existing && existing.key === patchKey) {
          existing.innerPrim.show = true;
          existing.outerPrim.show = true;
          existing.innerMat.uniforms.u_layerOpacity = overlayOpacities.imagery;
          existing.outerMat.uniforms.u_layerOpacity = overlayOpacities.imagery;
          existing.innerMat.uniforms.u_altM = currentAlt;
          existing.outerMat.uniforms.u_altM = currentAlt;
          const raw = tileMap.get(rec.id);
          if (raw) raw.primitive.show = false;
          if (surfaceMaterialRef.current) {
            surfaceMaterialRef.current.uniforms.u_suppressDimples = 1.0;
          }
          continue;
        }

        try {
          const targetUrl = buildDiscoveryPreviewUrl(rec.previewUrl, 1024);
          const [img, baseStats] = await Promise.all([
            new Promise<HTMLImageElement>((resolve, reject) => {
              const el = new Image();
              el.crossOrigin = "anonymous";
              el.onload = () => resolve(el);
              el.onerror = () => reject(new Error("Context patch tile load failed"));
              el.src = targetUrl;
            }),
            sampleBaseStatsAt(rec.registration.centerLonDeg, rec.registration.centerLatDeg),
          ]);
          if (cancelled || viewer.isDestroyed()) return;

          const { corners } = resolveFootprintCorners(rec.registration);
          const { widthM, heightM } = computeFootprintSpanMeters(corners, rec.registration.centerLatDeg);
          const gsdM =
            rec.registration.resolutionMPerPx && rec.registration.resolutionMPerPx > 0
              ? rec.registration.resolutionMPerPx
              : widthM / Math.max(128, rec.registration.widthPx || 500);

          const boulders = (intel?.boulders ?? [])
            .filter((b) => typeof b.diameter_m === "number" && Number.isFinite(b.diameter_m) && b.diameter_m > 0.5)
            .slice(0, 120)
            .map((b) => ({ diameterM: b.diameter_m as number }));

          const baked = await discoveryContextPatchManager.bakePatch({
            imageId: rec.datasetId || rec.id,
            tileImg: img,
            tileWidthM: widthM,
            tileHeightM: heightM,
            gsdMPerPx: gsdM,
            sunAzimuthDeg,
            sunIncidenceDeg,
            baseMeanLum: baseStats.meanLum,
            baseHueRgb: baseStats.hueRgb,
            boulderCount,
            boulders,
          });
          if (!baked || cancelled || viewer.isDestroyed()) continue;

          if (existing) {
            viewer.scene.primitives.remove(existing.innerPrim);
            viewer.scene.primitives.remove(existing.outerPrim);
            patchMap.delete(rec.id);
          }

          const seed =
            Math.abs(rec.registration.centerLonDeg * 13.7 + rec.registration.centerLatDeg * 29.3) % 97.0;

          const makePatchPrimitive = (
            imageUrl: string,
            scale: number,
            extraHeightM: number,
            featherInner: number,
            fadeStartM: number,
            fadeEndM: number
          ) => {
            const scaledCorners = scaleFootprintCorners(corners, scale);
            const geometry = buildDrapedTileGeometry(Cesium, scaledCorners, 16, extraHeightM);
            const material = new Cesium.Material({
              fabric: {
                type: "LunarisDiscoveryContextPatch",
                uniforms: {
                  u_image: imageUrl,
                  u_altM: currentAlt,
                  u_layerOpacity: overlayOpacities.imagery,
                  u_fadeStartM: fadeStartM,
                  u_fadeEndM: fadeEndM,
                  u_featherInner: featherInner,
                  u_seed: seed,
                },
                source: DISCOVERY_CONTEXT_PATCH_MATERIAL_GLSL,
              },
              translucent: true,
            });
            const appearance = new Cesium.MaterialAppearance({
              material,
              flat: true,
              translucent: true,
              faceForward: true,
              renderState: {
                depthTest: { enabled: true },
                depthMask: false,
              },
            });
            const primitive = new Cesium.Primitive({
              geometryInstances: new Cesium.GeometryInstance({ geometry }),
              appearance,
              asynchronous: false,
              releaseGeometryInstances: true,
            });
            viewer.scene.primitives.add(primitive, 0);
            return { primitive, material };
          };

          // Insert inner first then outer at index 0 so draw order is: outer (0) -> inner (1) -> DataSourceDisplay (borders on top)
          const inner = makePatchPrimitive(baked.innerUrl, baked.innerScale, 1.5, 0.72, 60_000, 10_000);
          const outer = makePatchPrimitive(baked.outerUrl, baked.outerScale, 0.0, 0.46, 60_000, 14_000);

          patchMap.set(rec.id, {
            innerPrim: inner.primitive,
            innerMat: inner.material,
            outerPrim: outer.primitive,
            outerMat: outer.material,
            key: patchKey,
          });

          const raw = tileMap.get(rec.id);
          if (raw) raw.primitive.show = false;
          if (surfaceMaterialRef.current) {
            surfaceMaterialRef.current.uniforms.u_suppressDimples = 1.0;
          }
        } catch {
          // Silent fallback: Round-1 draped feathered tile + globe detail remains visible
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [
    ready,
    discoveries,
    selectedDiscoveryId,
    currentDiscoveryId,
    currentImageOnly,
    blendingMode,
    overlayEnabled.imagery,
    overlayOpacities.imagery,
    intelligence,
    intelligenceByDataset,
  ]);

  // Pre-fetch intelligence for visible discoveries in or near the viewport at regional/close zoom
  useEffect(() => {
    if (!ready || cameraAltM > 80_000) return;
    const inViewIds: string[] = [];
    for (const rec of discoveries) {
      const showThis = rec.visible && (!currentImageOnly || rec.id === currentDiscoveryId);
      if (!showThis) continue;
      if (cameraViewBounds && !rectsIntersect(rec.registration.boundsLonLatDeg, cameraViewBounds)) {
        continue;
      }
      inViewIds.push(rec.datasetId);
    }
    if (inViewIds.length > 0) {
      onViewportDatasetsRef.current?.(inViewIds);
    }
  }, [ready, discoveries, currentImageOnly, currentDiscoveryId, cameraAltM, cameraViewBounds]);

  // Scientific raster overlays (density, composite_hazard, dem/slope) — boulder vector overlays removed from Discovery Mode
  useEffect(() => {
    const Cesium = cesiumRef.current;
    const viewer = viewerRef.current;
    if (!ready || !Cesium || !viewer || viewer.isDestroyed()) return;

    let cancelled = false;
    const sciMap = scienceLayerMapRef.current;
    for (const layer of sciMap.values()) {
      viewer.imageryLayers.remove(layer, true);
    }
    sciMap.clear();

    if (!intelligence) return;
    const matchingRec = discoveries.find((d) => d.datasetId === intelligence.dataset_id);
    const isIntelVisible =
      matchingRec !== undefined &&
      matchingRec.visible &&
      (!currentImageOnly || matchingRec.id === currentDiscoveryId);
    if (!isIntelVisible) return;

    const rect = Cesium.Rectangle.fromDegrees(...intelligence.bounds_lonlat_deg);
    const wanted: Array<{ key: string; url: string; alpha: number }> = [];
    for (const ov of intelligence.overlays) {
      if (ov.availability_status !== "AVAILABLE") continue;
      if (ov.layer_id === "boulder_density" && overlayEnabled.density) {
        wanted.push({ key: ov.layer_id, url: `${DEFAULT_BACKEND_URL}${ov.preview_url}`, alpha: overlayOpacities.density });
      } else if (ov.layer_id === "composite_hazard" && overlayEnabled.hazard) {
        wanted.push({ key: ov.layer_id, url: `${DEFAULT_BACKEND_URL}${ov.preview_url}`, alpha: overlayOpacities.hazard });
      } else if ((ov.layer_id === "dem" || ov.layer_id === "slope") && overlayEnabled.terrain) {
        wanted.push({ key: ov.layer_id, url: `${DEFAULT_BACKEND_URL}${ov.preview_url}`, alpha: overlayOpacities.terrain });
      }
    }

    void (async () => {
      for (const item of wanted) {
        try {
          const provider = await Cesium.SingleTileImageryProvider.fromUrl(item.url, {
            rectangle: rect,
            ellipsoid: Cesium.Ellipsoid.MOON,
          });
          if (!cancelled && !viewer.isDestroyed()) {
            const layer = viewer.imageryLayers.addImageryProvider(provider);
            layer.alpha = item.alpha;
            sciMap.set(item.key, layer);
            viewer.scene.requestRender();
          }
        } catch {
          // Optional overlay preview unavailable
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [
    ready,
    intelligence,
    discoveries,
    currentImageOnly,
    currentDiscoveryId,
    overlayEnabled.density,
    overlayEnabled.hazard,
    overlayEnabled.terrain,
    overlayOpacities.density,
    overlayOpacities.hazard,
    overlayOpacities.terrain,
  ]);

  // Camera commands (reset / zoom)
  useEffect(() => {
    const Cesium = cesiumRef.current;
    const viewer = viewerRef.current;
    if (!ready || !Cesium || !viewer || viewer.isDestroyed() || !cameraCommand) return;

    const prefersReduced =
      typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (cameraCommand.kind === "reset") {
      viewer.camera.flyTo({
        destination: Cesium.Cartesian3.fromDegrees(0, 10, 4_200_000, Cesium.Ellipsoid.MOON),
        orientation: { heading: 0, pitch: Cesium.Math.toRadians(-90), roll: 0 },
        duration: prefersReduced ? 0 : 0.7,
      });
    } else {
      const carto = Cesium.Ellipsoid.MOON.cartesianToCartographic(viewer.camera.position);
      const step = Math.max(400, (carto?.height ?? 2000) * 0.35);
      if (cameraCommand.kind === "zoom_in") viewer.camera.zoomIn(step);
      else viewer.camera.zoomOut(step);
    }
    viewer.scene.requestRender();
  }, [ready, cameraCommand]);

  // Two-stage gentle fly-to: (1) rotate to center at current altitude (~1.2s), (2) descend to ~1.9 km (~2.5s)
  useEffect(() => {
    const Cesium = cesiumRef.current;
    const viewer = viewerRef.current;
    if (!ready || !Cesium || !viewer || viewer.isDestroyed() || !flyToDiscovery) return;

    const { registration } = flyToDiscovery.record;
    if (!isValidLonLatBounds(registration.boundsLonLatDeg)) return;
    const [w, s, e, n] = registration.boundsLonLatDeg;
    const spanDeg = Math.max(Math.abs(e - w), Math.abs(n - s), 0.008);
    const targetAltM = Math.max(1_900, Math.min(180_000, spanDeg * 140_000));
    const prefersReduced =
      typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    let cancelled = false;
    viewer.camera.cancelFlight();

    if (prefersReduced) {
      viewer.camera.setView({
        destination: Cesium.Cartesian3.fromDegrees(
          registration.centerLonDeg,
          registration.centerLatDeg,
          targetAltM,
          Cesium.Ellipsoid.MOON
        ),
        orientation: { heading: 0, pitch: Cesium.Math.toRadians(-90), roll: 0 },
      });
      return;
    }

    const curCarto = Cesium.Ellipsoid.MOON.cartesianToCartographic(viewer.camera.position);
    const stage1AltM = Math.max(curCarto?.height ?? 4_200_000, targetAltM);

    viewer.camera.flyTo({
      destination: Cesium.Cartesian3.fromDegrees(
        registration.centerLonDeg,
        registration.centerLatDeg,
        stage1AltM,
        Cesium.Ellipsoid.MOON
      ),
      orientation: { heading: 0, pitch: Cesium.Math.toRadians(-90), roll: 0 },
      duration: 1.2,
      easingFunction: Cesium.EasingFunction.SINUSOIDAL_IN_OUT,
      complete: () => {
        if (cancelled || viewer.isDestroyed()) return;
        viewer.camera.flyTo({
          destination: Cesium.Cartesian3.fromDegrees(
            registration.centerLonDeg,
            registration.centerLatDeg,
            targetAltM,
            Cesium.Ellipsoid.MOON
          ),
          orientation: { heading: 0, pitch: Cesium.Math.toRadians(-90), roll: 0 },
          duration: 2.5,
          easingFunction: Cesium.EasingFunction.SINUSOIDAL_IN_OUT,
        });
      },
    });

    return () => {
      cancelled = true;
    };
  }, [ready, flyToDiscovery]);

  const activeBeaconRecord = (() => {
    const activeId = selectedDiscoveryId ?? currentDiscoveryId;
    if (!activeId) return null;
    const rec = discoveries.find((d) => d.id === activeId && d.visible) ?? null;
    if (!rec || !isValidLonLatBounds(rec.registration.boundsLonLatDeg)) return null;
    if (currentImageOnly && rec.id !== currentDiscoveryId) return null;
    return rec;
  })();
  const beaconPlacement: PlacementTier = activeBeaconRecord
    ? (placementById?.[activeBeaconRecord.id] ?? "registered")
    : "registered";
  const beaconIsNonRegistered = beaconPlacement !== "registered";
  const beaconIsCurrent = !beaconIsNonRegistered && activeBeaconRecord?.id === currentDiscoveryId;
  const beaconColor = beaconIsNonRegistered
    ? "#cbd5e1"
    : beaconIsCurrent
      ? "#22d3ee"
      : "#f59e0b";
  const beaconCoordText = activeBeaconRecord
    ? beaconPlacement === "illustrative"
      ? "Location not indexed"
      : beaconPlacement === "approximate"
        ? `~${formatLunarLonLat(
            activeBeaconRecord.registration.centerLonDeg,
            activeBeaconRecord.registration.centerLatDeg
          )}`
        : formatLunarLonLat(
            activeBeaconRecord.registration.centerLonDeg,
            activeBeaconRecord.registration.centerLatDeg
          )
    : "";

  return (
    <div className="relative h-full w-full overflow-hidden bg-[#05070c]">
      <style>{`
        @keyframes lunaris-beacon-pulse {
          0%, 100% { width: 16px; height: 16px; opacity: 0.92; }
          50% { width: 20px; height: 20px; opacity: 0.42; }
        }
        .lunaris-beacon-ring {
          animation: lunaris-beacon-pulse 2.4s ease-in-out infinite;
        }
        @media (prefers-reduced-motion: reduce) {
          .lunaris-beacon-ring { animation: none; width: 18px; height: 18px; opacity: 0.85; }
        }
      `}</style>
      <div ref={hostRef} className="h-full w-full" data-testid="discovery-moon-host" />

      {/* Screen-space-constant orbital locator beacon (fades smoothly as footprint exceeds ~40 px) */}
      {activeBeaconRecord && (
        <div
          ref={beaconElRef}
          data-testid="discovery-locator-beacon"
          className="pointer-events-none absolute top-0 left-0 z-10 will-change-transform"
          style={{ opacity: 0 }}
        >
          {/* 2 px center dot */}
          <div
            className="absolute -translate-x-1/2 -translate-y-1/2 rounded-full"
            style={{ width: 2, height: 2, backgroundColor: beaconColor }}
          />
          {/* Pulsing 16-20 px ring (2.4 s cycle) */}
          <div
            className="lunaris-beacon-ring absolute -translate-x-1/2 -translate-y-1/2 rounded-full"
            style={{ border: `1.25px solid ${beaconColor}`, boxShadow: `0 0 8px ${beaconColor}55` }}
          />
          {/* Thin leader line + compact coordinate label */}
          <svg
            width="32"
            height="20"
            viewBox="0 0 32 20"
            className="absolute overflow-visible"
            style={{ left: 8, top: -18 }}
          >
            <polyline
              points="0,18 12,6 32,6"
              fill="none"
              stroke={beaconColor}
              strokeOpacity="0.8"
              strokeWidth="1"
            />
          </svg>
          <div
            className="absolute rounded border px-1.5 py-0.5 font-mono-tech text-[10px] leading-tight whitespace-nowrap backdrop-blur-sm"
            style={{
              left: 40,
              top: -22,
              borderColor: `${beaconColor}66`,
              backgroundColor: "rgba(5, 7, 12, 0.78)",
              color: beaconIsNonRegistered ? "#e2e8f0" : beaconIsCurrent ? "#a5f3fc" : "#fde68a",
            }}
          >
            <div className="font-semibold">{activeBeaconRecord.datasetName}</div>
            <div className="text-[9px] text-[var(--text-secondary)]">{beaconCoordText}</div>
          </div>
        </div>
      )}

      {!ready && !initError && (
        <div className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center gap-2 text-xs text-[var(--text-secondary)]">
          <Loader2 className="h-4 w-4 animate-spin text-[var(--accent-primary)]" />
          <span>Initializing Blank Discovery Globe (IAU_2015:30100)...</span>
        </div>
      )}
      {initError && (
        <div className="glass-hud absolute bottom-16 left-4 z-20 flex max-w-md items-center gap-2 rounded-lg border border-amber-500/40 bg-amber-950/80 px-3 py-2 text-xs text-amber-200">
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
          <span>{initError}</span>
        </div>
      )}
    </div>
  );
}
