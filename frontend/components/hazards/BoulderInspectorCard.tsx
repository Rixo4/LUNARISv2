"use client";

import React from "react";
import { ChevronDown, ChevronUp, Crosshair, Info, Ruler, X } from "lucide-react";
import type { BoulderDetailResponse, SpatialBoulderFeature } from "@/types/lunaris";
import {
  getBoulderAreaM2,
  getBoulderConfidence,
  getBoulderDiameterM,
  getBoulderFeretM,
} from "@/lib/hazards/boulderAnalytics";

export interface BoulderInspectorCardProps {
  selectedFeature: SpatialBoulderFeature | null;
  detail: BoulderDetailResponse | undefined;
  isLoadingDetail: boolean;
  isCollapsed: boolean;
  onToggleCollapse: () => void;
  onFocusBoulder: () => void;
  onClearSelection: () => void;
}

function fmtNum(val: number | null | undefined, digits = 2, suffix = ""): string {
  if (typeof val !== "number" || !Number.isFinite(val)) return "Unavailable";
  return `${val.toFixed(digits)}${suffix}`;
}

export function BoulderInspectorCard({
  selectedFeature,
  detail,
  isLoadingDetail,
  isCollapsed,
  onToggleCollapse,
  onFocusBoulder,
  onClearSelection,
}: BoulderInspectorCardProps) {
  const rec = detail?.record ?? null;
  const props = selectedFeature?.properties;

  const boulderId = rec?.boulder_id ?? props?.boulder_id ?? null;
  const eqDiamM = rec?.equivalent_diameter_m ?? (selectedFeature ? getBoulderDiameterM(selectedFeature) : null);
  const feretMaxM = rec?.feret_max_m ?? (selectedFeature ? getBoulderFeretM(selectedFeature) : null);
  const areaM2 = rec?.area_m2 ?? (selectedFeature ? getBoulderAreaM2(selectedFeature) : null);
  const perimeterM = rec?.perimeter_m ?? null;
  const confidence =
    rec?.confidence_calibrated ??
    rec?.confidence_raw ??
    (selectedFeature ? getBoulderConfidence(selectedFeature) : null);
  const rawConfidence = rec?.confidence_raw ?? props?.confidence_raw ?? null;

  const lonLat = rec?.lunar_lon_lat_deg ?? props?.lunar_lon_lat_deg ?? null;
  const projM = rec?.projected_centroid_m ?? props?.projected_centroid_m ?? null;
  const pixelCentroid = rec?.pixel_centroid ?? props?.pixel_centroid ?? null;
  const heightM =
    typeof rec?.height_m === "number" && Number.isFinite(rec.height_m)
      ? rec.height_m
      : typeof props?.height_m === "number" && Number.isFinite(props.height_m)
        ? props.height_m
        : null;

  return (
    <div className="rounded-[6px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/85">
      <div className="flex items-center justify-between gap-2 border-b border-[var(--border-subtle)]/70 px-3 py-2">
        <button
          type="button"
          onClick={onToggleCollapse}
          className="flex min-w-0 flex-1 items-center gap-2 text-left"
        >
          <Ruler className="h-3.5 w-3.5 shrink-0 text-[var(--accent-primary)]" />
          <span className="truncate font-mono-tech text-[11px] font-semibold tracking-wider text-[var(--text-primary)] uppercase">
            Boulder Inspector
          </span>
          {boulderId && (
            <span className="truncate rounded bg-[var(--accent-primary)]/15 px-1.5 py-0.5 font-mono-tech text-[10px] text-[var(--accent-primary)]">
              {boulderId}
            </span>
          )}
          {isCollapsed ? (
            <ChevronDown className="ml-auto h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" />
          ) : (
            <ChevronUp className="ml-auto h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" />
          )}
        </button>

        {boulderId && (
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={onFocusBoulder}
              title="Zoom to selected boulder"
              className="inline-flex items-center gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-well)] px-1.5 py-0.5 font-mono-tech text-[10px] text-[var(--text-secondary)] hover:border-[var(--accent-primary)]/50 hover:text-[var(--text-primary)]"
            >
              <Crosshair className="h-3 w-3" />
              Locate
            </button>
            <button
              type="button"
              onClick={onClearSelection}
              aria-label="Clear selected boulder"
              className="rounded p-0.5 text-[var(--text-muted)] hover:bg-white/[0.06] hover:text-[var(--text-primary)]"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}
      </div>

      {!isCollapsed && (
        <div className="p-3">
          {!boulderId ? (
            <div className="flex items-center gap-2 rounded-[5px] border border-dashed border-[var(--border-subtle)] bg-[var(--bg-well)]/50 px-3 py-3 text-[11px] text-[var(--text-muted)]">
              <Info className="h-4 w-4 shrink-0 text-[var(--accent-primary)]" />
              <span>Click any boulder on the lunar surface or in the catalogue to inspect its measurements.</span>
            </div>
          ) : (
            <div className="space-y-2.5 text-[11px]">
              <div className="grid grid-cols-2 gap-2">
                <div className="rounded-[5px] border border-[var(--border-subtle)]/70 bg-[var(--bg-well)]/70 px-2.5 py-1.5">
                  <div className="text-[10px] text-[var(--text-muted)]">Equivalent Diameter</div>
                  <div className="font-mono-tech text-[13px] font-semibold text-[var(--text-primary)]">
                    {fmtNum(eqDiamM, 2, " m")}
                  </div>
                </div>
                <div className="rounded-[5px] border border-[var(--border-subtle)]/70 bg-[var(--bg-well)]/70 px-2.5 py-1.5">
                  <div className="text-[10px] text-[var(--text-muted)]">Max Feret Diameter</div>
                  <div className="font-mono-tech text-[13px] font-semibold text-[var(--text-primary)]">
                    {fmtNum(feretMaxM, 2, " m")}
                  </div>
                </div>
                <div className="rounded-[5px] border border-[var(--border-subtle)]/70 bg-[var(--bg-well)]/70 px-2.5 py-1.5">
                  <div className="text-[10px] text-[var(--text-muted)]">Area</div>
                  <div className="font-mono-tech text-[13px] font-semibold text-[var(--text-primary)]">
                    {fmtNum(areaM2, 2, " m²")}
                  </div>
                </div>
                <div className="rounded-[5px] border border-[var(--border-subtle)]/70 bg-[var(--bg-well)]/70 px-2.5 py-1.5">
                  <div className="text-[10px] text-[var(--text-muted)]">Perimeter</div>
                  <div className="font-mono-tech text-[13px] font-semibold text-[var(--text-primary)]">
                    {isLoadingDetail && perimeterM === null ? "Loading..." : fmtNum(perimeterM, 2, " m")}
                  </div>
                </div>
              </div>

              <div className="rounded-[5px] border border-[var(--border-subtle)]/70 bg-[var(--bg-well)]/70 px-2.5 py-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] text-[var(--text-muted)]">
                    Model Detection Confidence
                  </span>
                  <span className="font-mono-tech text-[12px] font-semibold text-violet-300">
                    {confidence !== null ? `${(confidence * 100).toFixed(1)}%` : "Unavailable"}
                  </span>
                </div>
                {rawConfidence !== null && confidence !== rawConfidence && (
                  <div className="mt-0.5 font-mono-tech text-[9px] text-[var(--text-muted)]">
                    Raw score: {(rawConfidence * 100).toFixed(1)}% · Not validated detection accuracy
                  </div>
                )}
              </div>

              <div className="space-y-1 rounded-[5px] border border-[var(--border-subtle)]/70 bg-[var(--bg-well)]/70 px-2.5 py-1.5 font-mono-tech text-[10px]">
                <div className="text-[10px] font-sans text-[var(--text-muted)]">Available Coordinates</div>
                {lonLat && lonLat.length >= 2 && (
                  <div className="flex justify-between text-[var(--text-secondary)]">
                    <span>Lunar Lon / Lat:</span>
                    <span className="text-[var(--text-primary)]">
                      {lonLat[0].toFixed(5)}°, {lonLat[1].toFixed(5)}°
                    </span>
                  </div>
                )}
                {projM && projM.length >= 2 && (
                  <div className="flex justify-between text-[var(--text-secondary)]">
                    <span>Projected (m):</span>
                    <span className="text-[var(--text-primary)]">
                      {projM[0].toFixed(1)}, {projM[1].toFixed(1)}
                    </span>
                  </div>
                )}
                {pixelCentroid && pixelCentroid.length >= 2 && (
                  <div className="flex justify-between text-[var(--text-secondary)]">
                    <span>Pixel Centroid:</span>
                    <span className="text-[var(--text-primary)]">
                      ({Math.round(pixelCentroid[0])}, {Math.round(pixelCentroid[1])}) px
                    </span>
                  </div>
                )}
              </div>

              {(() => {
                const phot = (rec?.uncertainty as Record<string, unknown> | undefined)?.photometry as
                  | Record<string, unknown>
                  | undefined;
                const hLo =
                  typeof props?.height_lower_m === "number"
                    ? props.height_lower_m
                    : typeof phot?.height_lower_m === "number"
                      ? phot.height_lower_m
                      : null;
                const hHi =
                  typeof props?.height_upper_m === "number"
                    ? props.height_upper_m
                    : typeof phot?.height_upper_m === "number"
                      ? phot.height_upper_m
                      : null;
                const hMethod =
                  props?.height_method ??
                  (typeof phot?.height_method === "string" ? phot.height_method : null);
                const shadowLen =
                  typeof props?.shadow_length_m === "number"
                    ? props.shadow_length_m
                    : typeof phot?.shadow_length_m === "number"
                      ? phot.shadow_length_m
                      : null;
                const sunElev =
                  typeof props?.solar_elevation_deg === "number"
                    ? props.solar_elevation_deg
                    : typeof phot?.solar_elevation_deg === "number"
                      ? phot.solar_elevation_deg
                      : null;
                const assocStatus =
                  props?.shadow_association_status ??
                  (typeof phot?.shadow_association_status === "string"
                    ? phot.shadow_association_status
                    : null);
                const rejReason =
                  props?.height_rejection_reason ??
                  (typeof phot?.rejection_reason === "string" ? phot.rejection_reason : null);

                const methodLabel =
                  hMethod === "TERRAIN_CORRECTED_CONDITIONAL"
                    ? "Shadow Photometry + DEM Slope"
                    : hMethod === "FLAT_TERRAIN_CONDITIONAL"
                      ? "Shadow Photometry (Flat-Terrain)"
                      : hMethod ?? "Photometric Shadow";

                const missingTooltip =
                  rejReason === "SOLAR_GEOMETRY_UNAVAILABLE" ||
                  assocStatus === "SOLAR_GEOMETRY_UNAVAILABLE"
                    ? "Verified solar incidence/azimuth metadata is unavailable for this observation."
                    : assocStatus === "SHADOW_NOT_FOUND"
                      ? "No unambiguous cast shadow detected along the anti-solar vector."
                      : assocStatus === "MULTIPLE_CANDIDATES"
                        ? "Multiple overlapping shadow candidates along anti-solar vector."
                        : assocStatus === "SHADOW_CLIPPED"
                          ? "Associated cast shadow is clipped at image boundary."
                          : rejReason
                            ? `Insufficient evidence: ${rejReason.replaceAll("_", " ").toLowerCase()}.`
                            : "Insufficient solar/shadow or resolving DEM evidence.";

                return heightM !== null ? (
                  <div className="space-y-1 rounded-[5px] border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-2">
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] font-medium text-emerald-200">
                        Estimated Height
                      </span>
                      <span className="font-mono-tech text-[12px] font-semibold text-emerald-300">
                        {heightM.toFixed(2)} m
                        {hLo !== null && hHi !== null && (
                          <span className="ml-1 text-[10px] font-normal text-emerald-200/80">
                            ±{((hHi - hLo) * 0.5).toFixed(2)} m
                          </span>
                        )}
                      </span>
                    </div>
                    <div className="font-mono-tech text-[9px] text-emerald-200/80">
                      Method: {methodLabel}
                      {shadowLen !== null ? ` · Shadow ${shadowLen.toFixed(2)} m` : ""}
                      {sunElev !== null ? ` · Sun elev ${sunElev.toFixed(1)}°` : ""}
                    </div>
                  </div>
                ) : (
                  <div
                    title={missingTooltip}
                    className="flex items-center justify-between rounded-[5px] border border-[var(--border-subtle)]/60 bg-[var(--bg-well)]/40 px-2.5 py-1.5 text-[10px] text-[var(--text-muted)]"
                  >
                    <span>Boulder Height</span>
                    <span className="cursor-help font-mono-tech underline decoration-dotted underline-offset-2">
                      Unavailable
                    </span>
                  </div>
                );
              })()}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
