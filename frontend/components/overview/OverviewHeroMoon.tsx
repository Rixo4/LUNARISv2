"use client";

import React, { forwardRef, useEffect, useImperativeHandle, useRef } from "react";
import * as THREE from "three";

export interface HeroMoonMotionState {
  /** Vertical offset in world units for initial rise animation (negative -> 0). */
  riseY: number;
  /** Moon material opacity (0 -> 1). */
  moonOpacity: number;
  /** Cool-blue limb rim intensity (0 -> 1). */
  rimIntensity: number;
}

export interface OverviewHeroMoonHandle {
  zoomIn: () => void;
  zoomOut: () => void;
  resetView: () => void;
}

interface OverviewHeroMoonProps {
  motionStateRef: React.MutableRefObject<HeroMoonMotionState>;
  reducedMotion: boolean;
  onRotationDeg?: (deg: number) => void;
}

/**
 * Lightweight Three.js Lunar sphere cropped along the bottom of the Overview hero.
 * Reuses bundled NASA SVS CGI Moon Kit textures (2k -> 4k/8k + 4k normal map).
 * Pauses automatically when hidden or scrolled off-screen; disposes all GPU objects on unmount.
 */
export const OverviewHeroMoon = forwardRef<OverviewHeroMoonHandle, OverviewHeroMoonProps>(
  function OverviewHeroMoon({ motionStateRef, reducedMotion, onRotationDeg }, ref) {
    const containerRef = useRef<HTMLDivElement | null>(null);
    const targetZoomRef = useRef(4.25);
    const onRotRef = useRef(onRotationDeg);
    onRotRef.current = onRotationDeg;

    useImperativeHandle(ref, () => ({
      zoomIn: () => {
        targetZoomRef.current = Math.max(3.25, targetZoomRef.current - 0.35);
      },
      zoomOut: () => {
        targetZoomRef.current = Math.min(5.2, targetZoomRef.current + 0.35);
      },
      resetView: () => {
        targetZoomRef.current = 4.25;
      },
    }));

    useEffect(() => {
      const container = containerRef.current;
      if (!container) return;

      let disposed = false;
      let rafId = 0;
      let isInView = true;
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
          alpha: true,
          powerPreference: "high-performance",
        });
      } catch {
        return;
      }

      const gl = renderer.getContext();
      if (!gl) {
        renderer.dispose();
        return;
      }

      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      renderer.setClearColor(0x06090f, 0);
      renderer.outputColorSpace = THREE.SRGBColorSpace;
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.06;

      const canvas = renderer.domElement;
      canvas.style.display = "block";
      canvas.style.width = "100%";
      canvas.style.height = "100%";
      container.appendChild(canvas);

      const scene = new THREE.Scene();
      const camera = new THREE.PerspectiveCamera(34, 1.8, 0.1, 50);
      camera.position.set(0, 0, targetZoomRef.current);

      // Strong upper-left directional sunlight with hard terminator, no atmosphere
      const lightDir = new THREE.Vector3(-7.4, 4.1, 4.4).normalize();
      const sunLight = new THREE.DirectionalLight(0xf8fbff, 3.2);
      sunLight.position.copy(lightDir).multiplyScalar(18);
      scene.add(sunLight);

      const ambient = new THREE.AmbientLight(0xdbeafe, 0.016);
      scene.add(ambient);

      const moonGroup = new THREE.Group();
      // Large cropped Moon positioned right-of-center along bottom edge of the full-width hero
      const BASE_POS_X = 0.62;
      const BASE_POS_Y = -1.24;
      moonGroup.position.set(BASE_POS_X, BASE_POS_Y, 0);
      scene.add(moonGroup);

      const moonGeo = trackGeo(new THREE.SphereGeometry(2.05, 96, 96));
      const moonMat = trackMat(
        new THREE.MeshStandardMaterial({
          color: 0xffffff,
          roughness: 1.0,
          metalness: 0.0,
          transparent: true,
          opacity: 1,
        })
      );
      const moonMesh = new THREE.Mesh(moonGeo, moonMat);
      const BASE_Y_ROT = -Math.PI / 2 - 0.18;
      moonMesh.rotation.y = BASE_Y_ROT;
      moonMesh.rotation.z = -0.09;
      moonGroup.add(moonMesh);

      // Soft cool-blue limb rim shader (#38bdf8) with zero atmosphere scatter
      const rimGeo = trackGeo(new THREE.SphereGeometry(2.06, 96, 96));
      const rimMat = trackMat(
        new THREE.ShaderMaterial({
          transparent: true,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
          uniforms: {
            uLightDir: { value: lightDir.clone() },
            uIntensity: { value: reducedMotion ? 0.9 : 0 },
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
              float fresnel = pow(1.0 - ndv, 5.2);
              float sunMask = smoothstep(-0.08, 0.35, dot(normalize(vWorldNormal), normalize(uLightDir)));
              float alpha = fresnel * sunMask * uIntensity * 0.72;
              gl_FragColor = vec4(0.22, 0.74, 0.97, alpha);
            }
          `,
        })
      );
      moonGroup.add(new THREE.Mesh(rimGeo, rimMat));

      // Reuse bundled NASA SVS CGI Moon Kit textures cleanly
      const maxAniso = Math.min(renderer.capabilities.getMaxAnisotropy(), 16);
      const loader = new THREE.TextureLoader();

      const configureAlbedo = (tex: THREE.Texture) => {
        tex.colorSpace = THREE.SRGBColorSpace;
        tex.anisotropy = maxAniso;
        tex.generateMipmaps = true;
        tex.minFilter = THREE.LinearMipmapLinearFilter;
        tex.magFilter = THREE.LinearFilter;
        tex.needsUpdate = true;
      };

      const loadTexture = (url: string): Promise<THREE.Texture> =>
        new Promise((resolve, reject) => loader.load(url, resolve, undefined, reject));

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
            .catch(() => {});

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
              if (prev && prev !== hiTex) prev.dispose();
            })
            .catch(() => {});
        })
        .catch(() => {});

      const handleResize = () => {
        if (!renderer || !container) return;
        const w = Math.max(container.clientWidth, 1);
        const h = Math.max(container.clientHeight, 1);
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
        renderer.setSize(w, h, false);
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
        // Shift Moon more centered when container narrows below 640px
        moonGroup.position.x = w < 620 ? 0.12 : BASE_POS_X;
      };

      handleResize();
      const ro = new ResizeObserver(handleResize);
      ro.observe(container);

      const io = new IntersectionObserver(
        (entries) => {
          isInView = Boolean(entries[0]?.isIntersecting ?? true);
        },
        { threshold: 0.05 }
      );
      io.observe(container);

      // Subtle mouse parallax (<= 12 px equivalent)
      let targetParallaxX = 0;
      let targetParallaxY = 0;
      let curParallaxX = 0;
      let curParallaxY = 0;
      let curZoom = targetZoomRef.current;

      const onPointerMove = (e: PointerEvent) => {
        if (reducedMotion || !container) return;
        const rect = container.getBoundingClientRect();
        if (rect.width <= 0 || rect.height <= 0) return;
        const nx = (e.clientX - rect.left) / rect.width - 0.5;
        const ny = (e.clientY - rect.top) / rect.height - 0.5;
        // Maps to ~10-12 px equivalent camera parallax at z ~4.25
        targetParallaxX = nx * 0.055;
        targetParallaxY = -ny * 0.04;
      };

      container.addEventListener("pointermove", onPointerMove, { passive: true });

      const ROT_SPEED_RAD = (1.5 * Math.PI) / 180; // ~1.5 deg/s axial rotation
      let spinAngle = 0;
      let lastMs = 0;
      let lastCompassEmit = 0;

      const renderLoop = (nowMs: number) => {
        if (disposed) return;
        rafId = window.requestAnimationFrame(renderLoop);
        if (document.hidden || !isInView || !renderer) {
          lastMs = nowMs;
          return;
        }

        const dt = lastMs ? Math.min(0.05, (nowMs - lastMs) / 1000) : 0.016;
        lastMs = nowMs;

        const mState = motionStateRef.current;
        moonGroup.position.y = BASE_POS_Y + (reducedMotion ? 0 : mState.riseY);
        moonMat.opacity = reducedMotion ? 1 : mState.moonOpacity;
        rimMat.uniforms.uIntensity.value = reducedMotion ? 0.9 : mState.rimIntensity;

        if (!reducedMotion) {
          spinAngle += ROT_SPEED_RAD * dt;
          moonMesh.rotation.y = BASE_Y_ROT + spinAngle;
          const lerpT = Math.min(1, dt * 4.5);
          curParallaxX += (targetParallaxX - curParallaxX) * lerpT;
          curParallaxY += (targetParallaxY - curParallaxY) * lerpT;
        }

        curZoom += (targetZoomRef.current - curZoom) * Math.min(1, dt * 6);
        camera.position.set(curParallaxX, curParallaxY, curZoom);
        camera.lookAt(0, 0, 0);

        if (nowMs - lastCompassEmit > 90 && onRotRef.current) {
          lastCompassEmit = nowMs;
          onRotRef.current(((spinAngle * 180) / Math.PI) % 360);
        }

        renderer.render(scene, camera);
      };

      if (reducedMotion) {
        moonGroup.position.y = BASE_POS_Y;
        moonMat.opacity = 1;
        rimMat.uniforms.uIntensity.value = 0.9;
        renderer.render(scene, camera);
        // Also re-render once initial texture finishes loading in reduced-motion mode
        const staticTimer = window.setInterval(() => {
          if (moonMat.map && renderer) {
            renderer.render(scene, camera);
            if (moonMat.normalMap) window.clearInterval(staticTimer);
          }
        }, 120);
        return () => {
          disposed = true;
          window.clearInterval(staticTimer);
          ro.disconnect();
          io.disconnect();
          container.removeEventListener("pointermove", onPointerMove);
          geometries.forEach((g) => g.dispose());
          materials.forEach((m) => m.dispose());
          textures.forEach((t) => t.dispose());
          renderer?.dispose();
          canvas.remove();
        };
      }

      rafId = window.requestAnimationFrame(renderLoop);

      return () => {
        disposed = true;
        if (rafId) window.cancelAnimationFrame(rafId);
        ro.disconnect();
        io.disconnect();
        container.removeEventListener("pointermove", onPointerMove);
        geometries.forEach((g) => g.dispose());
        materials.forEach((m) => m.dispose());
        textures.forEach((t) => t.dispose());
        renderer?.dispose();
        canvas.remove();
      };
    }, [motionStateRef, reducedMotion]);

    return (
      <div
        ref={containerRef}
        aria-hidden="true"
        className="pointer-events-auto absolute inset-0 overflow-hidden"
      />
    );
  }
);
