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
  gold: Float32Array;
  shadow: Float32Array;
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
 * Build an oriented, detailed 3D lunar exploration vehicle mesh in post-exaggeration world space
 * (render with uExag = 1.0 and stride = 8 floats: aPos, aNorm, aUv).
 * Includes 6-wheel rocker-bogie suspension, spinning octagonal wheels, steered front/rear bogies,
 * chamfered MLI electronics box, solar array deck, articulated NavCam mast, and high-gain dish.
 */
export function buildProceduralRoverMesh(
  wx: number,
  wyExag: number,
  wz: number,
  headingRad: number,
  scale = 0.016,
  wheelSpinRad = 0,
  steerAngleRad = 0,
  pitchRad = 0,
  rollRad = 0,
  suspHeave = 0
): ProceduralRoverBuffers {
  const safeH = Number.isFinite(headingRad) ? headingRad : 0;
  const cosH = Math.cos(safeH);
  const sinH = Math.sin(safeH);
  const s = Math.max(0.004, scale);
  const safeSpin = Number.isFinite(wheelSpinRad) ? wheelSpinRad : 0;
  const safeSteer = Math.max(-0.45, Math.min(0.45, Number.isFinite(steerAngleRad) ? steerAngleRad : 0));
  const safePitch = Math.max(-0.35, Math.min(0.35, Number.isFinite(pitchRad) ? pitchRad : 0));
  const safeRoll = Math.max(-0.35, Math.min(0.35, Number.isFinite(rollRad) ? rollRad : 0));
  const bodyY = wyExag + (Number.isFinite(suspHeave) ? suspHeave : 0) * s;

  const chassisArr: number[] = [];
  const deckArr: number[] = [];
  const wheelsArr: number[] = [];
  const mastArr: number[] = [];
  const goldArr: number[] = [];
  const shadowArr: number[] = [];

  // Contact shadow disc beneath rover chassis
  const shY = wyExag + 0.0012;
  const shSegs = 16;
  for (let i = 0; i < shSegs; i++) {
    const a0 = (i / shSegs) * Math.PI * 2;
    const a1 = ((i + 1) / shSegs) * Math.PI * 2;
    const rx = 0.95 * s;
    const rz = 0.78 * s;
    const p0x = Math.cos(a0) * rx;
    const p0z = Math.sin(a0) * rz;
    const p1x = Math.cos(a1) * rx;
    const p1z = Math.sin(a1) * rz;
    const x0 = wx + p0x * cosH - p0z * sinH;
    const z0 = wz + p0x * sinH + p0z * cosH;
    const x1 = wx + p1x * cosH - p1z * sinH;
    const z1 = wz + p1x * sinH + p1z * cosH;
    shadowArr.push(wx, shY, wz, 0, 1, 0, 0.5, 0.5);
    shadowArr.push(x0, shY, z0, 0, 1, 0, 0.5, 0.5);
    shadowArr.push(x1, shY, z1, 0, 1, 0, 0.5, 0.5);
  }

  // Brushed titanium structural frame, lower skid chassis, rear MMRTG fins & robotic arm
  appendRotatedBox(chassisArr, wx, bodyY, wz, cosH, sinH, 0, 0.48 * s, 0, 0.70 * s, 0.14 * s, 0.42 * s);
  appendRotatedBox(chassisArr, wx, bodyY, wz, cosH, sinH, -0.76 * s, 0.56 * s, 0, 0.14 * s, 0.15 * s, 0.24 * s);
  // Robotic sampling arm assembly
  appendRotatedBox(chassisArr, wx, bodyY, wz, cosH, sinH, 0.88 * s, 0.44 * s, 0, 0.14 * s, 0.035 * s, 0.035 * s);
  appendRotatedBox(chassisArr, wx, bodyY, wz, cosH, sinH, 1.04 * s, 0.40 * s, 0, 0.07 * s, 0.07 * s, 0.08 * s);
  // Front HazCam stereo bar
  appendRotatedBox(chassisArr, wx, bodyY, wz, cosH, sinH, 0.78 * s, 0.44 * s, -0.14 * s, 0.04 * s, 0.04 * s, 0.05 * s);
  appendRotatedBox(chassisArr, wx, bodyY, wz, cosH, sinH, 0.78 * s, 0.44 * s, 0.14 * s, 0.04 * s, 0.04 * s, 0.05 * s);

  // Rocker-bogie titanium differential suspension arms (left & right)
  for (const side of [-1, 1]) {
    const zArm = side * 0.50 * s;
    const rollShift = side * Math.sin(safeRoll) * 0.35 * s;
    appendRotatedBox(chassisArr, wx, wyExag + rollShift, wz, cosH, sinH, 0, 0.44 * s, zArm, 0.60 * s, 0.03 * s, 0.03 * s);
    appendRotatedBox(chassisArr, wx, wyExag + rollShift, wz, cosH, sinH, -0.58 * s, 0.33 * s, side * 0.60 * s, 0.035 * s, 0.13 * s, 0.035 * s);
    appendRotatedBox(chassisArr, wx, wyExag + rollShift, wz, cosH, sinH, 0, 0.33 * s, side * 0.60 * s, 0.035 * s, 0.13 * s, 0.035 * s);
    appendRotatedBox(chassisArr, wx, wyExag + rollShift, wz, cosH, sinH, 0.58 * s, 0.33 * s, side * 0.60 * s, 0.035 * s, 0.13 * s, 0.035 * s);
  }

  // Ceramic-white avionics body panels, chamfered nose & thermal radiator top deck
  appendRotatedBox(deckArr, wx, bodyY, wz, cosH, sinH, 0.02 * s, 0.66 * s, 0, 0.66 * s, 0.12 * s, 0.45 * s);
  appendRotatedBox(deckArr, wx, bodyY, wz, cosH, sinH, 0.70 * s, 0.56 * s, 0, 0.12 * s, 0.11 * s, 0.35 * s);
  appendRotatedBox(deckArr, wx, bodyY, wz, cosH, sinH, -0.04 * s, 0.80 * s, 0, 0.64 * s, 0.03 * s, 0.50 * s);
  // Subtle lateral solar/radiator wings
  appendRotatedBox(deckArr, wx, bodyY, wz, cosH, sinH, -0.08 * s, 0.82 * s, -0.54 * s, 0.44 * s, 0.02 * s, 0.16 * s);
  appendRotatedBox(deckArr, wx, bodyY, wz, cosH, sinH, -0.08 * s, 0.82 * s, 0.54 * s, 0.44 * s, 0.02 * s, 0.16 * s);

  // Subtle aerospace-gold MLI foil side trims, high-gain dish & optical bezels
  appendRotatedBox(goldArr, wx, bodyY, wz, cosH, sinH, 0, 0.56 * s, -0.46 * s, 0.56 * s, 0.06 * s, 0.015 * s);
  appendRotatedBox(goldArr, wx, bodyY, wz, cosH, sinH, 0, 0.56 * s, 0.46 * s, 0.56 * s, 0.06 * s, 0.015 * s);
  appendRotatedBox(goldArr, wx, bodyY, wz, cosH, sinH, -0.52 * s, 1.22 * s, -0.22 * s, 0.17 * s, 0.025 * s, 0.17 * s);

  // 6 dark metallic lunar wheels with rotating tread spokes
  const wheelConfigs: Array<{ ox: number; oz: number; steerMult: number }> = [
    { ox: -0.58 * s, oz: -0.62 * s, steerMult: -0.7 },
    { ox: -0.58 * s, oz: 0.62 * s, steerMult: -0.7 },
    { ox: 0, oz: -0.62 * s, steerMult: 0 },
    { ox: 0, oz: 0.62 * s, steerMult: 0 },
    { ox: 0.58 * s, oz: -0.62 * s, steerMult: 1.0 },
    { ox: 0.58 * s, oz: 0.62 * s, steerMult: 1.0 },
  ];
  for (const wc of wheelConfigs) {
    const wYaw = safeH + safeSteer * wc.steerMult;
    const wCos = Math.cos(wYaw);
    const wSin = Math.sin(wYaw);
    const cx = wx + wc.ox * cosH - wc.oz * sinH;
    const terrainDeltaY = wc.ox * Math.sin(safePitch) + wc.oz * Math.sin(safeRoll);
    const cy = wyExag + 0.21 * s + terrainDeltaY * 0.45;
    const cz = wz + wc.ox * sinH + wc.oz * cosH;
    const spokeA = Math.cos(safeSpin) * 0.14 * s;
    const spokeB = Math.sin(safeSpin) * 0.14 * s;
    appendRotatedBox(wheelsArr, cx, cy, cz, wCos, wSin, 0, 0, 0, 0.21 * s, 0.21 * s, 0.11 * s);
    appendRotatedBox(wheelsArr, cx, cy, cz, wCos, wSin, spokeA, spokeB, 0, 0.06 * s, 0.06 * s, 0.125 * s);
    appendRotatedBox(wheelsArr, cx, cy, cz, wCos, wSin, -spokeA, -spokeB, 0, 0.06 * s, 0.06 * s, 0.125 * s);
    appendRotatedBox(goldArr, cx, cy, cz, wCos, wSin, 0, 0, 0, 0.055 * s, 0.055 * s, 0.128 * s);
  }

  // Mast pole, high-gain boom & ceramic stereo NavCam head
  const mastShift = Math.sin(safePitch) * 0.25 * s;
  appendRotatedBox(mastArr, wx, bodyY + mastShift, wz, cosH, sinH, 0.42 * s, 1.03 * s, 0.10 * s, 0.055 * s, 0.24 * s, 0.055 * s);
  appendRotatedBox(mastArr, wx, bodyY + mastShift, wz, cosH, sinH, -0.48 * s, 1.00 * s, -0.22 * s, 0.035 * s, 0.18 * s, 0.035 * s);
  appendRotatedBox(deckArr, wx, bodyY + mastShift, wz, cosH, sinH, 0.46 * s, 1.30 * s, 0.10 * s, 0.14 * s, 0.085 * s, 0.21 * s);
  appendRotatedBox(goldArr, wx, bodyY + mastShift, wz, cosH, sinH, 0.60 * s, 1.30 * s, 0.02 * s, 0.035 * s, 0.035 * s, 0.035 * s);
  appendRotatedBox(goldArr, wx, bodyY + mastShift, wz, cosH, sinH, 0.60 * s, 1.30 * s, 0.18 * s, 0.035 * s, 0.035 * s, 0.035 * s);

  return {
    chassis: new Float32Array(chassisArr),
    deck: new Float32Array(deckArr),
    wheels: new Float32Array(wheelsArr),
    mast: new Float32Array(mastArr),
    gold: new Float32Array(goldArr),
    shadow: new Float32Array(shadowArr),
  };
}

/** Build a flat circular ground ring marker (stride 8 floats, uExag = 1.0). */
export function buildGroundRingMesh(
  wx: number,
  wyExag: number,
  wz: number,
  innerR = 0.011,
  outerR = 0.017,
  segments = 24
): Float32Array {
  const out: number[] = [];
  const y = wyExag + 0.0022;
  for (let i = 0; i < segments; i++) {
    const a0 = (i / segments) * Math.PI * 2;
    const a1 = ((i + 1) / segments) * Math.PI * 2;
    const c0 = Math.cos(a0);
    const s0 = Math.sin(a0);
    const c1 = Math.cos(a1);
    const s1 = Math.sin(a1);
    const ix0 = wx + c0 * innerR;
    const iz0 = wz + s0 * innerR;
    const ox0 = wx + c0 * outerR;
    const oz0 = wz + s0 * outerR;
    const ix1 = wx + c1 * innerR;
    const iz1 = wz + s1 * innerR;
    const ox1 = wx + c1 * outerR;
    const oz1 = wz + s1 * outerR;
    out.push(ix0, y, iz0, 0, 1, 0, 0, 0);
    out.push(ox0, y, oz0, 0, 1, 0, 0, 0);
    out.push(ox1, y, oz1, 0, 1, 0, 0, 0);
    out.push(ix0, y, iz0, 0, 1, 0, 0, 0);
    out.push(ox1, y, oz1, 0, 1, 0, 0, 0);
    out.push(ix1, y, iz1, 0, 1, 0, 0, 0);
  }
  return new Float32Array(out);
}

/** Build a refined concentric target ground marker (stride 8 floats, uExag = 1.0). */
export function buildConcentricTargetMesh(
  wx: number,
  wyExag: number,
  wz: number,
  outerR = 0.020
): Float32Array {
  const outer = buildGroundRingMesh(wx, wyExag, wz, outerR * 0.72, outerR, 28);
  const inner = buildGroundRingMesh(wx, wyExag, wz, outerR * 0.30, outerR * 0.50, 24);
  const dot = buildGroundRingMesh(wx, wyExag, wz, 0, outerR * 0.14, 16);
  const merged = new Float32Array(outer.length + inner.length + dot.length);
  merged.set(outer, 0);
  merged.set(inner, outer.length);
  merged.set(dot, outer.length + inner.length);
  return merged;
}

/** Build a small diamond ground marker for intermediate checkpoints (stride 8 floats, uExag = 1.0). */
export function buildDiamondMarkerMesh(
  wx: number,
  wyExag: number,
  wz: number,
  radius = 0.0075
): Float32Array {
  const y = wyExag + 0.0024;
  return new Float32Array([
    wx, y, wz - radius, 0, 1, 0, 0, 0,
    wx + radius, y, wz, 0, 1, 0, 0, 0,
    wx, y, wz + radius, 0, 1, 0, 0, 0,
    wx, y, wz - radius, 0, 1, 0, 0, 0,
    wx, y, wz + radius, 0, 1, 0, 0, 0,
    wx - radius, y, wz, 0, 1, 0, 0, 0,
  ]);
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

/**
 * Smooth sharp corners of UV waypoints visually with Chaikin corner-cutting (display only;
 * underlying collision-validated A* waypoints are never altered).
 */
export function smoothRouteUvsForDisplay(uvs: Array<[number, number]>): Array<[number, number]> {
  if (uvs.length <= 2) return uvs;
  const out: Array<[number, number]> = [uvs[0]];
  for (let i = 0; i < uvs.length - 1; i++) {
    const p0 = uvs[i];
    const p1 = uvs[i + 1];
    if (i > 0) {
      out.push([p0[0] * 0.75 + p1[0] * 0.25, p0[1] * 0.75 + p1[1] * 0.25]);
    }
    if (i < uvs.length - 2) {
      out.push([p0[0] * 0.25 + p1[0] * 0.75, p0[1] * 0.25 + p1[1] * 0.75]);
    }
  }
  out.push(uvs[uvs.length - 1]);
  return out;
}

/** Build a thick terrain-following 3D ribbon mesh along UV waypoints (stride 8 floats, uExag = 1.0). */
export function buildRouteRibbonMesh(
  uvs: Array<[number, number]>,
  sampleTerrainYExag: (wx: number, wz: number) => number,
  halfWidth = 0.0065,
  yOffset = 0.0075
): Float32Array {
  if (uvs.length < 2) return new Float32Array(0);
  const smoothed = smoothRouteUvsForDisplay(uvs);
  const out: number[] = [];

  for (let i = 0; i < smoothed.length - 1; i++) {
    const [x0, z0] = uvToWorldXZ(smoothed[i][0], smoothed[i][1]);
    const [x1, z1] = uvToWorldXZ(smoothed[i + 1][0], smoothed[i + 1][1]);
    const dx = x1 - x0;
    const dz = z1 - z0;
    const len = Math.hypot(dx, dz);
    if (len < 1e-6) continue;
    const nx = (-dz / len) * halfWidth;
    const nz = (dx / len) * halfWidth;
    const y0 = sampleTerrainYExag(x0, z0) + yOffset;
    const y1 = sampleTerrainYExag(x1, z1) + yOffset;

    const p0: [number, number, number] = [x0 + nx, y0, z0 + nz];
    const p1: [number, number, number] = [x0 - nx, y0, z0 - nz];
    const p2: [number, number, number] = [x1 - nx, y1, z1 - nz];
    const p3: [number, number, number] = [x1 + nx, y1, z1 + nz];
    const verts = [p0, p1, p2, p0, p2, p3];
    for (const v of verts) {
      out.push(v[0], v[1], v[2], 0, 1, 0, 0, 0);
    }
  }
  return new Float32Array(out);
}

/** Build animated directional chevron triangles along the planned route. */
export function buildRouteChevronsMesh(
  uvs: Array<[number, number]>,
  sampleTerrainYExag: (wx: number, wz: number) => number,
  phase01: number,
  size = 0.011,
  yOffset = 0.0095
): Float32Array {
  if (uvs.length < 2) return new Float32Array(0);
  const out: number[] = [];
  const worldPts = uvs.map((uv) => uvToWorldXZ(uv[0], uv[1]));
  const cum: number[] = [0];
  for (let i = 0; i < worldPts.length - 1; i++) {
    cum.push(cum[cum.length - 1] + Math.hypot(worldPts[i + 1][0] - worldPts[i][0], worldPts[i + 1][1] - worldPts[i][1]));
  }
  const totalLen = cum[cum.length - 1];
  if (totalLen < 0.03) return new Float32Array(0);

  const spacing = Math.max(0.06, totalLen / 8);
  const offset = (phase01 % 1) * spacing;
  for (let d = offset + spacing * 0.25; d < totalLen - 0.02; d += spacing) {
    let seg = 0;
    while (seg < cum.length - 2 && cum[seg + 1] < d) seg++;
    const segLen = Math.max(1e-6, cum[seg + 1] - cum[seg]);
    const t = (d - cum[seg]) / segLen;
    const x0 = worldPts[seg][0];
    const z0 = worldPts[seg][1];
    const x1 = worldPts[seg + 1][0];
    const z1 = worldPts[seg + 1][1];
    const cx = x0 + (x1 - x0) * t;
    const cz = z0 + (z1 - z0) * t;
    const dirX = (x1 - x0) / segLen;
    const dirZ = (z1 - z0) / segLen;
    const perpX = -dirZ;
    const perpZ = dirX;
    const cy = sampleTerrainYExag(cx, cz) + yOffset;

    const tip: [number, number, number] = [cx + dirX * size, cy, cz + dirZ * size];
    const left: [number, number, number] = [cx - dirX * size * 0.55 + perpX * size * 0.85, cy, cz - dirZ * size * 0.55 + perpZ * size * 0.85];
    const right: [number, number, number] = [cx - dirX * size * 0.55 - perpX * size * 0.85, cy, cz - dirZ * size * 0.55 - perpZ * size * 0.85];
    for (const v of [tip, left, right]) {
      out.push(v[0], v[1], v[2], 0, 1, 0, 0, 0);
    }
  }
  return new Float32Array(out);
}

/** Build subtle localized regolith dust puffs behind moving rover wheels. */
export function buildRoverDustMesh(
  wx: number,
  wyExag: number,
  wz: number,
  headingRad: number,
  scale: number,
  phase: number
): Float32Array {
  const arr: number[] = [];
  const cosH = Math.cos(headingRad);
  const sinH = Math.sin(headingRad);
  for (let i = 0; i < 4; i++) {
    const side = i % 2 === 0 ? -1 : 1;
    const p = ((phase + i * 0.25) % 1);
    const ox = (-0.75 - p * 0.85) * scale;
    const oy = (0.08 + p * 0.22) * scale;
    const oz = side * (0.60 + p * 0.18) * scale;
    const r = (0.10 + p * 0.14) * scale;
    appendRotatedBox(arr, wx, wyExag, wz, cosH, sinH, ox, oy, oz, r, r * 0.7, r);
  }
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
