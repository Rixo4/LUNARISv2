"use client";

import React, { useEffect, useRef, useState } from "react";
import type * as CesiumNS from "cesium";
import { AlertTriangle, Loader2 } from "lucide-react";
import { DEFAULT_BACKEND_URL } from "@/lib/api/client";
import { LUNAR_RADIUS_M, normalizeLonEast180 } from "@/lib/lunar/coordinates";
import type { RegisteredDiscoveryRecord } from "@/lib/lunar/discoveryLocalization";
import {
  computeBoulderDensityScale,
  computeMetricAnchorSplit,
  DISCOVERY_GLOBE_MATERIAL_GLSL,
  formatBaseProvenance,
  LUNAR_SUN_DIR_FIXED,
  measureTilePhotometricStats,
  probeTier1Online,
  sampleBaseStatsAt,
  selectOfflineMoonAlbedoUrl,
  TIER1_HILLSHADE_SPEC,
  TIER1_WAC_SPEC,
  TIER2_ALBEDO_2K,
  TIER2_NORMAL_4K,
  type BaseTerrainTier,
} from "@/lib/lunar/discoveryTerrain";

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
  const imageryMapRef = useRef<Map<string, { layer: CesiumNS.ImageryLayer; hiRes: boolean }>>(new Map());
  const scienceLayerMapRef = useRef<Map<string, CesiumNS.ImageryLayer>>(new Map());
  const surfaceMaterialRef = useRef<CesiumNS.Material | null>(null);
  const selectedTileWorldRef = useRef<CesiumNS.Cartesian3 | null>(null);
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
    const imageryMap = imageryMapRef.current;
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
        blankMoonGlobe.maximumScreenSpaceError = 1.25;
        blankMoonGlobe.tileCacheSize = 256;
        blankMoonGlobe.preloadAncestors = true;
        blankMoonGlobe.loadingDescendantLimit = 20;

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
          requestRenderMode: false,
          msaaSamples: 4,
        });

        viewer.scene.backgroundColor = Cesium.Color.fromCssColorString("#05070c");
        viewer.scene.postProcessStages.fxaa.enabled = true;
        viewer.scene.logarithmicDepthBuffer = true;
        if (typeof window !== "undefined") {
          viewer.resolutionScale = Math.min(window.devicePixelRatio || 1, 2);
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
              u_sunDirWorld: sunDirWorld,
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
        const scratchEnu = new Cesium.Matrix4();
        let lastAnchorKey = "";
        let cachedAnchorWorld = new Cesium.Cartesian3();
        let cachedEastWorld = new Cesium.Cartesian3(1, 0, 0);
        let cachedNorthWorld = new Cesium.Cartesian3(0, 1, 0);

        const removePreRender = viewer.scene.preRender.addEventListener(() => {
          if (viewer.isDestroyed()) return;
          const carto = Cesium.Ellipsoid.MOON.cartesianToCartographic(viewer.camera.position);
          if (!carto) return;
          const altM = Math.max(10, carto.height);
          surfaceMaterial.uniforms.u_altM = altM;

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

            const viewMat = viewer.camera.viewMatrix;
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
          imageryMap.clear();
          sciMap.clear();
          surfaceMaterialRef.current = null;
          selectedTileWorldRef.current = null;
          gridDsRef.current = null;
          footprintDsRef.current = null;
          viewerRef.current = null;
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

  // Progressive footprint markers & multi-resolution Discovery pyramid layer (Parent LROC NAC strips + composited crops)
  useEffect(() => {
    const Cesium = cesiumRef.current;
    const viewer = viewerRef.current;
    const fpDs = footprintDsRef.current;
    if (!ready || !Cesium || !viewer || viewer.isDestroyed() || !fpDs) return;

    let cancelled = false;
    const imageryMap = imageryMapRef.current;
    fpDs.entities.removeAll();

    const activeIds = new Set(discoveries.map((d) => d.id));
    for (const [id, entry] of imageryMap.entries()) {
      if (!activeIds.has(id)) {
        viewer.imageryLayers.remove(entry.layer, true);
        imageryMap.delete(id);
      }
    }

    const footprintZoomActive = cameraAltM <= 350_000;
    const detailZoomActive = cameraAltM <= 180_000;
    const nativeZoomActive = cameraAltM <= 45_000;

    for (const rec of discoveries) {
      const showThis = rec.visible && (!currentImageOnly || rec.id === currentDiscoveryId);
      if (!showThis) continue;
      const [w, s, e, n] = rec.registration.boundsLonLatDeg;
      const isCurrent = rec.id === currentDiscoveryId;
      const isSelected = rec.id === selectedDiscoveryId;
      const isHovered = rec.id === hoveredDiscoveryId;
      const showBorder =
        blendingMode === "original"
          ? footprintZoomActive || isHovered
          : showFootprints || isHovered;
      const showMarker =
        !footprintZoomActive || showFootprints || (blendingMode === "original" && isHovered);
      const highlightCss = isCurrent ? "#22d3ee" : "#f59e0b";
      const ring = rec.registration.footprintGeoJson?.coordinates?.[0];
      const polyFlat =
        ring && ring.length >= 4
          ? ring.flatMap((pt: number[]) => [pt[0], pt[1]])
          : [w, s, e, s, e, n, w, n, w, s];

      fpDs.entities.add({
        id: `disc_fp_${rec.id}`,
        polyline: {
          show: showBorder,
          positions: Cesium.Cartesian3.fromDegreesArray(polyFlat, Cesium.Ellipsoid.MOON),
          width: isSelected || isHovered ? 2.4 : 1.5,
          material: Cesium.Color.fromCssColorString(highlightCss).withAlpha(isHovered || isSelected ? 0.95 : 0.72),
        },
        position: Cesium.Cartesian3.fromDegrees(
          rec.registration.centerLonDeg,
          rec.registration.centerLatDeg,
          0,
          Cesium.Ellipsoid.MOON
        ),
        point: {
          show: showMarker,
          pixelSize: isCurrent || isSelected ? 9 : 7,
          color: Cesium.Color.fromCssColorString(highlightCss),
          outlineColor: Cesium.Color.WHITE,
          outlineWidth: 2,
          disableDepthTestDistance: Number.POSITIVE_INFINITY,
        },
        label: {
          show: showMarker,
          text: rec.datasetName,
          font: isCurrent || isSelected ? "600 12px Inter, sans-serif" : "11px Inter, sans-serif",
          fillColor: Cesium.Color.fromCssColorString(isCurrent ? "#a5f3fc" : "#fde68a"),
          outlineColor: Cesium.Color.fromCssColorString("#05070c"),
          outlineWidth: 3,
          style: Cesium.LabelStyle.FILL_AND_OUTLINE,
          pixelOffset: new Cesium.Cartesian2(0, -16),
          distanceDisplayCondition: new Cesium.DistanceDisplayCondition(0, 8_000_000),
          disableDepthTestDistance: Number.POSITIVE_INFINITY,
        },
      });
    }

    void (async () => {
      for (const rec of discoveries) {
        if (cancelled) return;
        const [w, s, e, n] = rec.registration.boundsLonLatDeg;
        const rect = Cesium.Rectangle.fromDegrees(w, s, e, n);
        const isCurrent = rec.id === currentDiscoveryId;
        const isSelected = rec.id === selectedDiscoveryId;
        const showThis = rec.visible && (!currentImageOnly || isCurrent);
        const shouldShowImagery = showThis && overlayEnabled.imagery && (detailZoomActive || isSelected || isCurrent);
        const wantsHiRes = nativeZoomActive || isSelected || isCurrent;
        const existingEntry = imageryMap.get(rec.id);

        if (existingEntry && (!wantsHiRes || existingEntry.hiRes)) {
          existingEntry.layer.show = shouldShowImagery;
          existingEntry.layer.alpha = overlayOpacities.imagery;
        } else if (rec.previewUrl && showThis) {
          try {
            const targetMaxDim = wantsHiRes ? 2048 : 512;
            const targetUrl = buildDiscoveryPreviewUrl(rec.previewUrl, targetMaxDim);
            const provider = await Cesium.SingleTileImageryProvider.fromUrl(targetUrl, {
              rectangle: rect,
              ellipsoid: Cesium.Ellipsoid.MOON,
            });
            if (!cancelled && !viewer.isDestroyed()) {
              if (existingEntry) {
                viewer.imageryLayers.remove(existingEntry.layer, true);
              }
              const layer = viewer.imageryLayers.addImageryProvider(provider);
              layer.minificationFilter = Cesium.TextureMinificationFilter.LINEAR;
              layer.magnificationFilter = Cesium.TextureMagnificationFilter.LINEAR;
              layer.show = shouldShowImagery;
              layer.alpha = overlayOpacities.imagery;
              imageryMap.set(rec.id, { layer, hiRes: wantsHiRes });
            }
          } catch {
            // Keep footprint outline visible even if preview raster is unreachable
          }
        } else if (existingEntry) {
          existingEntry.layer.show = false;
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
    hoveredDiscoveryId,
    currentDiscoveryId,
    currentImageOnly,
    blendingMode,
    showFootprints,
    overlayEnabled.imagery,
    overlayOpacities.imagery,
    cameraAltM,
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
  }, [ready, cameraCommand]);

  // Fly to a selected discovery footprint
  useEffect(() => {
    const Cesium = cesiumRef.current;
    const viewer = viewerRef.current;
    if (!ready || !Cesium || !viewer || viewer.isDestroyed() || !flyToDiscovery) return;

    const { registration } = flyToDiscovery.record;
    const [w, s, e, n] = registration.boundsLonLatDeg;
    const spanDeg = Math.max(Math.abs(e - w), Math.abs(n - s), 0.008);
    const altitudeM = Math.max(1_800, Math.min(180_000, spanDeg * 140_000));
    const prefersReduced =
      typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    viewer.camera.flyTo({
      destination: Cesium.Cartesian3.fromDegrees(
        registration.centerLonDeg,
        registration.centerLatDeg,
        altitudeM,
        Cesium.Ellipsoid.MOON
      ),
      orientation: { heading: 0, pitch: Cesium.Math.toRadians(-90), roll: 0 },
      duration: prefersReduced ? 0 : 0.75,
    });
  }, [ready, flyToDiscovery]);

  return (
    <div className="relative h-full w-full overflow-hidden bg-[#05070c]">
      <div ref={hostRef} className="h-full w-full" data-testid="discovery-moon-host" />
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
