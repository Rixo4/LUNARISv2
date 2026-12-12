import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

import LunarTerrain3DViewer, {
  type LunarTerrain3DViewerProps,
} from "@/components/viewer/LunarTerrain3DViewer";

function createMockWebGLContext() {
  const noop = () => {};
  const ctx = {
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
  return ctx;
}

function makeBaseProps(
  overrides: Partial<LunarTerrain3DViewerProps> = {}
): LunarTerrain3DViewerProps {
  return {
    analysisId: "an_cam_test",
    terrainMeta: {
      analysis_id: "an_cam_test",
      available: true,
      lunar_reference_radius_m: 1_737_400,
      crs_id: "IAU_2015:30100",
      native_dem_resolution_m: 2.0,
      elevation_bounds_m: [-2640, -2590],
      max_slope_deg: 21.3,
      resolves_individual_boulders: false,
      limitations: [],
    },
    terrainGrid: {
      analysis_id: "an_cam_test",
      available: true,
      stride: 2,
      rows: 3,
      cols: 3,
      elevation_grid_m: [
        [-2620, -2615, -2610],
        [-2618, -2612, -2608],
        [-2615, -2609, -2604],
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
    activeInspectLayerId: "hazard_classification",
    onSelectBoulder: vi.fn(),
    onSelectCell: vi.fn(),
    ...overrides,
  };
}

describe("LunarTerrain3DViewer camera & WebGL stability", () => {
  let glMock: ReturnType<typeof createMockWebGLContext>;
  let rafQueue: FrameRequestCallback[];
  let origGetContext: typeof HTMLCanvasElement.prototype.getContext;
  let origRaf: typeof window.requestAnimationFrame;
  let origCaf: typeof window.cancelAnimationFrame;
  let rafSpy: ReturnType<typeof vi.fn<(cb: FrameRequestCallback) => number>>;
  let cafSpy: ReturnType<typeof vi.fn<(id: number) => void>>;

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

    rafSpy = vi.fn((cb: FrameRequestCallback) => {
      rafQueue.push(cb);
      return rafQueue.length;
    });
    cafSpy = vi.fn(() => {});
    window.requestAnimationFrame = rafSpy as unknown as typeof window.requestAnimationFrame;
    window.cancelAnimationFrame = cafSpy as unknown as typeof window.cancelAnimationFrame;
  });

  afterEach(() => {
    HTMLCanvasElement.prototype.getContext = origGetContext;
    window.requestAnimationFrame = origRaf;
    window.cancelAnimationFrame = origCaf;
  });

  it("handles 120+ drag mousemove events via rAF without recreating WebGL resources or looping", () => {
    render(<LunarTerrain3DViewer {...makeBaseProps()} />);
    const canvas = screen.getByTestId("terrain-3d-webgl-canvas");

    expect(glMock.createProgram).toHaveBeenCalledTimes(1);
    const drawCountBeforeDrag = glMock.drawElements.mock.calls.length;

    fireEvent.mouseDown(canvas, { clientX: 200, clientY: 200, button: 0 });
    for (let i = 1; i <= 120; i++) {
      fireEvent.mouseMove(canvas, { clientX: 200 + i, clientY: 200 + (i % 20) });
    }
    fireEvent.mouseUp(canvas, { clientX: 320, clientY: 220 });

    // Shaders & buffers must not be recreated during camera movement
    expect(glMock.createProgram).toHaveBeenCalledTimes(1);
    // All 120 mousemoves coalesce into the pending animation frame(s)
    expect(rafQueue.length).toBeLessThanOrEqual(2);

    while (rafQueue.length > 0) {
      const cb = rafQueue.shift()!;
      cb(performance.now());
    }
    expect(glMock.drawElements.mock.calls.length).toBeGreaterThan(drawCountBeforeDrag);
  });

  it("releases drag state when mouseup occurs on window outside canvas", () => {
    render(<LunarTerrain3DViewer {...makeBaseProps()} />);
    const canvas = screen.getByTestId("terrain-3d-webgl-canvas");

    // Flush initial draw
    while (rafQueue.length > 0) rafQueue.shift()!(performance.now());
    const initialRafs = rafSpy!.mock.calls.length;

    fireEvent.mouseDown(canvas, { clientX: 100, clientY: 100, button: 0 });
    fireEvent(window, new MouseEvent("mouseup", { bubbles: true }));

    // Subsequent hover moves must not trigger camera redraws
    fireEvent.mouseMove(canvas, { clientX: 180, clientY: 160 });
    expect(rafSpy!.mock.calls.length).toBe(initialRafs);
  });

  it("handles wheel zoom, cameraCommand presets, and unstable empty array props cleanly", () => {
    const { rerender, unmount } = render(<LunarTerrain3DViewer {...makeBaseProps()} />);
    const canvas = screen.getByTestId("terrain-3d-webgl-canvas");

    while (rafQueue.length > 0) rafQueue.shift()!(performance.now());
    const rafsAfterInit = rafSpy!.mock.calls.length;

    fireEvent.wheel(canvas, { deltaY: -120 });
    fireEvent.wheel(canvas, { deltaY: 120 });
    expect(rafSpy!.mock.calls.length).toBe(rafsAfterInit + 1); // coalesced before rAF flush

    while (rafQueue.length > 0) rafQueue.shift()!(performance.now());

    // Trigger zoom_in, zoom_out, reset via cameraCommand + pass fresh [] arrays
    rerender(
      <LunarTerrain3DViewer
        {...makeBaseProps({
          layers: [],
          boulders: [],
          cameraCommand: { kind: "zoom_in", seq: 1 },
        })}
      />
    );
    rerender(
      <LunarTerrain3DViewer
        {...makeBaseProps({
          layers: [],
          boulders: [],
          cameraCommand: { kind: "reset", seq: 2 },
        })}
      />
    );

    expect(glMock.createProgram).toHaveBeenCalledTimes(1);

    unmount();
    expect(glMock.deleteProgram).toHaveBeenCalledTimes(1);
    expect(glMock.deleteBuffer).toHaveBeenCalledTimes(3);
    expect(glMock.deleteTexture).toHaveBeenCalledTimes(1);
  });
});
