/**
 * All copy and historically verified lunar facts for the LUNARIS landing intro.
 * Every historical entry is verified against NASA NSSDCA / NASA Science mission pages.
 * Orbit arcs are illustrative hand-authored trajectories for HUD display, not ephemeris.
 */

import lunarMissionsData from "./lunarMissions.json";

export const INTRO_HEADER = {
  brandTitle: "LUNARIS-MOON-INTELLIGENCE",
  versionTag: "V3.1",
  wordmark: "LUNARIS",
  skipLabel: "SKIP-INTRO",
  enterLabel: "ENTER-LUNARIS",
} as const;

export const INTRO_TAGLINE = "[THE MOON IS OUR NEXT HORIZON]";

export interface TaskLogRowDef {
  /** 1-based row index (1..30), preserving the reference video's sparse spacing */
  index: number;
  label: string;
  /** Relative start time (seconds from start of scene 2) */
  startOffset: number;
  /** Duration of typing + 0->100% progress fill */
  fillDuration: number;
  /** Whether row stays bright red ACTIVE at the end of scene 2 (matches reference pattern) */
  finalBright: boolean;
}

/**
 * Decorative boot log rows in scene 2 (indices 1, 4, 11, 12, 13, 17, 18, 27, 29).
 * Row 29 optionally reflects real backend health when available.
 */
export const TASK_LOG_ROWS: TaskLogRowDef[] = [
  { index: 1, label: "DEM INGEST:", startOffset: 0.0, fillDuration: 0.9, finalBright: true },
  { index: 4, label: "ORBIT ANALYSIS:", startOffset: 0.45, fillDuration: 0.85, finalBright: false },
  { index: 11, label: "BOULDER DETECTION:", startOffset: 0.85, fillDuration: 0.9, finalBright: true },
  { index: 12, label: "HAZARD CLASSIFICATION:", startOffset: 1.15, fillDuration: 0.95, finalBright: false },
  { index: 13, label: "LANDING SITE SCREENING:", startOffset: 1.45, fillDuration: 0.9, finalBright: true },
  { index: 17, label: "ROVER ROUTE PLANNING:", startOffset: 1.95, fillDuration: 0.95, finalBright: false },
  { index: 18, label: "PROVENANCE CHECK:", startOffset: 2.25, fillDuration: 0.9, finalBright: true },
  { index: 27, label: "REPORT GENERATION:", startOffset: 2.75, fillDuration: 0.95, finalBright: false },
  { index: 29, label: "BACKEND:", startOffset: 3.1, fillDuration: 0.85, finalBright: true },
];

export type MissionSilhouetteId = "luna2" | "apollo11" | "apollo17" | "chandrayaan3";

export interface LunarEventDef {
  id: MissionSilhouetteId;
  monthYear: string;
  year: number;
  title: string;
  body: string;
  objectLabel: string;
  /** Local public image path when available (Apollo 17 ships in repo); otherwise SVG silhouette */
  thumbSrc?: string;
  /** Illustrative SVG orbit path in 1536x1096 coordinate space (not ephemeris) */
  orbitPath: string;
  /** Initial orbit progress t in [0,1] where the dot+card sit */
  dotStartT: number;
  /** Ending orbit progress t in [0,1] as dot+card slide smoothly during event dwell */
  dotEndT: number;
}

export const LUNAR_EVENTS: LunarEventDef[] = [
  {
    // Verified: Luna 2 impacted the Moon on September 14, 1959.
    // Source: https://nssdc.gsfc.nasa.gov/nmc/spacecraft/display.action?id=1959-014A
    id: "luna2",
    monthYear: "SEPTEMBER 1959",
    year: 1959,
    title: 'IMPACT OF "LUNA 2" (USSR)',
    body: "THE FIRST HUMAN-MADE OBJECT TO REACH THE LUNAR SURFACE.",
    objectLabel: "LUNA-2",
    orbitPath: "M 1205 385 C 1495 360, 1525 415, 1345 505 C 1075 635, 515 765, 225 745 C 45 732, 60 660, 340 572",
    dotStartT: 0.56,
    dotEndT: 0.72,
  },
  {
    // Verified: Apollo 11 landed on the Moon on July 20, 1969 at Tranquillity Base.
    // Source: https://nssdc.gsfc.nasa.gov/nmc/spacecraft/display.action?id=1969-059C
    id: "apollo11",
    monthYear: "JULY 1969",
    year: 1969,
    title: 'LANDING OF "APOLLO 11" (USA)',
    body: "THE FIRST CREWED LANDING ON THE MOON, AT TRANQUILLITY BASE.",
    objectLabel: "APOLLO-11",
    orbitPath: "M 1180 355 C 1470 330, 1500 440, 1280 540 C 1010 660, 560 735, 265 715 C 95 702, 110 615, 390 525",
    dotStartT: 0.52,
    dotEndT: 0.68,
  },
  {
    // Verified: Apollo 17 landed on the Moon on December 11, 1972 at Taurus-Littrow (20.19 N, 30.77 E).
    // Source: https://nssdc.gsfc.nasa.gov/nmc/spacecraft/display.action?id=1972-096C
    id: "apollo17",
    monthYear: "DECEMBER 1972",
    year: 1972,
    title: 'LANDING OF "APOLLO 17" (USA)',
    body: "THE LAST CREWED LANDING, AT TAURUS-LITTROW. THE BASELINE OF THIS WORKSPACE.",
    objectLabel: "APOLLO-17",
    thumbSrc: "/assets/apollo17-preview.png",
    orbitPath: "M 1225 405 C 1485 390, 1510 465, 1315 555 C 1045 675, 490 770, 215 740 C 70 722, 90 645, 360 560",
    dotStartT: 0.55,
    dotEndT: 0.71,
  },
  {
    // Verified: Chandrayaan-3 Vikram lander soft-landed near the lunar south pole on August 23, 2023.
    // Source: https://nssdc.gsfc.nasa.gov/nmc/spacecraft/display.action?id=2023-098A
    id: "chandrayaan3",
    monthYear: "AUGUST 2023",
    year: 2023,
    title: 'LANDING OF "CHANDRAYAAN-3" (INDIA)',
    body: "THE FIRST SOFT LANDING NEAR THE LUNAR SOUTH POLE.",
    objectLabel: "CHANDRAYAAN-3",
    orbitPath: "M 1190 365 C 1480 350, 1515 430, 1330 525 C 1060 655, 535 755, 240 735 C 65 720, 85 645, 355 555",
    dotStartT: 0.54,
    dotEndT: 0.70,
  },
];

export const SCENE1_CHART = {
  axisLabelLeft: "Z-AXIS -M",
  axisLabelRight: "X=24⁴",
  minYear: 1950,
  maxYear: 2026,
  yTicks: [30, 20, 10, 0] as const,
  xTicks: [1950, 1960, 1970, 1980, 1990, 2000, 2010, 2020, 2026] as const,
  series: lunarMissionsData.series,
};

export const HUD_LABELS = {
  eventsHeading: "KEY LUNAR EVENTS",
  hazardHeading: "HAZARD CLASSES",
  bouldersHeading: "MAPPED BOULDERS:",
  timeHeading: "TIME REFERENCE:",
} as const;
