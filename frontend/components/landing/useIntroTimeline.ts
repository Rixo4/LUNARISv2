"use client";

import { useEffect, useRef, useState } from "react";
import gsap from "gsap";
import { INITIAL_SCENE3D_STATE, type Scene3DState } from "./IntroScene3D";
import { INTRO_TAGLINE, LUNAR_EVENTS } from "./landingContent";

export interface HudTimelineState {
  /** Current timeline time in seconds */
  t: number;
  /** Scene 1 (orbit schematic) opacity 0..1 */
  scene1Opacity: number;
  /** Scene 1 red orbit arcs draw progress 0..1 */
  scene1OrbitsProgress: number;
  /** Scene 1 Moon reveal progress 0..1 over 0.7..2.1s */
  scene1RevealProgress: number;
  /** Scene 2 (task log) visible */
  scene2Visible: boolean;
  /** Elapsed seconds inside Scene 2 (for deterministic row typing/progress) */
  scene2Elapsed: number;
  /** Scene 3 tagline visible character count */
  taglineChars: number;
  /** Scene 4 subtle neutral-white upper-left light sweep opacity 0..1 */
  sweepOpacity: number;
  /** Scene 6 HUD frame opacity (top-left rule, bottom strip) 0..1 */
  hudLeftOpacity: number;
  /** Top-left heading typed chars ("KEY LUNAR EVENTS") */
  hudLeftHeadingChars: number;
  /** Top-right block opacity ("HAZARD CLASSES") 0..1 */
  hudRightOpacity: number;
  /** Right block percentage ramp 0..1 */
  hudHazardProgress: number;
  /** Bottom strip opacity 0..1 */
  hudBottomOpacity: number;
  /** Bottom boulder counter ramp 0..1 */
  boulderCounterProgress: number;
  /** Active event index (0..LUNAR_EVENTS.length-1) */
  eventIndex: number;
  /** Active event typing progress 0..1 (forward or backward erase) */
  eventTextProgress: number;
  /** Vertical arrow stem draw progress 0..1 */
  eventStemProgress: number;
  /** Red orbit curve draw progress 0..1 */
  eventOrbitProgress: number;
  /** Dot + card visibility 0..1 */
  eventCardOpacity: number;
  /** Dot + card position interpolation 0..1 between dotStartT and dotEndT */
  eventDotSlide: number;
  /** Callout card label typing progress 0..1 */
  eventCardLabelProgress: number;
  /** True once first full 4-event loop finishes (triggers single ENTER-LUNARIS pulse) */
  endPulseTriggered: boolean;
}

const INITIAL_HUD_STATE: HudTimelineState = {
  t: 0,
  scene1Opacity: 1,
  scene1OrbitsProgress: 0,
  scene1RevealProgress: 0,
  scene2Visible: false,
  scene2Elapsed: 0,
  taglineChars: 0,
  sweepOpacity: 0,
  hudLeftOpacity: 0,
  hudLeftHeadingChars: 0,
  hudRightOpacity: 0,
  hudHazardProgress: 0,
  hudBottomOpacity: 0,
  boulderCounterProgress: 0,
  eventIndex: 0,
  eventTextProgress: 0,
  eventStemProgress: 0,
  eventOrbitProgress: 0,
  eventCardOpacity: 0,
  eventDotSlide: 0,
  eventCardLabelProgress: 0,
  endPulseTriggered: false,
};

/**
 * Deterministic HUD state evaluator for any timestamp t >= 0.
 * Keeping HUD evaluation pure from `t` makes `timeline.seek(t)` 100% exact at every frame.
 */
function computeHudState(t: number): HudTimelineState {
  const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
  const lerpWindow = (a: number, b: number) => clamp01((t - a) / Math.max(0.0001, b - a));

  // Scene 1: 0.0 - 2.6s
  const scene1Opacity =
    t < 2.25 ? 1 : t < 2.6 ? 1 - lerpWindow(2.25, 2.6) : 0;
  const scene1OrbitsProgress = t < 2.65 ? lerpWindow(0.05, 1.35) : 0;
  const scene1RevealProgress = t < 2.65 ? lerpWindow(0.35, 1.2) : 0;

  // Scene 2: 2.7 - 5.7s
  const scene2Visible = t >= 2.7 && t < 5.7;
  const scene2Elapsed = scene2Visible ? t - 2.7 : 0;

  // Scene 3: Tagline 5.8 - 7.9s (type 5.8..6.4, hold 6.4..7.4, erase 7.4..7.9)
  let taglineChars = 0;
  const tagLen = INTRO_TAGLINE.length;
  if (t >= 5.8 && t < 6.4) {
    taglineChars = Math.floor(lerpWindow(5.8, 6.4) * tagLen);
  } else if (t >= 6.4 && t < 7.4) {
    taglineChars = tagLen;
  } else if (t >= 7.4 && t < 7.9) {
    taglineChars = Math.ceil((1 - lerpWindow(7.4, 7.9)) * tagLen);
  }

  // Scene 4: subtle neutral-white upper-left light sweep (7.2 - 8.2s)
  let sweepOpacity = 0;
  if (t >= 7.2 && t < 7.65) {
    sweepOpacity = lerpWindow(7.2, 7.65);
  } else if (t >= 7.65 && t < 8.25) {
    sweepOpacity = 1 - lerpWindow(7.65, 8.25);
  }

  // Scene 6: HUD chrome fade-in
  const hudLeftOpacity = lerpWindow(10.0, 10.4);
  const hudLeftHeadingChars = Math.floor(lerpWindow(10.1, 10.9) * 16); // "KEY LUNAR EVENTS"
  const hudRightOpacity = lerpWindow(10.5, 11.0);
  const hudBottomOpacity = lerpWindow(10.6, 11.1);
  const hudHazardProgress = lerpWindow(12.2, 15.0);
  const boulderCounterProgress = lerpWindow(11.0, 14.0);

  // Scene 6-7: Event cycle (starts at 11.2s, 5.2s dwell per event)
  let eventIndex = 0;
  let eventTextProgress = 0;
  let eventStemProgress = 0;
  let eventOrbitProgress = 0;
  let eventCardOpacity = 0;
  let eventDotSlide = 0;
  let eventCardLabelProgress = 0;

  const CYCLE_START = 11.2;
  const FIRST_EVENT_DUR = 5.2;
  const LOOP_EVENT_DUR = 5.2;
  const FIRST_FULL_LOOP_END = CYCLE_START + FIRST_EVENT_DUR + (LUNAR_EVENTS.length - 1) * LOOP_EVENT_DUR;

  if (t >= CYCLE_START) {
    let localT = 0;
    let dur = FIRST_EVENT_DUR;
    if (t < CYCLE_START + FIRST_EVENT_DUR) {
      eventIndex = 0;
      localT = t - CYCLE_START;
      dur = FIRST_EVENT_DUR;
    } else {
      const afterFirst = t - (CYCLE_START + FIRST_EVENT_DUR);
      const stepIdx = Math.floor(afterFirst / LOOP_EVENT_DUR);
      eventIndex = (stepIdx + 1) % LUNAR_EVENTS.length;
      localT = afterFirst - stepIdx * LOOP_EVENT_DUR;
      dur = LOOP_EVENT_DUR;
    }

    const eraseStart = dur - 0.85;
    const eraseEnd = dur - 0.12;

    if (localT < eraseStart) {
      eventTextProgress = clamp01(localT / 1.1);
      eventStemProgress = clamp01((localT - 0.1) / 0.45);
      eventOrbitProgress = clamp01((localT - 0.35) / 1.15);
      eventCardOpacity = clamp01((localT - 1.1) / 0.35);
      eventCardLabelProgress = clamp01((localT - 1.15) / 0.45);
      eventDotSlide = clamp01((localT - 1.4) / Math.max(0.4, eraseStart - 1.4));
    } else {
      const back = 1 - clamp01((localT - eraseStart) / Math.max(0.1, eraseEnd - eraseStart));
      eventTextProgress = back;
      eventStemProgress = back;
      eventOrbitProgress = back;
      eventCardOpacity = back;
      eventCardLabelProgress = back;
      eventDotSlide = 1;
    }
  }

  return {
    t,
    scene1Opacity,
    scene1OrbitsProgress,
    scene1RevealProgress,
    scene2Visible,
    scene2Elapsed,
    taglineChars,
    sweepOpacity,
    hudLeftOpacity,
    hudLeftHeadingChars,
    hudRightOpacity,
    hudHazardProgress,
    hudBottomOpacity,
    boulderCounterProgress,
    eventIndex,
    eventTextProgress,
    eventStemProgress,
    eventOrbitProgress,
    eventCardOpacity,
    eventDotSlide,
    eventCardLabelProgress,
    endPulseTriggered: t >= FIRST_FULL_LOOP_END,
  };
}

export interface UseIntroTimelineOptions {
  /** Optional dev QA seek timestamp in seconds (?introT=T). When set, seeks and pauses. */
  seekTime: number | null;
  /** Timeline starts from t=0 only once this is true (first Moon texture ready). */
  playing?: boolean;
}

export function useIntroTimeline({ seekTime, playing = true }: UseIntroTimelineOptions) {
  const scene3DRef = useRef<Scene3DState>({ ...INITIAL_SCENE3D_STATE });
  const tlRef = useRef<gsap.core.Timeline | null>(null);
  const [hud, setHud] = useState<HudTimelineState>(() =>
    seekTime !== null ? computeHudState(seekTime) : INITIAL_HUD_STATE
  );

  useEffect(() => {
    const s = scene3DRef.current;
    Object.assign(s, INITIAL_SCENE3D_STATE);

    const clockProxy = { t: 0 };
    let lastHudUpdate = -1;

    const syncHud = (force = false) => {
      const nowT = clockProxy.t;
      s.timeSec = nowT;
      s.taglineClear = nowT >= 5.8 && nowT < 7.9 ? 1 : 0;
      // ~30fps React HUD updates keep main thread ultra-light while 3D runs at 60fps
      if (!force && Math.abs(nowT - lastHudUpdate) < 0.032) return;
      lastHudUpdate = nowT;
      setHud(computeHudState(nowT));
    };

    const tl = gsap.timeline({
      paused: true,
      onUpdate: () => syncHud(false),
    });

    // Master continuous time driver (runs up to 600s so event loop plays smoothly for 10 min)
    tl.to(clockProxy, { t: 600, duration: 600, ease: "none" }, 0);

    // --- SCENE 1: Orbit schematic (0.0 - 2.6s) ---
    tl.addLabel("scene1", 0);
    tl.to(s, { wireRotY: 0.95, wireRotX: 0.24, duration: 2.55, ease: "none" }, 0);
    // Clean spherical Moon fades & scales in smoothly at wireframe center (0.35 - 1.2s)
    tl.to(
      s,
      { moonOpacity: 1, moonScale: 0.42, moonY: 0.25, duration: 0.85, ease: "power2.out" },
      0.35
    );
    // Slight slow rotation during Scene 1
    tl.to(s, { moonRotY: 0.08, duration: 2.0, ease: "none" }, 0.35);
    // Fade out Scene 1 at 2.25 - 2.6s (stars drop to 0 during Scene 2 task log)
    tl.to(s, { wireOpacity: 0, moonOpacity: 0, starsOpacity: 0, duration: 0.35, ease: "power1.in" }, 2.25);

    // --- SCENE 2: Task log (2.7 - 5.7s) ---
    tl.addLabel("scene2", 2.7);

    // --- SCENE 3: Tagline (5.8 - 7.9s) ---
    tl.addLabel("scene3", 5.8);
    // Subtle stars fade up behind tagline 6.8 - 8.0s and hold through HUD scenes
    tl.to(s, { starsOpacity: 1, duration: 1.2, ease: "power1.inOut" }, 6.8);

    // --- SCENE 4: Limb fly-in (7.2 - 9.0s) ---
    tl.addLabel("scene4", 7.2);
    // Snap Moon + camera into close limb fly-in starting pose while Moon is invisible
    tl.set(
      s,
      {
        moonX: 1.15,
        moonY: -2.65,
        moonZ: 0,
        moonScale: 2.05,
        moonTiltZ: -0.22,
        moonRotY: -0.05,
        camX: 0,
        camY: 0,
        camZ: 6.4,
        lookX: 0,
        lookY: 0,
        rimIntensity: 0.9,
      },
      7.15
    );
    // Reveal Moon smoothly as limb rises from bottom-right
    tl.to(s, { moonOpacity: 1, duration: 0.55, ease: "power1.out" }, 7.2);
    // Limb rises to fill lower ~80-85% of viewport by t=9.0s, keeping header space clear
    tl.to(
      s,
      {
        moonX: 0.45,
        moonY: -1.78,
        moonScale: 1.98,
        camZ: 6.3,
        moonRotY: 0.02,
        duration: 1.8,
        ease: "power2.inOut",
      },
      7.2
    );

    // --- SCENE 5: Pull-back (9.0 - 11.1s) ---
    tl.addLabel("scene5", 9.0);
    // Pull back smoothly so Moon settles at ~47% x / 52% y, diameter ~50% of viewport height
    tl.to(
      s,
      {
        moonX: -0.18,
        moonY: -0.08,
        moonScale: 1.02,
        moonTiltZ: -0.16,
        camX: 0,
        camY: 0,
        camZ: 9.6,
        rimIntensity: 0.55,
        duration: 2.1,
        ease: "power2.inOut",
      },
      9.0
    );

    // --- SCENES 6 & 7: HUD + Event Cycle (11.1s onward) ---
    tl.addLabel("scene6", 11.1);
    tl.addLabel("scene7", 15.6);
    // Almost imperceptible slow drift
    tl.to(s, { moonRotY: 0.32, duration: 588, ease: "none" }, 11.1);

    tlRef.current = tl;

    if (seekTime !== null) {
      tl.seek(Math.max(0, seekTime), false);
      tl.pause();
      syncHud(true);
    }

    return () => {
      tl.kill();
      tlRef.current = null;
    };
  }, [seekTime]);

  // Start from t=0 once the first texture is ready (never mid-way, never twice).
  useEffect(() => {
    if (playing && seekTime === null) tlRef.current?.play(0);
  }, [playing, seekTime]);

  const seek = (timeSec: number) => {
    const tl = tlRef.current;
    if (!tl) return;
    tl.seek(Math.max(0, timeSec), false);
    setHud(computeHudState(Math.max(0, timeSec)));
  };

  return { scene3DRef, hud, seek };
}
