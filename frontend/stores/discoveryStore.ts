"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";
import type {
  RegisteredDiscoveryRecord,
  UnregisteredDatasetRecord,
} from "@/lib/lunar/discoveryLocalization";

export interface DiscoveryCameraReadout {
  lonDeg: number | null;
  latDeg: number | null;
  altitudeM: number | null;
}

interface DiscoveryState {
  registeredDiscoveries: RegisteredDiscoveryRecord[];
  unregisteredQueue: UnregisteredDatasetRecord[];
  selectedDiscoveryId: string | null;
  showCoordinateGrid: boolean;
  cameraReadout: DiscoveryCameraReadout;

  mergeRegisteredDiscoveries: (records: RegisteredDiscoveryRecord[]) => void;
  syncRegisteredDiscoveriesFromAtlas: (records: RegisteredDiscoveryRecord[]) => void;
  setUnregisteredQueue: (records: UnregisteredDatasetRecord[]) => void;
  setSelectedDiscoveryId: (id: string | null) => void;
  toggleDiscoveryVisibility: (id: string) => void;
  setShowCoordinateGrid: (show: boolean) => void;
  setCameraReadout: (readout: DiscoveryCameraReadout) => void;
  removeDiscovery: (id: string) => void;
}

export const useDiscoveryStore = create<DiscoveryState>()(
  persist(
    (set) => ({
      registeredDiscoveries: [],
      unregisteredQueue: [],
      selectedDiscoveryId: null,
      showCoordinateGrid: true,
      cameraReadout: { lonDeg: 0, latDeg: 0, altitudeM: 4_200_000 },

      mergeRegisteredDiscoveries: (records) =>
        set((state) => {
          if (records.length === 0) return state;
          const byId = new Map<string, RegisteredDiscoveryRecord>();
          for (const existing of state.registeredDiscoveries) {
            byId.set(existing.id, existing);
          }
          for (const incoming of records) {
            const prev = byId.get(incoming.id);
            byId.set(incoming.id, {
              ...incoming,
              visible: prev ? prev.visible : incoming.visible,
            });
          }
          return {
            registeredDiscoveries: Array.from(byId.values()).sort((a, b) =>
              b.registeredAtUtc.localeCompare(a.registeredAtUtc)
            ),
          };
        }),

      syncRegisteredDiscoveriesFromAtlas: (records) =>
        set((state) => {
          const prevVis = new Map<string, boolean>();
          for (const existing of state.registeredDiscoveries) {
            prevVis.set(existing.id, existing.visible);
          }
          const next = records
            .map((incoming) => ({
              ...incoming,
              visible: prevVis.has(incoming.id) ? Boolean(prevVis.get(incoming.id)) : incoming.visible,
            }))
            .sort((a, b) => b.registeredAtUtc.localeCompare(a.registeredAtUtc));
          const validIds = new Set(next.map((r) => r.id));
          return {
            registeredDiscoveries: next,
            selectedDiscoveryId:
              state.selectedDiscoveryId && validIds.has(state.selectedDiscoveryId)
                ? state.selectedDiscoveryId
                : null,
          };
        }),

      setUnregisteredQueue: (records) => set({ unregisteredQueue: records }),
      setSelectedDiscoveryId: (id) => set({ selectedDiscoveryId: id }),
      toggleDiscoveryVisibility: (id) =>
        set((state) => ({
          registeredDiscoveries: state.registeredDiscoveries.map((d) =>
            d.id === id ? { ...d, visible: !d.visible } : d
          ),
        })),
      setShowCoordinateGrid: (show) => set({ showCoordinateGrid: show }),
      setCameraReadout: (readout) => set({ cameraReadout: readout }),
      removeDiscovery: (id) =>
        set((state) => ({
          registeredDiscoveries: state.registeredDiscoveries.filter((d) => d.id !== id),
          selectedDiscoveryId: state.selectedDiscoveryId === id ? null : state.selectedDiscoveryId,
        })),
    }),
    {
      name: "lunaris-discovery-atlas-v1",
      partialize: (state) => ({
        registeredDiscoveries: state.registeredDiscoveries,
        selectedDiscoveryId: state.selectedDiscoveryId,
        showCoordinateGrid: state.showCoordinateGrid,
      }),
    }
  )
);
