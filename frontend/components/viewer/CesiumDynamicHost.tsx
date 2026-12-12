"use client";

import dynamic from "next/dynamic";
import React from "react";
import type { LunarCesiumViewerProps } from "@/components/viewer/LunarCesiumViewer";

const DynamicCesiumViewer = dynamic(() => import("@/components/viewer/LunarCesiumViewer"), {
  ssr: false,
  loading: () => (
    <div className="flex h-full w-full items-center justify-center bg-[#06090f] font-mono-tech text-xs text-[#93a4b8]">
      Initializing client-only Spherical Moon (CesiumJS, R = 1,737,400 m)...
    </div>
  ),
});

export function CesiumDynamicHost(props: LunarCesiumViewerProps) {
  return <DynamicCesiumViewer {...props} />;
}
