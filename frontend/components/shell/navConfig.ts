import type { LucideIcon } from "lucide-react";
import {
  Compass,
  FileBarChart2,
  FlaskConical,
  Globe,
  Home,
  Map as MapIcon,
  Orbit,
  Rocket,
  Settings,
  ShieldAlert,
  Telescope,
} from "lucide-react";

export interface NavChildSpec {
  id: string;
  label: string;
  href: string;
  description: string;
  icon: LucideIcon;
}

export interface NavItemSpec {
  id: string;
  label: string;
  shortLabel: string;
  href: string;
  description: string;
  icon: LucideIcon;
  group: "core" | "mission" | "system";
  children?: NavChildSpec[];
}

export const PRIMARY_NAV_ITEMS: NavItemSpec[] = [
  {
    id: "overview",
    label: "Overview",
    shortLabel: "Overview",
    href: "/",
    description: "Planetary intelligence entry & recent analyses",
    icon: Home,
    group: "core",
  },
  {
    id: "moon",
    label: "Global Moon",
    shortLabel: "Moon",
    href: "/moon",
    description: "Interactive IAU_2015:30100 lunar globe: Exploration & Discovery",
    icon: Globe,
    group: "core",
    children: [
      {
        id: "moon-exploration",
        label: "Exploration Mode",
        href: "/moon",
        description: "Photorealistic 3D Tiles, Scientific WMTS & Satellite LROC",
        icon: Telescope,
      },
      {
        id: "moon-discovery",
        label: "Discovery Mode",
        href: "/moon/discovery",
        description: "Blank lunar globe, spatial registration & discovery atlas",
        icon: Orbit,
      },
    ],
  },
  {
    id: "explorer",
    label: "Lunar Explorer",
    shortLabel: "Explorer",
    href: "/explorer",
    description: "Regional 2D orthomosaic & 3D terrain relief",
    icon: MapIcon,
    group: "core",
  },
  {
    id: "analysis",
    label: "Analysis Studio",
    shortLabel: "Analysis",
    href: "/analysis",
    description: "Guided upload, inference runner & boulder catalogue",
    icon: FlaskConical,
    group: "core",
  },
  {
    id: "hazards",
    label: "Hazard Intelligence",
    shortLabel: "Hazards",
    href: "/hazards",
    description: "Dynamic hazard thresholds, terrain, uncertainty & evidence",
    icon: ShieldAlert,
    group: "core",
  },
  {
    id: "mission",
    label: "Mission Planner",
    shortLabel: "Mission",
    href: "/mission",
    description: "SE(2) landing sites, footprint geometry & rover A*",
    icon: Compass,
    group: "mission",
  },
  {
    id: "simulation",
    label: "Mission Simulator",
    shortLabel: "Simulator",
    href: "/simulation",
    description: "PROJECT ODYSSEY Earth-to-Moon 3D mission visualization",
    icon: Rocket,
    group: "mission",
  },
  {
    id: "reports",
    label: "Model Performance",
    shortLabel: "Performance",
    href: "/reports",
    description: "Validated Precision, F1 Score & mAP@50 benchmarks",
    icon: FileBarChart2,
    group: "system",
  },
  {
    id: "settings",
    label: "Settings",
    shortLabel: "Settings",
    href: "/settings",
    description: "Theme, experience level, motion & system info",
    icon: Settings,
    group: "system",
  },
];
