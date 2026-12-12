"use client";

import dynamic from "next/dynamic";
import React from "react";
import type { ExplorationMoonViewerProps } from "@/components/viewer/ExplorationMoonViewer";

const DynamicExplorationMoonViewer = dynamic(
  () => import("@/components/viewer/ExplorationMoonViewer"),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-full w-full items-center justify-center bg-[#06090f] font-mono-tech text-xs text-[#93a4b8]">
        Initializing Photorealistic Cesium Moon 3D Tiles (Asset 2684829)...
      </div>
    ),
  }
);

export function ExplorationDynamicHost(props: ExplorationMoonViewerProps) {
  return <DynamicExplorationMoonViewer {...props} />;
}
