"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Crosshair, Loader2, Move, RotateCw, Trash2, X } from "lucide-react";
import { DEFAULT_BACKEND_URL } from "@/lib/api/client";
import type { UnregisteredDatasetRecord } from "@/lib/lunar/discoveryLocalization";

export interface ReferenceRegionSpec {
  region_id: string;
  name: string;
  bounds_lonlat_deg: [number, number, number, number];
  resolution_m_per_px: number;
  width_px: number;
  height_px: number;
  source: string;
  preview_url: string;
}

export interface ManualPreviewResult {
  status: string;
  method: string;
  region_id: string;
  region_name: string;
  control_point_count: number;
  rmse_meters: number | null;
  confidence: number;
  estimated_orientation_deg: number;
  estimated_gsd_m_per_px: number | null;
  bounds_lonlat_deg: [number, number, number, number];
  center_lon_deg: number;
  center_lat_deg: number;
}

interface ControlPointPair {
  query_x: number;
  query_y: number;
  ref_lon: number;
  ref_lat: number;
  ref_px_pct: number;
  ref_py_pct: number;
  q_px_pct: number;
  q_py_pct: number;
}

interface ManualRegistrationModalProps {
  dataset: UnregisteredDatasetRecord;
  regions: ReferenceRegionSpec[];
  onClose: () => void;
  onRegistered: () => Promise<void> | void;
}

export function ManualRegistrationModal({
  dataset,
  regions,
  onClose,
  onRegistered,
}: ManualRegistrationModalProps) {
  const [regionId, setRegionId] = useState<string>(regions[0]?.region_id ?? "apollo17_taurus_littrow");
  const [mode, setMode] = useState<"transform" | "control_points">("transform");
  const [offsetX, setOffsetX] = useState(0);
  const [offsetY, setOffsetY] = useState(0);
  const [scale, setScale] = useState(0.4);
  const [rotationDeg, setRotationDeg] = useState(0);
  const [opacity, setOpacity] = useState(0.65);

  const [pendingQueryPt, setPendingQueryPt] = useState<{ x: number; y: number; xPct: number; yPct: number } | null>(null);
  const [pairs, setPairs] = useState<ControlPointPair[]>([]);

  const [previewResult, setPreviewResult] = useState<ManualPreviewResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const activeRegion = regions.find((r) => r.region_id === regionId) ?? regions[0] ?? null;
  const queryPreviewUrl = `${DEFAULT_BACKEND_URL}/v1/datasets/${encodeURIComponent(dataset.datasetId)}/preview?max_dim=1024`;
  const refPreviewUrl = activeRegion ? `${DEFAULT_BACKEND_URL}${activeRegion.preview_url}` : "";

  useEffect(() => {
    setPairs([]);
    setPendingQueryPt(null);
    setPreviewResult(null);
    setErrorMsg(null);
  }, [regionId]);

  const handleQueryClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (mode !== "control_points") return;
    const rect = e.currentTarget.getBoundingClientRect();
    const xPct = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const yPct = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
    const qw = dataset.widthPx ?? 512;
    const qh = dataset.heightPx ?? 512;
    setPendingQueryPt({
      x: Number((xPct * qw).toFixed(1)),
      y: Number((yPct * qh).toFixed(1)),
      xPct: xPct * 100,
      yPct: yPct * 100,
    });
  };

  const handleRefClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (mode !== "control_points" || !activeRegion || !pendingQueryPt) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const xPct = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const yPct = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
    const [w, s, east, n] = activeRegion.bounds_lonlat_deg;
    const refLon = w + xPct * (east - w);
    const refLat = n - yPct * (n - s);

    setPairs((prev) => [
      ...prev,
      {
        query_x: pendingQueryPt.x,
        query_y: pendingQueryPt.y,
        ref_lon: Number(refLon.toFixed(7)),
        ref_lat: Number(refLat.toFixed(7)),
        q_px_pct: pendingQueryPt.xPct,
        q_py_pct: pendingQueryPt.yPct,
        ref_px_pct: xPct * 100,
        ref_py_pct: yPct * 100,
      },
    ]);
    setPendingQueryPt(null);
    setPreviewResult(null);
  };

  const buildRequestBody = () => ({
    region_id: regionId,
    control_points:
      mode === "control_points"
        ? pairs.map((p) => ({
            query_x: p.query_x,
            query_y: p.query_y,
            ref_lon: p.ref_lon,
            ref_lat: p.ref_lat,
          }))
        : null,
    transform:
      mode === "transform"
        ? {
            offset_x_frac: offsetX,
            offset_y_frac: offsetY,
            scale,
            rotation_deg: rotationDeg,
          }
        : null,
  });

  const runPreview = async () => {
    if (mode === "control_points" && pairs.length < 3) {
      setErrorMsg("Select at least 3 corresponding control-point pairs before previewing.");
      return;
    }
    setBusy(true);
    setErrorMsg(null);
    try {
      const resp = await fetch(
        `${DEFAULT_BACKEND_URL}/v1/localization/datasets/${encodeURIComponent(dataset.datasetId)}/manual/preview`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(buildRequestBody()),
        }
      );
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || "Preview failed");
      setPreviewResult(data as ManualPreviewResult);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to compute footprint preview.");
    } finally {
      setBusy(false);
    }
  };

  const confirmRegistration = async () => {
    if (mode === "control_points" && pairs.length < 3) {
      setErrorMsg("Select at least 3 corresponding control-point pairs.");
      return;
    }
    setBusy(true);
    setErrorMsg(null);
    try {
      const resp = await fetch(
        `${DEFAULT_BACKEND_URL}/v1/localization/datasets/${encodeURIComponent(dataset.datasetId)}/manual`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(buildRequestBody()),
        }
      );
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || "Registration failed");
      await onRegistered();
      onClose();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to confirm manual registration.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-label="Manual Lunar Spatial Registration"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
    >
      <div className="glass-hud flex max-h-[92vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-[var(--border-subtle)] bg-[#0b0f17] shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-5 py-3.5">
          <div>
            <h2 className="font-display text-sm font-semibold text-[var(--text-primary)]">
              Manual Spatial Registration — {dataset.name}
            </h2>
            <p className="text-[11px] text-[var(--text-secondary)]">
              Align non-georeferenced imagery to a georeferenced lunar reference region (IAU_2015:30100).
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close manual registration"
            className="rounded-lg p-1.5 text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Controls Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]/70 px-5 py-2.5 text-xs">
          <div className="flex items-center gap-2">
            <label className="text-[var(--text-secondary)]" htmlFor="manual-ref-region">
              Reference Region:
            </label>
            <select
              id="manual-ref-region"
              value={regionId}
              onChange={(e) => setRegionId(e.target.value)}
              className="rounded-lg border border-[var(--border-subtle)] bg-[#070a10] px-2.5 py-1 text-xs text-[var(--text-primary)]"
            >
              {regions.map((r) => (
                <option key={r.region_id} value={r.region_id}>
                  {r.name} ({r.resolution_m_per_px} m/px)
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-1 rounded-lg border border-[var(--border-subtle)] bg-[#070a10] p-0.5">
            <button
              type="button"
              onClick={() => {
                setMode("transform");
                setPreviewResult(null);
              }}
              className={`flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-medium ${
                mode === "transform"
                  ? "bg-[var(--accent-primary)] text-[#06090f]"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              <Move className="h-3 w-3" />
              Transform & Overlay
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("control_points");
                setPreviewResult(null);
              }}
              className={`flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-medium ${
                mode === "control_points"
                  ? "bg-[var(--accent-primary)] text-[#06090f]"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              <Crosshair className="h-3 w-3" />
              Control Points ({pairs.length})
            </button>
          </div>
        </div>

        {/* Main Dual Viewport */}
        <div className="grid flex-1 grid-cols-1 gap-4 overflow-y-auto p-5 md:grid-cols-2">
          {/* Left: Uploaded Imagery */}
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-[var(--text-primary)]">Uploaded Image</span>
              <span className="font-mono-tech text-[10px] text-[var(--text-muted)]">
                {dataset.widthPx ?? "?"}×{dataset.heightPx ?? "?"} px
                {mode === "control_points" && " · Click to place query point"}
              </span>
            </div>
            <div
              onClick={handleQueryClick}
              className={`relative aspect-square w-full overflow-hidden rounded-xl border border-[var(--border-subtle)] bg-black ${
                mode === "control_points" ? "cursor-crosshair" : ""
              }`}
            >
              <img
                src={queryPreviewUrl}
                alt={dataset.name}
                className="h-full w-full object-contain select-none"
                draggable={false}
              />
              {pairs.map((p, idx) => (
                <div
                  key={idx}
                  style={{ left: `${p.q_px_pct}%`, top: `${p.q_py_pct}%` }}
                  className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 rounded-full border border-white bg-sky-500 px-1.5 py-0.5 font-mono-tech text-[9px] font-bold text-white shadow"
                >
                  {idx + 1}
                </div>
              ))}
              {pendingQueryPt && (
                <div
                  style={{ left: `${pendingQueryPt.xPct}%`, top: `${pendingQueryPt.yPct}%` }}
                  className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 rounded-full border border-white bg-amber-400 px-1.5 py-0.5 font-mono-tech text-[9px] font-bold text-black shadow"
                >
                  ?
                </div>
              )}
            </div>
          </div>

          {/* Right: Georeferenced Reference + Overlay */}
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-[var(--text-primary)]">
                Reference: {activeRegion?.name ?? "Select region"}
              </span>
              <span className="font-mono-tech text-[10px] text-[var(--text-muted)]">
                {mode === "control_points"
                  ? pendingQueryPt
                    ? "Click matching point on reference"
                    : "Place query point first"
                  : "Live overlay preview"}
              </span>
            </div>
            <div
              onClick={handleRefClick}
              className={`relative aspect-square w-full overflow-hidden rounded-xl border border-[var(--border-subtle)] bg-black ${
                mode === "control_points" && pendingQueryPt ? "cursor-crosshair ring-1 ring-amber-400/70" : ""
              }`}
            >
              {refPreviewUrl && (
                <img
                  src={refPreviewUrl}
                  alt={activeRegion?.name ?? "Reference"}
                  className="h-full w-full object-contain select-none"
                  draggable={false}
                />
              )}
              {mode === "transform" && (
                <img
                  src={queryPreviewUrl}
                  alt="Overlay preview"
                  draggable={false}
                  style={{
                    opacity,
                    transform: `translate(${offsetX * 100}%, ${offsetY * 100}%) scale(${scale}) rotate(${rotationDeg}deg)`,
                  }}
                  className="pointer-events-none absolute inset-0 m-auto h-full w-full object-contain ring-1 ring-sky-400/70"
                />
              )}
              {pairs.map((p, idx) => (
                <div
                  key={idx}
                  style={{ left: `${p.ref_px_pct}%`, top: `${p.ref_py_pct}%` }}
                  className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 rounded-full border border-white bg-emerald-500 px-1.5 py-0.5 font-mono-tech text-[9px] font-bold text-white shadow"
                >
                  {idx + 1}
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Adjustment Sliders or Tie-Point List + Footprint Preview */}
        <div className="border-t border-[var(--border-subtle)] bg-[var(--bg-surface)]/75 px-5 py-3 space-y-3 text-xs">
          {mode === "transform" ? (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
              <label className="space-y-1">
                <span className="flex justify-between text-[10px] text-[var(--text-secondary)]">
                  <span>Offset X</span>
                  <span className="font-mono-tech">{(offsetX * 100).toFixed(0)}%</span>
                </span>
                <input
                  type="range"
                  min={-0.45}
                  max={0.45}
                  step={0.01}
                  value={offsetX}
                  onChange={(e) => {
                    setOffsetX(Number(e.target.value));
                    setPreviewResult(null);
                  }}
                  className="w-full accent-[var(--accent-primary)]"
                />
              </label>
              <label className="space-y-1">
                <span className="flex justify-between text-[10px] text-[var(--text-secondary)]">
                  <span>Offset Y</span>
                  <span className="font-mono-tech">{(offsetY * 100).toFixed(0)}%</span>
                </span>
                <input
                  type="range"
                  min={-0.45}
                  max={0.45}
                  step={0.01}
                  value={offsetY}
                  onChange={(e) => {
                    setOffsetY(Number(e.target.value));
                    setPreviewResult(null);
                  }}
                  className="w-full accent-[var(--accent-primary)]"
                />
              </label>
              <label className="space-y-1">
                <span className="flex justify-between text-[10px] text-[var(--text-secondary)]">
                  <span>Scale</span>
                  <span className="font-mono-tech">{scale.toFixed(2)}×</span>
                </span>
                <input
                  type="range"
                  min={0.1}
                  max={1.5}
                  step={0.02}
                  value={scale}
                  onChange={(e) => {
                    setScale(Number(e.target.value));
                    setPreviewResult(null);
                  }}
                  className="w-full accent-[var(--accent-primary)]"
                />
              </label>
              <label className="space-y-1">
                <span className="flex justify-between text-[10px] text-[var(--text-secondary)]">
                  <span className="inline-flex items-center gap-1">
                    <RotateCw className="h-2.5 w-2.5" /> Rotation
                  </span>
                  <span className="font-mono-tech">{rotationDeg}°</span>
                </span>
                <input
                  type="range"
                  min={-180}
                  max={180}
                  step={1}
                  value={rotationDeg}
                  onChange={(e) => {
                    setRotationDeg(Number(e.target.value));
                    setPreviewResult(null);
                  }}
                  className="w-full accent-[var(--accent-primary)]"
                />
              </label>
              <label className="space-y-1">
                <span className="flex justify-between text-[10px] text-[var(--text-secondary)]">
                  <span>Opacity</span>
                  <span className="font-mono-tech">{Math.round(opacity * 100)}%</span>
                </span>
                <input
                  type="range"
                  min={0.15}
                  max={1.0}
                  step={0.05}
                  value={opacity}
                  onChange={(e) => setOpacity(Number(e.target.value))}
                  className="w-full accent-[var(--accent-primary)]"
                />
              </label>
            </div>
          ) : (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-[11px] text-[var(--text-secondary)]">
                Tie points: <strong className="text-[var(--text-primary)]">{pairs.length}</strong> (minimum 3
                non-collinear pairs required)
              </div>
              {pairs.length > 0 && (
                <button
                  type="button"
                  onClick={() => {
                    setPairs([]);
                    setPendingQueryPt(null);
                    setPreviewResult(null);
                  }}
                  className="inline-flex items-center gap-1 rounded border border-[var(--border-subtle)] px-2 py-1 text-[11px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                >
                  <Trash2 className="h-3 w-3" /> Clear Points
                </button>
              )}
            </div>
          )}

          {previewResult && (
            <div className="rounded-lg border border-sky-400/40 bg-sky-950/35 px-3 py-2 font-mono-tech text-[10px] text-sky-200">
              Preview Validated · Method: {previewResult.method} · Confidence:{" "}
              {(previewResult.confidence * 100).toFixed(0)}% · Center:{" "}
              {previewResult.center_lat_deg.toFixed(4)}°, {previewResult.center_lon_deg.toFixed(4)}° · GSD:{" "}
              {previewResult.estimated_gsd_m_per_px ?? "?"} m/px
              {previewResult.rmse_meters != null ? ` · RMSE: ${previewResult.rmse_meters} m` : ""}
            </div>
          )}

          {errorMsg && (
            <div className="rounded-lg border border-amber-500/40 bg-amber-950/60 px-3 py-1.5 text-[11px] text-amber-200">
              {errorMsg}
            </div>
          )}

          <div className="flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={() => void runPreview()}
              disabled={busy}
              className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:border-[var(--accent-primary)] disabled:opacity-50"
            >
              {busy ? "Computing..." : "Preview Footprint"}
            </button>
            <button
              type="button"
              onClick={() => void confirmRegistration()}
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent-primary)] px-3.5 py-1.5 text-xs font-semibold text-[#06090f] hover:brightness-110 disabled:opacity-50"
            >
              {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
              Confirm Registration
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
