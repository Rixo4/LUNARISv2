import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

import LunarTerrain3DViewer, {
  type LunarTerrain3DViewerProps,
} from "@/components/viewer/LunarTerrain3DViewer";
import {
  buildProceduralRoverMesh,
  computeRoverCameraPose,
  intersectRayWithTerrainGrid,
  mat4Invert,
  pixelToTerrainUv,
  sampleElevationNormalizedGrid,
} from "@/lib/lunar/roverCamera3d";
import type { RoverRouteResult } from "@/types/lunaris";

function makePerspViewMvp(): Float32Array {
  // Simple lookAt([0, 1.5, 2], [0, 0, 0]) * persp(45deg, 1, 0.05, 30) matching LunarTerrain3DViewer
  const fov = (45 * Math.PI) / 180;
  const f = 1 / Math.tan(fov * 0.5);
  const near = 0.05;
  const far = 30;
  const nf = 1 / (near - far);
  const proj = new Float32Array([
    f, 0, 0, 0,
    0, f, 0, 0,
    0, 0, (far + near) * nf, -1,
    0, 0, 2 * far * near * nf, 0,
  ]);
  const eye = [0, 1.5, 2.0];
  const center = [0, 0, 0];
  const fx = center[0] - eye[0];
  const fy = center[1] - eye[1];
  const fz = center[2] - eye[2];
  const fl = Math.hypot(fx, fy, fz);
  const fwd = [fx / fl, fy / fl, fz / fl];
  const up = [0, 1, 0];
  const sx = fwd[1] * up[2] - fwd[2] * up[1];
  const sy = fwd[2] * up[0] - fwd[0] * up[2];
  const sz = fwd[0] * up[1] - fwd[1] * up[0];
  const sl = Math.hypot(sx, sy, sz);
  const s = [sx / sl, sy / sl, sz / sl];
  const u = [
    s[1] * fwd[2] - s[2] * fwd[1],
    s[2] * fwd[0] - s[0] * fwd[2],
    s[0] * fwd[1] - s[1] * fwd[0],
  ];
  const view = new Float32Array([
    s[0], u[0], -fwd[0], 0,
    s[1], u[1], -fwd[1], 0,
    s[2], u[2], -fwd[2], 0,
    -(s[0] * eye[0] + s[1] * eye[1] + s[2] * eye[2]),
    -(u[0] * eye[0] + u[1] * eye[1] + u[2] * eye[2]),
    fwd[0] * eye[0] + fwd[1] * eye[1] + fwd[2] * eye[2],
    1,
  ]);
  const out = new Float32Array(16);
  for (let c = 0; c < 4; c++) {
    for (let r = 0; r < 4; r++) {
      out[c * 4 + r] =
        proj[0 * 4 + r] * view[c * 4 + 0] +
        proj[1 * 4 + r] * view[c * 4 + 1] +
        proj[2 * 4 + r] * view[c * 4 + 2] +
        proj[3 * 4 + r] * view[c * 4 + 3];
    }
  }
  return out;
}

describe("roverCamera3d pure geometry & camera math", () => {
  it("positions Follow Rover camera behind heading and clamps eye above steep ridges", () => {
    // Eastward heading (headingRad = 0 => +x)
    const eastStep = computeRoverCameraPose({
      mode: "follow",
      roverPosExag: [0.1, 0.0, -0.1],
      headingRad: 0,
      sampleTerrainYExag: () => 0.0,
      prevPose: null,
      dtSec: 0.016,
    });
    expect(eastStep.pose.eye[0]).toBeLessThan(0.1);
    expect(eastStep.pose.target[0]).toBeGreaterThan(0.1);
    expect(eastStep.pose.eye[1]).toBeGreaterThan(0.05);

    // Ridge directly behind rover (+0.4 height): camera eye must stay above ground
    const ridgeStep = computeRoverCameraPose({
      mode: "follow",
      roverPosExag: [0, 0, 0],
      headingRad: 0,
      sampleTerrainYExag: (x) => (x < -0.05 ? 0.4 : 0),
      prevPose: null,
      dtSec: 0.016,
    });
    expect(ridgeStep.pose.eye[1]).toBeGreaterThanOrEqual(0.4 + 0.032);
  });

  it("rotates Rover POV camera smoothly along curving route headings and converges without jitter", () => {
    let pose = computeRoverCameraPose({
      mode: "pov",
      roverPosExag: [0, 0, 0],
      headingRad: 0,
      sampleTerrainYExag: () => 0,
      prevPose: null,
      dtSec: 0.016,
    }).pose;
    expect(pose.target[0]).toBeGreaterThan(pose.eye[0]);
    expect(pose.eye[1]).toBeLessThan(0.05); // Low mast perspective

    // Turn 90 deg south (headingRad = PI / 2 => +z) and settle over multiple frames
    let settled = false;
    for (let i = 0; i < 120; i++) {
      const step = computeRoverCameraPose({
        mode: "pov",
        roverPosExag: [0, 0, 0],
        headingRad: Math.PI / 2,
        sampleTerrainYExag: () => 0,
        prevPose: pose,
        dtSec: 0.03,
      });
      pose = step.pose;
      settled = step.settled;
    }
    expect(settled).toBe(true);
    expect(pose.target[2]).toBeGreaterThan(pose.eye[2]);
  });

  it("builds valid finite oriented 3D rover mesh buffers", () => {
    const eastMesh = buildProceduralRoverMesh(0, 0, 0, 0, 0.02);
    const southMesh = buildProceduralRoverMesh(0, 0, 0, Math.PI / 2, 0.02);
    expect(eastMesh.chassis.length).toBeGreaterThan(0);
    expect(eastMesh.wheels.length).toBeGreaterThan(eastMesh.chassis.length); // 6 wheels
    expect(eastMesh.mast.length).toBeGreaterThan(0);
    expect(Array.from(eastMesh.chassis).every((n) => Number.isFinite(n))).toBe(true);
    // Rotation changes vertex orientation
    expect(Math.abs(eastMesh.chassis[0] - southMesh.chassis[0])).toBeGreaterThan(0.001);
  });

  it("inverts MVP matrix and intersects ray cleanly with DEM grid vs sky miss", () => {
    const mvp = makePerspViewMvp();
    expect(mat4Invert(mvp)).not.toBeNull();
    const grid = [
      [0, 0, 0],
      [0, 0, 0],
      [0, 0, 0],
    ];
    expect(sampleElevationNormalizedGrid(grid, 0, 0, 0.5, 0.5, 500)).toBe(0);
    expect(pixelToTerrainUv([419.5, 419.5], 840, 840)[0]).toBeCloseTo(0.5, 2);

    const centerHit = intersectRayWithTerrainGrid({
      sx: 400,
      sy: 300,
      width: 800,
      height: 600,
      mvp,
      elevationGrid: grid,
      elevRange: [0, 0],
      spanM: 500,
      verticalExaggeration: 2.0,
    });
    expect(centerHit).not.toBeNull();
    expect(centerHit!.u).toBeGreaterThan(0.35);
    expect(centerHit!.u).toBeLessThan(0.65);

    const skyMiss = intersectRayWithTerrainGrid({
      sx: 400,
      sy: 5,
      width: 800,
      height: 600,
      mvp,
      elevationGrid: grid,
      elevRange: [0, 0],
      spanM: 500,
      verticalExaggeration: 2.0,
    });
    expect(skyMiss).toBeNull();
  });
});

function createMockWebGLContext() {
  const noop = () => {};
  return {
    VERTEX_SHADER: 35633,
    FRAGMENT_SHADER: 35632,
    COMPILE_STATUS: 35713,
    LINK_STATUS: 35714,
    ARRAY_BUFFER: 34962,
    ELEMENT_ARRAY_BUFFER: 34963,
    STATIC_DRAW: 35044,
    DYNAMIC_DRAW: 35048,
    TEXTURE_2D: 3553,
    TEXTURE_WRAP_S: 10242,
    TEXTURE_WRAP_T: 10243,
    TEXTURE_MIN_FILTER: 10241,
    TEXTURE_MAG_FILTER: 10240,
    CLAMP_TO_EDGE: 33071,
    LINEAR: 9729,
    RGBA: 6408,
    UNSIGNED_BYTE: 5121,
    DEPTH_TEST: 2929,
    COLOR_BUFFER_BIT: 16384,
    DEPTH_BUFFER_BIT: 256,
    FLOAT: 5126,
    TRIANGLES: 4,
    LINES: 1,
    UNSIGNED_INT: 5125,
    TEXTURE0: 33984,
    getExtension: vi.fn(() => ({})),
    createShader: vi.fn(() => ({})),
    shaderSource: vi.fn(noop),
    compileShader: vi.fn(noop),
    getShaderParameter: vi.fn(() => true),
    deleteShader: vi.fn(noop),
    createProgram: vi.fn(() => ({})),
    attachShader: vi.fn(noop),
    linkProgram: vi.fn(noop),
    getProgramParameter: vi.fn(() => true),
    deleteProgram: vi.fn(noop),
    createBuffer: vi.fn(() => ({})),
    bindBuffer: vi.fn(noop),
    bufferData: vi.fn(noop),
    deleteBuffer: vi.fn(noop),
    createTexture: vi.fn(() => ({})),
    bindTexture: vi.fn(noop),
    texParameteri: vi.fn(noop),
    texImage2D: vi.fn(noop),
    deleteTexture: vi.fn(noop),
    getUniformLocation: vi.fn(() => ({})),
    getAttribLocation: vi.fn(() => 0),
    viewport: vi.fn(noop),
    enable: vi.fn(noop),
    clearColor: vi.fn(noop),
    clear: vi.fn(noop),
    useProgram: vi.fn(noop),
    uniformMatrix4fv: vi.fn(noop),
    uniform1f: vi.fn(noop),
    uniform4f: vi.fn(noop),
    enableVertexAttribArray: vi.fn(noop),
    disableVertexAttribArray: vi.fn(noop),
    vertexAttribPointer: vi.fn(noop),
    activeTexture: vi.fn(noop),
    drawElements: vi.fn(noop),
    drawArrays: vi.fn(noop),
  };
}

function makeRoverRoute(overrides: Partial<RoverRouteResult> = {}): RoverRouteResult {
  return {
    result_id: "rov_01",
    analysis_id: "an_01",
    revision_id: "rev_0001",
    hazard_version: 1,
    mission_cache_key: "rk1",
    cache_hit: false,
    ai_inference_reexecuted: false,
    status: "EVIDENCE_LIMITED",
    feasible: true,
    rover_profile: {},
    start_xy_m: [0, 0],
    end_xy_m: [20, 20],
    start_px: [200, 200],
    end_px: [600, 500],
    start_lon_lat_deg: [30.765, 20.195],
    end_lon_lat_deg: [30.775, 20.185],
    waypoints_projected_m: [
      [0, 0],
      [10, 10],
      [20, 20],
    ],
    waypoints_px: [
      [200, 200],
      [400, 350],
      [600, 500],
    ],
    waypoints_lon_lat_deg: [
      [30.765, 20.195],
      [30.77, 20.19],
      [30.775, 20.185],
    ],
    elevation_profile_m: [-2620, -2618, -2615],
    route_length_m: 28,
    straight_line_distance_m: 26,
    total_route_cost: 30,
    min_mapped_obstacle_clearance_m: 5,
    slope_mean_deg: 2,
    slope_max_deg: 6,
    roughness_max_m: 0.2,
    unknown_exposure_fraction: 0,
    observed_coverage_fraction: 1,
    expanded_grid_nodes: 50,
    segment_checks: [
      {
        segment_index: 0,
        start_xy_m: [0, 0],
        end_xy_m: [10, 10],
        length_m: 14,
        intersects_inflated_obstacle: false,
        intersects_unknown: false,
        outside_observed_region: false,
        max_slope_deg: 5,
        missing_terrain_fraction: 0,
        valid: true,
        reason_codes: [],
      },
      {
        segment_index: 1,
        start_xy_m: [10, 10],
        end_xy_m: [20, 20],
        length_m: 14,
        intersects_inflated_obstacle: false,
        intersects_unknown: false,
        outside_observed_region: false,
        max_slope_deg: 6,
        missing_terrain_fraction: 0,
        valid: true,
        reason_codes: [],
      },
    ],
    reason_codes: [],
    explanation: "Valid",
    scientific_limitations: [],
    diagnostics: {},
    coordinate_system_mode: "lunar_georeferenced",
    crs_id: "IAU_2015:30100",
    traversability_grid_meta: {},
    provenance: {},
    is_traversability_guaranteed: false,
    created_utc: "2026-12-12T00:00:00Z",
    ...overrides,
  };
}

function makeViewerProps(
  overrides: Partial<LunarTerrain3DViewerProps> = {}
): LunarTerrain3DViewerProps {
  return {
    analysisId: "an_01",
    terrainMeta: {
      analysis_id: "an_01",
      available: true,
      lunar_reference_radius_m: 1_737_400,
      crs_id: "IAU_2015:30100",
      native_dem_resolution_m: 2.0,
      elevation_bounds_m: [-2640, -2590],
      max_slope_deg: 18.0,
      resolves_individual_boulders: false,
      limitations: [],
    },
    terrainGrid: {
      analysis_id: "an_01",
      available: true,
      stride: 2,
      rows: 3,
      cols: 3,
      elevation_grid_m: [
        [-2620, -2618, -2615],
        [-2619, -2616, -2612],
        [-2617, -2613, -2610],
      ],
      bounds_lonlat_deg: [30.76, 20.18, 30.78, 20.2],
    },
    isLoading: false,
    layers: [],
    activeOverlayId: "orthomosaic",
    onChangeOverlayId: vi.fn(),
    verticalExaggeration: 2.0,
    onChangeExaggeration: vi.fn(),
    boulders: [],
    selectedBoulderId: null,
    hoveredBoulderId: null,
    showPolygons: true,
    cameraCommand: null,
    activeInspectLayerId: "orthomosaic",
    roverResult: makeRoverRoute(),
    roverStartPx: [200, 200],
    roverDestPx: [600, 500],
    roverCurrentPx: [200, 200],
    roverHeadingRad: 0.64,
    cameraMode: "overview",
    onSelectBoulder: vi.fn(),
    onSelectCell: vi.fn(),
    ...overrides,
  };
}

describe("LunarTerrain3DViewer rover animation & camera modes", () => {
  let glMock: ReturnType<typeof createMockWebGLContext>;
  let rafQueue: FrameRequestCallback[];
  let origGetContext: typeof HTMLCanvasElement.prototype.getContext;
  let origRaf: typeof window.requestAnimationFrame;
  let origCaf: typeof window.cancelAnimationFrame;

  beforeEach(() => {
    glMock = createMockWebGLContext();
    rafQueue = [];
    origGetContext = HTMLCanvasElement.prototype.getContext;
    origRaf = window.requestAnimationFrame;
    origCaf = window.cancelAnimationFrame;
    HTMLCanvasElement.prototype.getContext = vi.fn((type: string) => {
      if (type === "webgl") return glMock as unknown as WebGLRenderingContext;
      return null;
    }) as unknown as typeof HTMLCanvasElement.prototype.getContext;
    window.requestAnimationFrame = vi.fn((cb: FrameRequestCallback) => {
      rafQueue.push(cb);
      return rafQueue.length;
    }) as unknown as typeof window.requestAnimationFrame;
    window.cancelAnimationFrame = vi.fn(() => {}) as unknown as typeof window.cancelAnimationFrame;
  });

  afterEach(() => {
    HTMLCanvasElement.prototype.getContext = origGetContext;
    window.requestAnimationFrame = origRaf;
    window.cancelAnimationFrame = origCaf;
  });

  it("streams 60+ rover frames across Overview, Follow Rover, and Rover POV with zero program recreations or console errors", () => {
    const errSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    const { rerender, unmount } = render(<LunarTerrain3DViewer {...makeViewerProps()} />);
    expect(glMock.createProgram).toHaveBeenCalledTimes(1);

    // Flush initial overview frame
    while (rafQueue.length > 0) rafQueue.shift()!(performance.now());
    const initialDrawArraysCalls = glMock.drawArrays.mock.calls.length;
    expect(initialDrawArraysCalls).toBeGreaterThan(0); // beacons + route + rover triangles

    // Switch to Follow Rover and animate 35 frames
    rerender(
      <LunarTerrain3DViewer
        {...makeViewerProps({
          cameraMode: "follow",
          isAnimatingRover: true,
        })}
      />
    );
    expect(screen.getByText(/CAMERA: FOLLOW ROVER/i)).toBeInTheDocument();

    for (let i = 1; i <= 35; i++) {
      const t = i / 60;
      rerender(
        <LunarTerrain3DViewer
          {...makeViewerProps({
            cameraMode: "follow",
            roverCurrentPx: [200 + 400 * t, 200 + 300 * t],
            roverHeadingRad: 0.64 + t * 0.2,
            isAnimatingRover: true,
          })}
        />
      );
      while (rafQueue.length > 0) rafQueue.shift()!(performance.now() + i * 16);
    }

    // Switch to Rover POV and animate 30 frames
    rerender(
      <LunarTerrain3DViewer
        {...makeViewerProps({
          cameraMode: "pov",
          isAnimatingRover: true,
        })}
      />
    );
    expect(screen.getByText(/CAMERA: ROVER POV/i)).toBeInTheDocument();

    for (let i = 36; i <= 65; i++) {
      const t = i / 65;
      rerender(
        <LunarTerrain3DViewer
          {...makeViewerProps({
            cameraMode: "pov",
            roverCurrentPx: [200 + 400 * t, 200 + 300 * t],
            roverHeadingRad: 0.85,
            isAnimatingRover: true,
          })}
        />
      );
      while (rafQueue.length > 0) rafQueue.shift()!(performance.now() + i * 16);
    }

    expect(glMock.createProgram).toHaveBeenCalledTimes(1);
    expect(errSpy).not.toHaveBeenCalled();
    errSpy.mockRestore();
    unmount();
  }, 15000);

  it("refuses to draw rover route lines when route is infeasible or stale and supports 3D destination picking", () => {
    const onPickSpy = vi.fn();
    const { rerender } = render(
      <LunarTerrain3DViewer
        {...makeViewerProps({
          roverResult: makeRoverRoute({ feasible: false, status: "UNAVAILABLE" }),
          roverStartPx: null,
          roverDestPx: null,
          roverCurrentPx: null,
          roverPickTarget: "destination",
          onPickRoverPointPx: onPickSpy,
        })}
      />
    );
    while (rafQueue.length > 0) rafQueue.shift()!(performance.now());
    // No rover/beacon lines or triangles drawn when route invalid and start/dest cleared
    expect(glMock.drawArrays).not.toHaveBeenCalled();

    // Test picking destination on terrain click (center of canvas hits terrain mesh)
    const canvas = screen.getByTestId("terrain-3d-webgl-canvas");
    vi.spyOn(canvas.parentElement!, "getBoundingClientRect").mockReturnValue({
      left: 0,
      top: 0,
      width: 800,
      height: 600,
      right: 800,
      bottom: 600,
      x: 0,
      y: 0,
      toJSON: () => ({}),
    });
    // Wait: parentElement is containerRef. Let's fire mousedown + mouseup with clientWidth fallback 800x600
    fireEvent.mouseDown(canvas, { clientX: 400, clientY: 300, button: 0 });
    fireEvent.mouseUp(canvas, { clientX: 400, clientY: 300 });
    expect(onPickSpy).toHaveBeenCalledTimes(1);
    const picked = onPickSpy.mock.calls[0][0] as [number, number];
    expect(picked[0]).toBeGreaterThanOrEqual(0);
    expect(picked[0]).toBeLessThan(840);
    expect(picked[1]).toBeGreaterThanOrEqual(0);
    expect(picked[1]).toBeLessThan(840);

    // Stale route also must not draw route lines
    rerender(
      <LunarTerrain3DViewer
        {...makeViewerProps({
          roverResult: makeRoverRoute({ stale: true }),
          roverStartPx: null,
          roverDestPx: null,
          roverCurrentPx: null,
        })}
      />
    );
    while (rafQueue.length > 0) rafQueue.shift()!(performance.now());
    expect(glMock.drawArrays).not.toHaveBeenCalled();
  });
});
