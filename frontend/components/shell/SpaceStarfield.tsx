"use client";

import React, { useEffect, useRef } from "react";
import { useWorkspaceStore } from "@/stores/workspaceStore";

interface StarSeed {
  x: number;
  y: number;
  z: number;
  baseRadius: number;
  tint: string;
  phase: number;
  twinkleHz: number;
  gleam: boolean;
}

const DARK_TINTS = [
  "238, 244, 255",
  "238, 244, 255",
  "214, 234, 255",
  "186, 230, 253",
  "254, 243, 199",
];

const LIGHT_TINTS = [
  "51, 65, 85",
  "3, 105, 161",
  "79, 70, 229",
];

function createStars(count: number, theme: "dark" | "light"): StarSeed[] {
  let seed = 0x51a2e9;
  const rand = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 4294967296;
  };
  const palette = theme === "dark" ? DARK_TINTS : LIGHT_TINTS;
  const stars: StarSeed[] = [];
  for (let i = 0; i < count; i++) {
    stars.push({
      x: (rand() - 0.5) * 1.45,
      y: (rand() - 0.5) * 1.15,
      z: 0.16 + rand() * 0.84,
      baseRadius: 0.42 + Math.pow(rand(), 1.95) * 1.12,
      tint: palette[Math.floor(rand() * palette.length)],
      phase: rand() * Math.PI * 2,
      twinkleHz: 0.35 + rand() * 0.95,
      gleam: rand() > 0.78,
    });
  }
  return stars;
}

/**
 * Subtle 3D perspective starfield backdrop with gentle shimmer and pointer parallax.
 * Uses a single 2D canvas so it adds zero WebGL context competition for Cesium/3D viewers.
 */
export function SpaceStarfield() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const theme = useWorkspaceStore((s) => s.theme);
  const reducedMotionPref = useWorkspaceStore((s) => s.reducedMotionPref);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    if (typeof navigator !== "undefined" && /jsdom/i.test(navigator.userAgent)) return;
    let ctx: CanvasRenderingContext2D | null = null;
    try {
      ctx = canvas.getContext("2d");
    } catch {
      ctx = null;
    }
    if (!ctx) return;

    const systemReduce =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const reduceMotion =
      reducedMotionPref === "reduce" ||
      (reducedMotionPref === "system" && Boolean(systemReduce));

    const stars = createStars(520, theme);
    let width = 0;
    let height = 0;
    let dpr = 1;
    let rafId = 0;
    let lastTs = 0;
    let targetPx = 0;
    let targetPy = 0;
    let curPx = 0;
    let curPy = 0;

    const resize = () => {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.max(1, Math.floor(width * dpr));
      canvas.height = Math.max(1, Math.floor(height * dpr));
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    const drawFrame = (timeSec: number, dtSec: number) => {
      if (width === 0 || height === 0) return;
      ctx.clearRect(0, 0, width, height);

      if (!reduceMotion) {
        curPx += (targetPx - curPx) * Math.min(1, dtSec * 4.5);
        curPy += (targetPy - curPy) * Math.min(1, dtSec * 4.5);
      }

      const cx = width * 0.5;
      const cy = height * 0.5;
      const scale = Math.max(width, height) * 0.72;
      const maxAlphaScale = theme === "dark" ? 1.0 : 0.46;

      for (let i = 0; i < stars.length; i++) {
        const s = stars[i];
        if (!reduceMotion) {
          s.z -= dtSec * 0.015;
          if (s.z <= 0.1) {
            s.z = 1.0;
          }
        }

        const invZ = 1 / s.z;
        const depthNorm = Math.max(0, Math.min(1, (1 - s.z) / 0.9));
        const px = cx + s.x * scale * invZ * 0.65 + curPx * (0.25 + depthNorm * 0.95);
        const py = cy + s.y * scale * invZ * 0.65 + curPy * (0.25 + depthNorm * 0.95);

        if (px < -16 || px > width + 16 || py < -16 || py > height + 16) continue;

        const farFade = Math.min(1, (1.0 - s.z) * 5.0);
        const nearFade = Math.min(1, (s.z - 0.1) * 9.0);
        const shimmer = reduceMotion
          ? 0.84
          : 0.44 + 0.56 * Math.sin(timeSec * s.twinkleHz * Math.PI * 2 + s.phase);
        const alpha = Math.max(
          0,
          Math.min(1.0, (0.34 + depthNorm * 0.72) * shimmer * farFade * nearFade * maxAlphaScale)
        );
        if (alpha <= 0.015) continue;

        const radius = s.baseRadius * (0.62 + depthNorm * 0.9);

        if (s.gleam && radius > 0.75) {
          const haloR = radius * 3.8;
          const grad = ctx.createRadialGradient(px, py, 0, px, py, haloR);
          grad.addColorStop(0, `rgba(${s.tint}, ${(alpha * 0.55).toFixed(3)})`);
          grad.addColorStop(1, `rgba(${s.tint}, 0)`);
          ctx.fillStyle = grad;
          ctx.beginPath();
          ctx.arc(px, py, haloR, 0, Math.PI * 2);
          ctx.fill();

          if (shimmer > 0.74 && theme === "dark") {
            const arm = radius * 3.1;
            ctx.strokeStyle = `rgba(${s.tint}, ${(alpha * 0.44).toFixed(3)})`;
            ctx.lineWidth = 0.65;
            ctx.beginPath();
            ctx.moveTo(px - arm, py);
            ctx.lineTo(px + arm, py);
            ctx.moveTo(px, py - arm);
            ctx.lineTo(px, py + arm);
            ctx.stroke();
          }
        }

        ctx.fillStyle = `rgba(${s.tint}, ${alpha.toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(px, py, radius, 0, Math.PI * 2);
        ctx.fill();
      }
    };

    const onPointerMove = (e: PointerEvent) => {
      if (reduceMotion || width === 0 || height === 0) return;
      targetPx = ((e.clientX / width) - 0.5) * -18;
      targetPy = ((e.clientY / height) - 0.5) * -14;
    };

    const tick = (nowMs: number) => {
      if (document.hidden) {
        lastTs = nowMs;
        rafId = window.requestAnimationFrame(tick);
        return;
      }
      const dt = lastTs ? Math.min(0.05, (nowMs - lastTs) / 1000) : 0.016;
      lastTs = nowMs;
      drawFrame(nowMs / 1000, dt);
      rafId = window.requestAnimationFrame(tick);
    };

    resize();
    window.addEventListener("resize", resize);
    window.addEventListener("pointermove", onPointerMove, { passive: true });

    if (reduceMotion) {
      drawFrame(0, 0);
    } else {
      rafId = window.requestAnimationFrame(tick);
    }

    return () => {
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", onPointerMove);
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, [theme, reducedMotionPref]);

  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 z-0 overflow-hidden"
      style={{
        background:
          theme === "dark"
            ? "radial-gradient(ellipse 75% 55% at 22% 10%, rgba(56, 189, 248, 0.055) 0%, transparent 65%), radial-gradient(ellipse 65% 50% at 85% 88%, rgba(99, 102, 241, 0.05) 0%, transparent 65%), radial-gradient(ellipse 90% 80% at 50% 50%, #090d14 0%, #04060a 100%)"
            : "radial-gradient(ellipse 75% 55% at 22% 10%, rgba(3, 105, 161, 0.045) 0%, transparent 65%), radial-gradient(ellipse 65% 50% at 85% 88%, rgba(109, 40, 217, 0.035) 0%, transparent 65%), #f2f5fa",
      }}
    >
      <canvas ref={canvasRef} className="block h-full w-full" />
    </div>
  );
}
