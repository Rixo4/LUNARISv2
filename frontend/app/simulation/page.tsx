"use client";

import React, { Suspense } from "react";
import { RoverSimulatorWorkspace } from "@/components/mission/RoverSimulatorWorkspace";

export default function MissionSimulator() {
  return (
    <Suspense
      fallback={
        <div className="p-6 text-xs text-[var(--text-secondary)]">
          Loading Rover Mission Simulator…
        </div>
      }
    >
      <RoverSimulatorWorkspace />
    </Suspense>
  );
}
