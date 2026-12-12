export type RoverCameraMode = "overview" | "follow" | "pov";

export interface RoverCameraPose {
  eye: [number, number, number];
  target: [number, number, number];
  fovDeg: number;
  near: number;
}

export interface ProceduralRoverBuffers {
  chassis: Float32Array;
  deck: Float32Array;
  wheels: Float32Array;
  mast: Float32Array;
}

export function clamp01(v: number): number {
  if (!Number.isFinite(v)) return 0.5;
  return Math.max(0, Math.min(1, v));
}

export function pixelToTerrainUv(
  px: [number, number],
  widthPx: number,
  heightPx: number
): [number, number] {
  const w = Math.max(1, widthPx - 1);
  const h = Math.max(1, heightPx - 1);
  return [clamp01(px[0] / w), clamp01(px[1] / h)];
}

export function lonLatToTerrainUv(
  lonLat: [number, number],
  boundsLonLat: number[]
): [number, number] {
  const west = boundsLonLat[0] ?? 0;
  const south = boundsLonLat[1] ?? 0;
  const east = boundsLonLat[2] ?? 1;
  const north = boundsLonLat[3] ?? 1;
  const dLon = Math.max(1e-9, east - west);
  const dLat = Math.max(1e-9, north - south);
  return [(lonLat[0] - west) / dLon, (north - lonLat[1]) / dLat];
}

export function uvToWorldXZ(u: number, v: number): [number, number] {
  return [(u - 0.5) * 2.0, (v - 0.5) * 2.0];
}

export function worldXZToUv(x: number, z: number): [number, number] {
  return [x * 0.5 + 0.5, z * 0.5 + 0.5];
}

/** Bilinear DEM height sampling normalized consistently with LunarTerrain3DViewer mesh vertices. */
export function sampleElevationNormalizedGrid(
  grid: Array<Array<number | null>>,
  emin: number,
  emax: number,
  u: number,
  v: number,
  spanM: number
): number {
  const rows = grid.length;
  const cols = grid[0]?.length ?? 0;
  if (rows === 0 || cols === 0) return 0;
  const rFloat = Math.max(0, Math.min(rows - 1, v * (rows - 1)));
  const cFloat = Math.max(0, Math.min(cols - 1, u * (cols - 1)));
  const r0 = Math.floor(rFloat);
  const c0 = Math.floor(cFloat);
  const r1 = Math.min(rows - 1, r0 + 1);
  const c1 = Math.min(cols - 1, c0 + 1);
  const dr = rFloat - r0;
  const dc = cFloat - c0;
  const mid = 0.5 * (emin + emax);
  const vals = [grid[r0][c0], grid[r0][c1], grid[r1][c0], grid[r1][c1]].map((val) =>
    val !== null && val !== undefined && Number.isFinite(val) ? val : mid
  );
  const top = vals[0] * (1 - dc) + vals[1] * dc;
  const bot = vals[2] * (1 - dc) + vals[3] * dc;
  const elevM = top * (1 - dr) + bot * dr;
  return ((elevM - mid) / Math.max(1.0, spanM)) * 2.0;
}

/**
 * Compute Follow Rover (third-person chase) or Rover POV (first-person mast view)
 * camera pose in post-exaggeration world space with exponential damping and terrain clearance.
 */
export function computeRoverCameraPose(params: {
  mode: "follow" | "pov";
  roverPosExag: [number, number, number];
  headingRad: number;
  sampleTerrainYExag: (x: number, z: number) => number;
  prevPose: RoverCameraPose | null;
  dtSec: number;
}): { pose: RoverCameraPose; settled: boolean } {
  const { mode, roverPosExag, headingRad, sampleTerrainYExag, prevPose, dtSec } = params;
  const [rx, ryExag, rz] = roverPosExag;
  const safeHeading = Number.isFinite(headingRad) ? headingRad : 0;
  const fx = Math.cos(safeHeading);
  const fz = Math.sin(safeHeading);

  let rawEye: [number, number, number];
  let rawTarget: [number, number, number];
  let fovDeg: number;
  let near: number;
  let minClearance: number;

  if (mode === "follow") {
    const followDist = 0.19;
    const followHeight = 0.085;
    const lookAhead = 0.14;
    fovDeg = 48;
    near = 0.005;
    minClearance = 0.032;

    const ex = rx - fx * followDist;
    const ez = rz - fz * followDist;
    const groundAtEye = sampleTerrainYExag(ex, ez);
    const ey = Math.max(ryExag + followHeight, groundAtEye + 0.04);
    rawEye = [ex, ey, ez];

    const tx = rx + fx * lookAhead;
    const tz = rz + fz * lookAhead;
    const groundAhead = sampleTerrainYExag(tx, tz);
    const ty = groundAhead * 0.35 + ryExag * 0.65 + 0.014;
    rawTarget = [tx, ty, tz];
  } else {
    const forwardOffset = 0.015;
    const mastHeight = 0.024;
    const lookAhead = 0.24;
    fovDeg = 58;
    near = 0.003;
    minClearance = 0.018;

    const ex = rx + fx * forwardOffset;
    const ez = rz + fz * forwardOffset;
    const groundAtEye = sampleTerrainYExag(ex, ez);
    const ey = Math.max(ryExag, groundAtEye) + mastHeight;
    rawEye = [ex, ey, ez];

    const tx = rx + fx * lookAhead;
    const tz = rz + fz * lookAhead;
    const groundAhead = sampleTerrainYExag(tx, tz);
    const ty = groundAhead + 0.016;
    rawTarget = [tx, ty, tz];
  }

  let eye: [number, number, number] = rawEye;
  let target: [number, number, number] = rawTarget;

  if (prevPose && dtSec > 0) {
    const rate = mode === "pov" ? 12 : 7;
    const alpha = Math.max(0.05, Math.min(1, 1 - Math.exp(-rate * Math.min(0.1, dtSec))));
    eye = [
      prevPose.eye[0] + (rawEye[0] - prevPose.eye[0]) * alpha,
      prevPose.eye[1] + (rawEye[1] - prevPose.eye[1]) * alpha,
      prevPose.eye[2] + (rawEye[2] - prevPose.eye[2]) * alpha,
    ];
    target = [
      prevPose.target[0] + (rawTarget[0] - prevPose.target[0]) * alpha,
      prevPose.target[1] + (rawTarget[1] - prevPose.target[1]) * alpha,
      prevPose.target[2] + (rawTarget[2] - prevPose.target[2]) * alpha,
    ];
  }

  // Always enforce terrain clearance after damping so fast slopes never clip the camera
  const dampedGround = sampleTerrainYExag(eye[0], eye[2]);
  if (eye[1] < dampedGround + minClearance) {
    eye = [eye[0], dampedGround + minClearance, eye[2]];
  }

  const eyeDelta = Math.hypot(rawEye[0] - eye[0], rawEye[1] - eye[1], rawEye[2] - eye[2]);
  const targetDelta = Math.hypot(
    rawTarget[0] - target[0],
    rawTarget[1] - target[1],
    rawTarget[2] - target[2]
  );

  return {
    pose: { eye, target, fovDeg, near },
    settled: eyeDelta < 0.0005 && targetDelta < 0.0005,
  };
}

function appendRotatedBox(
  out: number[],
  wx: number,
  wy: number,
  wz: number,
  cosH: number,
  sinH: number,
  ox: number,
  oy: number,
  oz: number,
  hx: number,
  hy: number,
  hz: number
): void {
  const xform = (lx: number, ly: number, lz: number): [number, number, number] => {
    const px = ox + lx;
    const py = oy + ly;
    const pz = oz + lz;
    return [wx + px * cosH - pz * sinH, wy + py, wz + px * sinH + pz * cosH];
  };
  const xformN = (nx: number, ny: number, nz: number): [number, number, number] => [
    nx * cosH - nz * sinH,
    ny,
    nx * sinH + nz * cosH,
  ];
  const pushQuad = (
    p0: [number, number, number],
    p1: [number, number, number],
    p2: [number, number, number],
    p3: [number, number, number],
    n: [number, number, number]
  ) => {
    const verts = [p0, p1, p2, p0, p2, p3];
    for (const p of verts) {
      out.push(p[0], p[1], p[2], n[0], n[1], n[2], 0, 0);
    }
  };

  const f0 = xform(+hx, -hy, -hz);
  const f1 = xform(+hx, +hy, -hz);
  const f2 = xform(+hx, +hy, +hz);
  const f3 = xform(+hx, -hy, +hz);
  pushQuad(f0, f1, f2, f3, xformN(1, 0, 0));

  const b0 = xform(-hx, -hy, +hz);
  const b1 = xform(-hx, +hy, +hz);
  const b2 = xform(-hx, +hy, -hz);
  const b3 = xform(-hx, -hy, -hz);
  pushQuad(b0, b1, b2, b3, xformN(-1, 0, 0));

  const t0 = xform(-hx, +hy, -hz);
  const t1 = xform(-hx, +hy, +hz);
  const t2 = xform(+hx, +hy, +hz);
  const t3 = xform(+hx, +hy, -hz);
  pushQuad(t0, t1, t2, t3, xformN(0, 1, 0));

  const d0 = xform(-hx, -hy, +hz);
  const d1 = xform(-hx, -hy, -hz);
  const d2 = xform(+hx, -hy, -hz);
  const d3 = xform(+hx, -hy, +hz);
  pushQuad(d0, d1, d2, d3, xformN(0, -1, 0));

  const r0 = xform(-hx, -hy, +hz);
  const r1 = xform(+hx, -hy, +hz);
  const r2 = xform(+hx, +hy, +hz);
  const r3 = xform(-hx, +hy, +hz);
  pushQuad(r0, r1, r2, r3, xformN(0, 0, 1));

  const l0 = xform(+hx, -hy, -hz);
  const l1 = xform(-hx, -hy, -hz);
  const l2 = xform(-hx, +hy, -hz);
  const l3 = xform(+hx, +hy, -hz);
  pushQuad(l0, l1, l2, l3, xformN(0, 0, -1));
}

/**
 * Build an oriented 3D lunar surface rover mesh in post-exaggeration world space
 * (render with uExag = 1.0 and stride = 8 floats: aPos, aNorm, aUv).
 */
export function buildProceduralRoverMesh(
  wx: number,
  wyExag: number,
  wz: number,
  headingRad: number,
  scale = 0.016
): ProceduralRoverBuffers {
  const safeH = Number.isFinite(headingRad) ? headingRad : 0;
  const cosH = Math.cos(safeH);
  const sinH = Math.sin(safeH);
  const s = Math.max(0.004, scale);

  const chassisArr: number[] = [];
  appendRotatedBox(chassisArr, wx, wyExag, wz, cosH, sinH, 0, 0.52 * s, 0, 0.78 * s, 0.24 * s, 0.52 * s);

  const deckArr: number[] = [];
  appendRotatedBox(deckArr, wx, wyExag, wz, cosH, sinH, -0.08 * s, 0.80 * s, 0, 0.66 * s, 0.05 * s, 0.46 * s);

  const wheelsArr: number[] = [];
  const wheelXs = [-0.58 * s, 0, 0.58 * s];
  const wheelZs = [-0.62 * s, 0.62 * s];
  for (const ox of wheelXs) {
    for (const oz of wheelZs) {
      appendRotatedBox(
        wheelsArr,
        wx,
        wyExag,
        wz,
        cosH,
        sinH,
        ox,
        0.22 * s,
        oz,
        0.20 * s,
        0.22 * s,
        0.10 * s
      );
    }
  }

  const mastArr: number[] = [];
  // Mast neck + forward stereo navigation camera head
  appendRotatedBox(mastArr, wx, wyExag, wz, cosH, sinH, 0.44 * s, 1.02 * s, 0, 0.08 * s, 0.22 * s, 0.08 * s);
  appendRotatedBox(mastArr, wx, wyExag, wz, cosH, sinH, 0.50 * s, 1.28 * s, 0, 0.14 * s, 0.10 * s, 0.24 * s);

  return {
    chassis: new Float32Array(chassisArr),
    deck: new Float32Array(deckArr),
    wheels: new Float32Array(wheelsArr),
    mast: new Float32Array(mastArr),
  };
}

/** Build a lit 3D beacon pin mesh in post-exaggeration world space (stride 8 floats, uExag = 1.0). */
export function buildMarkerBeaconMesh(
  wx: number,
  wyExag: number,
  wz: number,
  radius = 0.011,
  height = 0.05
): Float32Array {
  const arr: number[] = [];
  // Ground pad
  appendRotatedBox(arr, wx, wyExag, wz, 1, 0, 0, radius * 0.25, 0, radius, radius * 0.25, radius);
  // Vertical stem
  appendRotatedBox(arr, wx, wyExag, wz, 1, 0, 0, height * 0.5, 0, radius * 0.25, height * 0.5, radius * 0.25);
  // Top beacon head
  appendRotatedBox(arr, wx, wyExag, wz, 1, 0, 0, height, 0, radius * 0.65, radius * 0.55, radius * 0.65);
  return new Float32Array(arr);
}

/** Invert a column-major 4x4 transformation matrix; returns null if singular. */
export function mat4Invert(m: Float32Array): Float32Array | null {
  if (m.length < 16) return null;
  const inv = new Float32Array(16);

  inv[0] = m[5] * m[10] * m[15] - m[5] * m[11] * m[14] - m[9] * m[6] * m[15] + m[9] * m[7] * m[14] + m[13] * m[6] * m[11] - m[13] * m[7] * m[10];
  inv[4] = -m[4] * m[10] * m[15] + m[4] * m[11] * m[14] + m[8] * m[6] * m[15] - m[8] * m[7] * m[14] - m[12] * m[6] * m[11] + m[12] * m[7] * m[10];
  inv[8] = m[4] * m[9] * m[15] - m[4] * m[11] * m[13] - m[8] * m[5] * m[15] + m[8] * m[7] * m[13] + m[12] * m[5] * m[11] - m[12] * m[7] * m[9];
  inv[12] = -m[4] * m[9] * m[14] + m[4] * m[10] * m[13] + m[8] * m[5] * m[14] - m[8] * m[6] * m[13] - m[12] * m[5] * m[10] + m[12] * m[6] * m[9];

  inv[1] = -m[1] * m[10] * m[15] + m[1] * m[11] * m[14] + m[9] * m[2] * m[15] - m[9] * m[3] * m[14] - m[13] * m[2] * m[11] + m[13] * m[3] * m[10];
  inv[5] = m[0] * m[10] * m[15] - m[0] * m[11] * m[14] - m[8] * m[2] * m[15] + m[8] * m[3] * m[14] + m[12] * m[2] * m[11] - m[12] * m[3] * m[10];
  inv[9] = -m[0] * m[9] * m[15] + m[0] * m[11] * m[13] + m[8] * m[1] * m[15] - m[8] * m[3] * m[13] - m[12] * m[1] * m[11] + m[12] * m[3] * m[9];
  inv[13] = m[0] * m[9] * m[14] - m[0] * m[10] * m[13] - m[8] * m[1] * m[14] + m[8] * m[2] * m[13] + m[12] * m[1] * m[10] - m[12] * m[2] * m[9];

  inv[2] = m[1] * m[6] * m[15] - m[1] * m[7] * m[14] - m[5] * m[2] * m[15] + m[5] * m[3] * m[14] + m[13] * m[2] * m[7] - m[13] * m[3] * m[6];
  inv[6] = -m[0] * m[6] * m[15] + m[0] * m[7] * m[14] + m[4] * m[2] * m[15] - m[4] * m[3] * m[14] - m[12] * m[2] * m[7] + m[12] * m[3] * m[6];
  inv[10] = m[0] * m[5] * m[15] - m[0] * m[7] * m[13] - m[4] * m[1] * m[15] + m[4] * m[3] * m[13] + m[12] * m[1] * m[7] - m[12] * m[3] * m[5];
  inv[14] = -m[0] * m[5] * m[14] + m[0] * m[6] * m[13] + m[4] * m[1] * m[14] - m[4] * m[2] * m[13] - m[12] * m[1] * m[6] + m[12] * m[2] * m[5];

  inv[3] = -m[1] * m[6] * m[11] + m[1] * m[7] * m[10] + m[5] * m[2] * m[11] - m[5] * m[3] * m[10] - m[9] * m[2] * m[7] + m[9] * m[3] * m[6];
  inv[7] = m[0] * m[6] * m[11] - m[0] * m[7] * m[10] - m[4] * m[2] * m[11] + m[4] * m[3] * m[10] + m[8] * m[2] * m[7] - m[8] * m[3] * m[6];
  inv[11] = -m[0] * m[5] * m[11] + m[0] * m[7] * m[9] + m[4] * m[1] * m[11] - m[4] * m[3] * m[9] - m[8] * m[1] * m[7] + m[8] * m[3] * m[5];
  inv[15] = m[0] * m[5] * m[10] - m[0] * m[6] * m[9] - m[4] * m[1] * m[10] + m[4] * m[2] * m[9] + m[8] * m[1] * m[6] - m[8] * m[2] * m[5];

  const det = m[0] * inv[0] + m[1] * inv[4] + m[2] * inv[8] + m[3] * inv[12];
  if (!Number.isFinite(det) || Math.abs(det) < 1e-12) return null;
  const invDet = 1.0 / det;
  for (let i = 0; i < 16; i++) inv[i] *= invDet;
  return inv;
}

function unprojectNdc(invMvp: Float32Array, nx: number, ny: number, nz: number): [number, number, number] | null {
  const x = invMvp[0] * nx + invMvp[4] * ny + invMvp[8] * nz + invMvp[12];
  const y = invMvp[1] * nx + invMvp[5] * ny + invMvp[9] * nz + invMvp[13];
  const z = invMvp[2] * nx + invMvp[6] * ny + invMvp[10] * nz + invMvp[14];
  const w = invMvp[3] * nx + invMvp[7] * ny + invMvp[11] * nz + invMvp[15];
  if (!Number.isFinite(w) || Math.abs(w) < 1e-9) return null;
  return [x / w, y / w, z / w];
}

/**
 * Intersect a screen click (sx, sy) with the 3D terrain heightfield via ray marching + bisection.
 * Returns normalized terrain coordinates (u, v in [0, 1]) or null if the click misses the mesh.
 */
export function intersectRayWithTerrainGrid(params: {
  sx: number;
  sy: number;
  width: number;
  height: number;
  mvp: Float32Array;
  elevationGrid: Array<Array<number | null>>;
  elevRange: [number, number];
  spanM: number;
  verticalExaggeration: number;
}): { u: number; v: number; x: number; z: number } | null {
  const { sx, sy, width, height, mvp, elevationGrid, elevRange, spanM, verticalExaggeration } = params;
  if (width <= 0 || height <= 0 || elevationGrid.length < 2) return null;
  const invMvp = mat4Invert(mvp);
  if (!invMvp) return null;

  const ndcX = (sx / width) * 2.0 - 1.0;
  const ndcY = 1.0 - (sy / height) * 2.0;
  const pNear = unprojectNdc(invMvp, ndcX, ndcY, -1.0);
  const pFar = unprojectNdc(invMvp, ndcX, ndcY, 1.0);
  if (!pNear || !pFar) return null;

  const samplePoint = (t: number) => {
    const x = pNear[0] + (pFar[0] - pNear[0]) * t;
    const y = pNear[1] + (pFar[1] - pNear[1]) * t;
    const z = pNear[2] + (pFar[2] - pNear[2]) * t;
    const [u, v] = worldXZToUv(x, z);
    const inBounds = u >= 0 && u <= 1 && v >= 0 && v <= 1;
    const groundY =
      sampleElevationNormalizedGrid(
        elevationGrid,
        elevRange[0],
        elevRange[1],
        clamp01(u),
        clamp01(v),
        spanM
      ) * verticalExaggeration;
    return { x, y, z, u, v, inBounds, diff: y - groundY };
  };

  const steps = 96;
  let prev = samplePoint(0);
  for (let i = 1; i <= steps; i++) {
    const t = i / steps;
    const cur = samplePoint(t);
    if (cur.inBounds && cur.diff <= 0 && (prev.diff > 0 || !prev.inBounds)) {
      let lo = (i - 1) / steps;
      let hi = t;
      for (let b = 0; b < 8; b++) {
        const mid = 0.5 * (lo + hi);
        const mPt = samplePoint(mid);
        if (mPt.inBounds && mPt.diff <= 0) {
          hi = mid;
        } else {
          lo = mid;
        }
      }
      const hit = samplePoint(hi);
      if (hit.inBounds) {
        return { u: clamp01(hit.u), v: clamp01(hit.v), x: hit.x, z: hit.z };
      }
    }
    prev = cur;
  }
  return null;
}
