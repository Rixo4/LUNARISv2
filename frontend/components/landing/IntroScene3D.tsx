"use client";

import React, { useEffect, useRef } from "react";
import * as THREE from "three";

export interface Scene3DState {
  /** 0..1 visibility of Scene 1 wireframe celestial sphere */
  wireOpacity: number;
  /** Y rotation (rad) of wireframe sphere */
  wireRotY: number;
  /** X tilt (rad) of wireframe sphere */
  wireRotX: number;
  /** 0..1 visibility of Moon mesh */
  moonOpacity: number;
  /** Uniform scale of Moon mesh */
  moonScale: number;
  /** Moon center world position */
  moonX: number;
  moonY: number;
  moonZ: number;
  /** Extra Moon Y rotation (rad) on top of near-side base orientation */
  moonRotY: number;
  /** Moon Z tilt (rad) */
  moonTiltZ: number;
  /** Camera world position */
  camX: number;
  camY: number;
  camZ: number;
  /** Camera lookAt target */
  lookX: number;
  lookY: number;
  /** Subtle neutral-white rim highlight intensity (0..1) */
  rimIntensity: number;
  /** 0 = flat equirectangular map, 1 = sphere (map-wraps-into-Moon morph, Scene 1) */
  moonUnroll: number;
  /** 0..1 opacity of the neutral-white lat/long graticule on the Moon */
  graticule: number;
  /** Timeline time (seconds) for deterministic star twinkle (scrub-safe) */
  timeSec: number;
  /** Subtle background starfield opacity (0.08 scene 1, 0 scene 2, 0->1 over 12.4..14.4s) */
  starsOpacity: number;
  /** 0..1 clear-zone mask behind the centered tagline text */
  taglineClear: number;
}

export const INITIAL_SCENE3D_STATE: Scene3DState = {
  wireOpacity: 1,
  wireRotY: -0.35,
  wireRotX: 0.14,
  moonOpacity: 0,
  moonScale: 0.37,
  moonX: 0,
  moonY: 0.25,
  moonZ: 0,
  moonRotY: 0,
  moonTiltZ: -0.14,
  camX: 0,
  camY: 0,
  camZ: 10.6,
  lookX: 0,
  lookY: 0,
  rimIntensity: 0,
  moonUnroll: 0,
  graticule: 0,
  timeSec: 0,
  starsOpacity: 0.08,
  taglineClear: 0,
};

interface SphereLabelAnchor {
  text: string;
  /** Position in wireframe-sphere local space (radius = 1) */
  pos: [number, number, number];
  /** Whether anchored to rotating wireframe group or static outer frame */
  rotates: boolean;
}

const SPHERE_LABELS: SphereLabelAnchor[] = [
  { text: "Z", pos: [0, 1.07, 0], rotates: false },
  { text: "N¹", pos: [0, -1.08, 0], rotates: false },
  { text: "S", pos: [-1.08, 0.02, 0], rotates: false },
  { text: "N", pos: [1.08, 0.02, 0], rotates: false },
  { text: "O", pos: [0.05, 0.04, 0.05], rotates: false },
  { text: "P", pos: [-0.45, 0.94, 0.22], rotates: true },
  { text: "A", pos: [-0.22, 0.56, 0.65], rotates: true },
  { text: "R", pos: [-0.88, 0.52, 0.18], rotates: true },
  { text: "K", pos: [0.08, -0.72, 0.52], rotates: true },
  { text: "V", pos: [0.22, -0.58, 0.62], rotates: true },
  { text: "M", pos: [0.88, -0.52, 0.22], rotates: true },
  { text: "C", pos: [0.64, -0.84, 0.2], rotates: true },
  { text: "B", pos: [-0.54, -0.88, 0.2], rotates: true },
];

function createCircleGeometry(radius: number, segments = 128): THREE.BufferGeometry {
  const pts: THREE.Vector3[] = [];
  for (let i = 0; i <= segments; i++) {
    const a = (i / segments) * Math.PI * 2;
    pts.push(new THREE.Vector3(Math.cos(a) * radius, Math.sin(a) * radius, 0));
  }
  return new THREE.BufferGeometry().setFromPoints(pts);
}

interface IntroScene3DProps {
  stateRef: React.MutableRefObject<Scene3DState>;
  onFatalError: () => void;
  /** Called once the first (2k) Moon texture is ready so the timeline can start from t=0. */
  onReady?: () => void;
}

export function IntroScene3D({ stateRef, onFatalError, onReady }: IntroScene3DProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const labelElsRef = useRef<Array<HTMLSpanElement | null>>([]);
  const onFatalRef = useRef(onFatalError);
  onFatalRef.current = onFatalError;
  const onReadyRef = useRef(onReady);
  onReadyRef.current = onReady;

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    let disposed = false;
    let rafId = 0;
    let renderer: THREE.WebGLRenderer | null = null;
    const geometries: THREE.BufferGeometry[] = [];
    const materials: THREE.Material[] = [];
    const textures: THREE.Texture[] = [];

    const trackGeo = <T extends THREE.BufferGeometry>(g: T): T => {
      geometries.push(g);
      return g;
    };
    const trackMat = <T extends THREE.Material>(m: T): T => {
      materials.push(m);
      return m;
    };

    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: false,
        powerPreference: "high-performance",
      });
    } catch {
      onFatalRef.current();
      return;
    }

    const gl = renderer.getContext();
    if (!gl) {
      renderer.dispose();
      onFatalRef.current();
      return;
    }

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setClearColor(0x000000, 1);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.05;

    const canvas = renderer.domElement;
    canvas.style.display = "block";
    canvas.style.width = "100%";
    canvas.style.height = "100%";
    container.appendChild(canvas);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(34, 1536 / 1096, 0.1, 100);

    // Lighting: single directional key from upper-left + near-zero ambient for hard lunar terminator
    const lightDir = new THREE.Vector3(-7.6, 4.3, 4.6).normalize();
    const sunLight = new THREE.DirectionalLight(0xffffff, 3.0);
    sunLight.position.copy(lightDir).multiplyScalar(20);
    scene.add(sunLight);

    const ambient = new THREE.AmbientLight(0xffffff, 0.012);
    scene.add(ambient);

    // --- Subtle Starfield Shell (drawn behind everything, deterministic seeded PRNG) ---
    const starCount = window.innerWidth < 700 ? 1800 : 4000;
    const starPos = new Float32Array(starCount * 3);
    const starColor = new Float32Array(starCount * 3);
    const starSize = new Float32Array(starCount);
    const starAlpha = new Float32Array(starCount);
    const starTwinkle = new Float32Array(starCount * 2); // [periodSec (0=none), phase]

    let seed = 19690720;
    const rand = () => {
      seed = (seed * 1664525 + 1013904223) >>> 0;
      return seed / 4294967296;
    };

    for (let i = 0; i < starCount; i++) {
      // Uniform points on sphere shell R=42
      const u = rand() * 2 - 1;
      const phi = rand() * Math.PI * 2;
      const rXY = Math.sqrt(Math.max(0, 1 - u * u));
      const R = 42;
      starPos[i * 3] = R * rXY * Math.cos(phi);
      starPos[i * 3 + 1] = R * u;
      starPos[i * 3 + 2] = R * rXY * Math.sin(phi);

      // Mostly white with subtle blue/warm tints
      const tint = rand();
      let cr = 0.94;
      let cg = 0.95;
      let cb = 0.97;
      if (tint < 0.18) {
        cr = 0.82; cg = 0.89; cb = 1.0; // hint of blue
      } else if (tint < 0.32) {
        cr = 1.0; cg = 0.92; cb = 0.84; // hint of warm
      }
      starColor[i * 3] = cr;
      starColor[i * 3 + 1] = cg;
      starColor[i * 3 + 2] = cb;

      // Mostly faint with a few brighter
      const bright = rand() < 0.06;
      starSize[i] = bright ? 2.1 + rand() * 1.4 : 0.9 + rand() * 1.1;
      starAlpha[i] = bright ? 0.65 + rand() * 0.3 : 0.16 + rand() * 0.36;

      // ~30% slow twinkle (periods 3-9s)
      starTwinkle[i * 2] = rand() < 0.3 ? 3 + rand() * 6 : 0;
      starTwinkle[i * 2 + 1] = rand() * Math.PI * 2;
    }

    const starGeo = trackGeo(new THREE.BufferGeometry());
    starGeo.setAttribute("position", new THREE.BufferAttribute(starPos, 3));
    starGeo.setAttribute("aColor", new THREE.BufferAttribute(starColor, 3));
    starGeo.setAttribute("aSize", new THREE.BufferAttribute(starSize, 1));
    starGeo.setAttribute("aAlpha", new THREE.BufferAttribute(starAlpha, 1));
    starGeo.setAttribute("aTwinkle", new THREE.BufferAttribute(starTwinkle, 2));

    const starMat = trackMat(
      new THREE.ShaderMaterial({
        transparent: true,
        depthTest: false,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        uniforms: {
          uTime: { value: 0 },
          uOpacity: { value: 0.08 },
          uDpr: { value: renderer.getPixelRatio() },
          uResolution: { value: new THREE.Vector2(1536, 1096) },
          uTaglineClear: { value: 0 },
        },
        vertexShader: `
          attribute vec3 aColor;
          attribute float aSize;
          attribute float aAlpha;
          attribute vec2 aTwinkle;
          uniform float uTime;
          uniform float uDpr;
          varying vec3 vColor;
          varying float vAlpha;
          void main() {
            vColor = aColor;
            vAlpha = aAlpha;
            float tw = aTwinkle.x > 0.0
              ? 1.0 + 0.15 * sin((uTime / aTwinkle.x) * 6.2831853 + aTwinkle.y)
              : 1.0;
            vec4 mvPos = modelViewMatrix * vec4(position, 1.0);
            gl_Position = projectionMatrix * mvPos;
            gl_PointSize = aSize * tw * uDpr;
          }
        `,
        fragmentShader: `
          uniform float uOpacity;
          uniform vec2 uResolution;
          uniform float uTaglineClear;
          varying vec3 vColor;
          varying float vAlpha;
          void main() {
            float d = length(gl_PointCoord - vec2(0.5));
            if (d > 0.5) discard;
            float soft = smoothstep(0.5, 0.05, d);
            float clearMask = 1.0;
            if (uTaglineClear > 0.01) {
              vec2 delta = abs(gl_FragCoord.xy - uResolution * 0.5);
              float inBand = (1.0 - smoothstep(42.0, 66.0, delta.y)) * (1.0 - smoothstep(260.0, 340.0, delta.x));
              clearMask = 1.0 - inBand * uTaglineClear;
            }
            gl_FragColor = vec4(vColor, vAlpha * soft * uOpacity * clearMask);
          }
        `,
      })
    );
    const starPoints = new THREE.Points(starGeo, starMat);
    starPoints.renderOrder = -10;
    starPoints.frustumCulled = false;
    scene.add(starPoints);

    // --- Moon Group ---
    const moonGroup = new THREE.Group();
    scene.add(moonGroup);

    const moonGeo = trackGeo(new THREE.SphereGeometry(1.5, 96, 96));

    // Flat equirectangular "unrolled map" layout for the map -> sphere morph (reference video 2).
    const posAttr = moonGeo.getAttribute("position") as THREE.BufferAttribute;
    const nrmAttr = moonGeo.getAttribute("normal") as THREE.BufferAttribute;
    const uvAttr = moonGeo.getAttribute("uv") as THREE.BufferAttribute;
    const spherePos = Float32Array.from(posAttr.array as ArrayLike<number>);
    const sphereNrm = Float32Array.from(nrmAttr.array as ArrayLike<number>);
    const planePos = new Float32Array(spherePos.length);
    const MAP_W = Math.PI * 1.5;
    const MAP_H = MAP_W / 2;
    for (let i = 0; i < uvAttr.count; i++) {
      planePos[i * 3] = (uvAttr.getX(i) - 0.5) * MAP_W;
      planePos[i * 3 + 1] = (uvAttr.getY(i) - 0.5) * MAP_H;
      planePos[i * 3 + 2] = 0;
    }
    let lastUnroll = 1;
    const applyUnroll = (k: number) => {
      if (k === lastUnroll) return;
      lastUnroll = k;
      const p = posAttr.array as Float32Array;
      const n = nrmAttr.array as Float32Array;
      for (let i = 0; i < p.length; i += 3) {
        p[i] = planePos[i] + (spherePos[i] - planePos[i]) * k;
        p[i + 1] = planePos[i + 1] + (spherePos[i + 1] - planePos[i + 1]) * k;
        p[i + 2] = planePos[i + 2] + (spherePos[i + 2] - planePos[i + 2]) * k;
        let nx = sphereNrm[i] * k;
        let ny = sphereNrm[i + 1] * k;
        let nz = sphereNrm[i + 2] * k + (1 - k);
        const l = Math.hypot(nx, ny, nz) || 1;
        nx /= l; ny /= l; nz /= l;
        n[i] = nx; n[i + 1] = ny; n[i + 2] = nz;
      }
      posAttr.needsUpdate = true;
      nrmAttr.needsUpdate = true;
    };
    const moonMat = trackMat(
      new THREE.MeshStandardMaterial({
        color: 0xffffff,
        roughness: 1.0,
        metalness: 0.0,
        transparent: true,
        opacity: 0,
        depthWrite: true,
      })
    );
    const moonMesh = new THREE.Mesh(moonGeo, moonMat);
    moonMesh.renderOrder = 1;
    // Base Y-rotation so near side (u=0.5, lon 0°) faces +Z camera:
    // Mare Tranquillitatis / Serenitatis central, Mare Crisium right, Apollo 17 (20.19N, 30.77E) sunlit.
    const BASE_MOON_Y_ROT = -Math.PI / 2 - 0.18;
    moonMesh.rotation.y = BASE_MOON_Y_ROT;
    moonGroup.add(moonMesh);

    // Neutral-white lat/long graticule (30 deg), rotates with the Moon surface
    const gratPts: THREE.Vector3[] = [];
    const GR = 1.506;
    const ring = (fn: (a: number) => THREE.Vector3) => {
      for (let i = 0; i < 96; i++) {
        gratPts.push(fn((i / 96) * Math.PI * 2), fn(((i + 1) / 96) * Math.PI * 2));
      }
    };
    for (let lat = -60; lat <= 60; lat += 30) {
      const la = (lat * Math.PI) / 180;
      ring((a) => new THREE.Vector3(Math.cos(la) * Math.cos(a) * GR, Math.sin(la) * GR, Math.cos(la) * Math.sin(a) * GR));
    }
    for (let lon = 0; lon < 180; lon += 30) {
      const lo = (lon * Math.PI) / 180;
      ring((a) => new THREE.Vector3(Math.cos(a) * Math.cos(lo) * GR, Math.sin(a) * GR, Math.cos(a) * Math.sin(lo) * GR));
    }
    const gratMat = trackMat(
      new THREE.LineBasicMaterial({ color: 0xe6e6e6, transparent: true, opacity: 0, depthWrite: false })
    );
    const graticule = new THREE.LineSegments(trackGeo(new THREE.BufferGeometry().setFromPoints(gratPts)), gratMat);
    graticule.visible = false;
    moonMesh.add(graticule);

    // Razor-thin neutral-white sunlit limb rim (no atmosphere, no blue glow)
    const rimGeo = trackGeo(new THREE.SphereGeometry(1.505, 96, 96));
    const rimMat = trackMat(
      new THREE.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        uniforms: {
          uLightDir: { value: lightDir.clone() },
          uIntensity: { value: 0.0 },
        },
        vertexShader: `
          varying vec3 vWorldNormal;
          varying vec3 vViewDir;
          void main() {
            vec4 worldPos = modelMatrix * vec4(position, 1.0);
            vWorldNormal = normalize(mat3(modelMatrix) * normal);
            vViewDir = normalize(cameraPosition - worldPos.xyz);
            gl_Position = projectionMatrix * viewMatrix * worldPos;
          }
        `,
        fragmentShader: `
          uniform vec3 uLightDir;
          uniform float uIntensity;
          varying vec3 vWorldNormal;
          varying vec3 vViewDir;
          void main() {
            float ndv = clamp(dot(normalize(vWorldNormal), normalize(vViewDir)), 0.0, 1.0);
            float fresnel = pow(1.0 - ndv, 7.0);
            float sunMask = smoothstep(-0.02, 0.35, dot(normalize(vWorldNormal), normalize(uLightDir)));
            float alpha = fresnel * sunMask * uIntensity * 0.65;
            gl_FragColor = vec4(0.92, 0.93, 0.95, alpha);
          }
        `,
      })
    );
    const rimMesh = new THREE.Mesh(rimGeo, rimMat);
    moonGroup.add(rimMesh);

    // --- Wireframe Celestial Sphere (Scene 1) ---
    const WIRE_RADIUS = 1.82;
    const wireRoot = new THREE.Group();
    wireRoot.position.set(0, 0.25, 0);
    scene.add(wireRoot);

    const wireRotGroup = new THREE.Group();
    wireRoot.add(wireRotGroup);

    // Dim front-side wireframe lines to ~35% opacity where they pass over the Moon's disc
    const moonDiscUniforms = {
      uMoonCenterPx: { value: new THREE.Vector2(0, 0) },
      uMoonRadiusPx: { value: 0 },
      uMoonVis: { value: 0 },
    };
    const attachMoonDiscFade = (mat: THREE.LineBasicMaterial | THREE.LineDashedMaterial) => {
      mat.depthTest = true;
      mat.depthWrite = false;
      mat.onBeforeCompile = (shader) => {
        shader.uniforms.uMoonCenterPx = moonDiscUniforms.uMoonCenterPx;
        shader.uniforms.uMoonRadiusPx = moonDiscUniforms.uMoonRadiusPx;
        shader.uniforms.uMoonVis = moonDiscUniforms.uMoonVis;
        shader.fragmentShader =
          `uniform vec2 uMoonCenterPx;\nuniform float uMoonRadiusPx;\nuniform float uMoonVis;\n` +
          shader.fragmentShader.replace(
            "#include <opaque_fragment>",
            `float dMoon = distance(gl_FragCoord.xy, uMoonCenterPx);
             float overMoon = (1.0 - smoothstep(uMoonRadiusPx - 2.0, uMoonRadiusPx + 2.0, dMoon)) * uMoonVis;
             diffuseColor.a *= mix(1.0, 0.35, overMoon);
             #include <opaque_fragment>`
          );
      };
      return mat;
    };

    const solidMat = attachMoonDiscFade(
      trackMat(new THREE.LineBasicMaterial({ color: 0xd9d9d9, transparent: true, opacity: 0.85 }))
    );
    const dimSolidMat = attachMoonDiscFade(
      trackMat(new THREE.LineBasicMaterial({ color: 0x9a9a9a, transparent: true, opacity: 0.65 }))
    );
    const dashMat = attachMoonDiscFade(
      trackMat(
        new THREE.LineDashedMaterial({
          color: 0x9a9a9a,
          dashSize: 0.11,
          gapSize: 0.09,
          transparent: true,
          opacity: 0.7,
        })
      )
    );

    // Outer silhouette circle (static facing camera)
    const outerCircle = new THREE.Line(trackGeo(createCircleGeometry(WIRE_RADIUS)), solidMat);
    outerCircle.renderOrder = 2;
    wireRoot.add(outerCircle);

    // Vertical Z-N1 axis
    const zAxisGeo = trackGeo(
      new THREE.BufferGeometry().setFromPoints([
        new THREE.Vector3(0, WIRE_RADIUS, 0),
        new THREE.Vector3(0, -WIRE_RADIUS, 0),
      ])
    );
    const zAxisLine = new THREE.Line(zAxisGeo, solidMat);
    zAxisLine.renderOrder = 2;
    wireRoot.add(zAxisLine);

    // Tilted great circles (rotating in 3D)
    const addRing = (
      r: number,
      rot: [number, number, number],
      dashed: boolean,
      yOffset = 0
    ) => {
      const g = trackGeo(createCircleGeometry(r, 128));
      const line = new THREE.Line(g, dashed ? dashMat : dimSolidMat);
      if (dashed) line.computeLineDistances();
      line.rotation.set(rot[0], rot[1], rot[2]);
      line.position.y = yOffset;
      line.renderOrder = 2;
      wireRotGroup.add(line);
    };

    addRing(WIRE_RADIUS, [Math.PI / 2, 0, 0], false); // Equatorial
    addRing(WIRE_RADIUS, [Math.PI / 2 + 0.16, 0.22, 0], true); // Dashed ecliptic
    addRing(WIRE_RADIUS, [0.18, 0.62, 0.12], false); // Meridian 1
    addRing(WIRE_RADIUS, [-0.25, -0.82, 0.28], true); // Dashed meridian 2
    addRing(WIRE_RADIUS, [0.05, 1.38, -0.15], false); // Meridian 3
    // Lower latitude circle (B-C)
    const latY = -WIRE_RADIUS * 0.76;
    const latR = Math.sqrt(WIRE_RADIUS * WIRE_RADIUS - latY * latY);
    addRing(latR, [Math.PI / 2, 0, 0], true, latY);

    // --- Progressive Offline Texture Loading ---
    const maxAniso = Math.min(renderer.capabilities.getMaxAnisotropy(), 16);
    const loader = new THREE.TextureLoader();

    const configureAlbedo = (tex: THREE.Texture) => {
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.anisotropy = maxAniso;
      tex.generateMipmaps = true;
      tex.minFilter = THREE.LinearMipmapLinearFilter;
      tex.magFilter = THREE.LinearFilter;
      tex.needsUpdate = true;
      return tex;
    };

    const loadTexture = (url: string): Promise<THREE.Texture> =>
      new Promise((resolve, reject) => {
        loader.load(url, resolve, undefined, reject);
      });

    // 1. Instant 2k albedo
    loadTexture("/landing/moon/moon_2k.webp")
      .then((tex2k) => {
        if (disposed) {
          tex2k.dispose();
          return;
        }
        configureAlbedo(tex2k);
        textures.push(tex2k);
        moonMat.map = tex2k;
        moonMat.needsUpdate = true;
        onReadyRef.current?.();

        // 2. Background normal map
        loadTexture("/landing/moon/moon_normal_4k.png")
          .then((normTex) => {
            if (disposed) {
              normTex.dispose();
              return;
            }
            normTex.anisotropy = maxAniso;
            normTex.generateMipmaps = true;
            textures.push(normTex);
            moonMat.normalMap = normTex;
            moonMat.normalScale = new THREE.Vector2(1.15, 1.15);
            moonMat.needsUpdate = true;
          })
          .catch(() => {
            // Non-fatal: albedo still renders cleanly
          });

        // 3. Background hi-res albedo upgrade (8k or 4k fallback on constrained GPU/RAM)
        const maxTexSize = renderer?.capabilities.maxTextureSize ?? 4096;
        const devMem = (navigator as { deviceMemory?: number }).deviceMemory ?? 8;
        const hiResUrl =
          maxTexSize >= 8192 && devMem > 4
            ? "/landing/moon/moon_8k.webp"
            : "/landing/moon/moon_4k.webp";

        loadTexture(hiResUrl)
          .then((hiTex) => {
            if (disposed) {
              hiTex.dispose();
              return;
            }
            configureAlbedo(hiTex);
            textures.push(hiTex);
            const prev = moonMat.map;
            moonMat.map = hiTex;
            moonMat.needsUpdate = true;
            if (prev && prev !== hiTex) {
              prev.dispose();
            }
          })
          .catch(() => {
            // Non-fatal: keep 2k texture
          });
      })
      .catch(() => {
        if (!disposed) onFatalRef.current();
      });

    // --- Resize Handling ---
    const handleResize = () => {
      if (!renderer || !container) return;
      const w = Math.max(container.clientWidth, 1);
      const h = Math.max(container.clientHeight, 1);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h, false);
    };
    handleResize();
    window.addEventListener("resize", handleResize);

    // --- Single RAF Render Loop (pauses when tab hidden) ---
    const projVec = new THREE.Vector3();
    const moonCenterProj = new THREE.Vector3();
    const moonEdgeProj = new THREE.Vector3();

    const renderFrame = () => {
      if (disposed || !renderer) return;
      rafId = window.requestAnimationFrame(renderFrame);
      if (document.hidden) return;

      const s = stateRef.current;
      const cw = container.clientWidth;
      const ch = container.clientHeight;
      const dpr = renderer.getPixelRatio();

      camera.position.set(s.camX, s.camY, s.camZ);
      camera.lookAt(s.lookX, s.lookY, 0);
      camera.updateMatrixWorld();

      // Project Moon screen center & radius for wireframe disc dimming + label culling
      moonCenterProj.set(s.moonX, s.moonY, s.moonZ).project(camera);
      moonEdgeProj.set(s.moonX + 1.5 * s.moonScale, s.moonY, s.moonZ).project(camera);
      const moonScreenX = (moonCenterProj.x * 0.5 + 0.5) * cw;
      const moonScreenY = (-moonCenterProj.y * 0.5 + 0.5) * ch;
      const moonEdgeX = (moonEdgeProj.x * 0.5 + 0.5) * cw;
      const moonRadPx = Math.abs(moonEdgeX - moonScreenX);

      // Update Starfield
      const showStars = s.starsOpacity > 0.002;
      starPoints.visible = showStars;
      if (showStars) {
        starMat.uniforms.uTime.value = s.timeSec;
        starMat.uniforms.uOpacity.value = s.starsOpacity;
        starMat.uniforms.uDpr.value = dpr;
        starMat.uniforms.uResolution.value.set(cw * dpr, ch * dpr);
        starMat.uniforms.uTaglineClear.value = s.taglineClear;
      }

      // Update Moon
      const showMoon = s.moonOpacity > 0.005;
      moonGroup.visible = showMoon;
      if (showMoon) {
        moonGroup.position.set(s.moonX, s.moonY, s.moonZ);
        moonGroup.scale.setScalar(s.moonScale);
        moonGroup.rotation.z = s.moonTiltZ;
        moonGroup.rotation.x = -0.55 * (1 - s.moonUnroll);
        applyUnroll(s.moonUnroll);
        moonMesh.rotation.y = (BASE_MOON_Y_ROT + s.moonRotY) * s.moonUnroll;
        graticule.visible = s.graticule > 0.01 && s.moonUnroll > 0.99;
        gratMat.opacity = s.graticule * s.moonOpacity;
        moonMat.opacity = s.moonOpacity;
        rimMesh.visible = s.rimIntensity > 0.005;
        rimMat.uniforms.uIntensity.value = s.rimIntensity * s.moonOpacity;
      }

      // Update Wireframe Sphere
      const showWire = s.wireOpacity > 0.005;
      wireRoot.visible = showWire;
      if (showWire) {
        wireRotGroup.rotation.y = s.wireRotY;
        wireRotGroup.rotation.x = s.wireRotX;
        solidMat.opacity = 0.85 * s.wireOpacity;
        dimSolidMat.opacity = 0.62 * s.wireOpacity;
        dashMat.opacity = 0.65 * s.wireOpacity;
        moonDiscUniforms.uMoonCenterPx.value.set(moonScreenX * dpr, (ch - moonScreenY) * dpr);
        moonDiscUniforms.uMoonRadiusPx.value = moonRadPx * dpr;
        moonDiscUniforms.uMoonVis.value = showMoon ? s.moonOpacity : 0;
      }

      renderer.render(scene, camera);

      // Project 3D wireframe labels to DOM overlay (cull inside Moon disc +8px; hide center O once Moon appears)
      const moonPresent = s.moonOpacity > 0.05;
      for (let i = 0; i < SPHERE_LABELS.length; i++) {
        const el = labelElsRef.current[i];
        if (!el) continue;
        if (!showWire) {
          el.style.opacity = "0";
          continue;
        }
        const anchor = SPHERE_LABELS[i];
        projVec.set(
          anchor.pos[0] * WIRE_RADIUS,
          anchor.pos[1] * WIRE_RADIUS,
          anchor.pos[2] * WIRE_RADIUS
        );
        if (anchor.rotates) {
          projVec.applyMatrix4(wireRotGroup.matrixWorld);
        } else {
          projVec.applyMatrix4(wireRoot.matrixWorld);
        }
        projVec.project(camera);
        const sx = (projVec.x * 0.5 + 0.5) * cw;
        const sy = (-projVec.y * 0.5 + 0.5) * ch;
        el.style.transform = `translate3d(${sx.toFixed(1)}px, ${sy.toFixed(1)}px, 0) translate(-50%, -50%)`;

        const hiddenByMoon =
          moonPresent &&
          (anchor.text === "O" || Math.hypot(sx - moonScreenX, sy - moonScreenY) < moonRadPx + 8);
        el.style.opacity = hiddenByMoon ? "0" : String(s.wireOpacity * 0.88);
      }
    };

    rafId = window.requestAnimationFrame(renderFrame);

    return () => {
      disposed = true;
      window.cancelAnimationFrame(rafId);
      window.removeEventListener("resize", handleResize);
      geometries.forEach((g) => g.dispose());
      materials.forEach((m) => m.dispose());
      textures.forEach((t) => t.dispose());
      if (renderer) {
        renderer.dispose();
        if (renderer.domElement.parentNode === container) {
          container.removeChild(renderer.domElement);
        }
      }
    };
  }, [stateRef]);

  return (
    <div ref={containerRef} className="pointer-events-none absolute inset-0 overflow-hidden bg-black">
      {/* Very light vignette over the 3D canvas */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0"
        style={{
          background: "radial-gradient(ellipse at center, transparent 60%, rgba(0,0,0,0.45) 100%)",
        }}
      />
      <div className="pointer-events-none absolute inset-0">
        {SPHERE_LABELS.map((lbl, idx) => (
          <span
            key={`${lbl.text}-${idx}`}
            ref={(el) => {
              labelElsRef.current[idx] = el;
            }}
            style={{
              opacity: 0,
              willChange: "transform, opacity",
              transition: "opacity 200ms ease",
              fontVariantNumeric: "tabular-nums",
              fontFeatureSettings: '"zero"',
            }}
            className="font-mono-tech absolute top-0 left-0 select-none text-[clamp(11px,0.8vw,12px)] tracking-[0.04em] text-[#C9C9C9]"
          >
            {lbl.text}
          </span>
        ))}
      </div>
    </div>
  );
}
