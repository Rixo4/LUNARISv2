"use client";

import dynamic from "next/dynamic";

export const DiscoveryDynamicHost = dynamic(() => import("./DiscoveryGlobeViewer"), {
  ssr: false,
  loading: () => (
    <div className="flex h-full w-full items-center justify-center bg-[#05070c] text-xs text-[var(--text-muted)]">
      Loading LUNARIS Discovery Globe...
    </div>
  ),
});
