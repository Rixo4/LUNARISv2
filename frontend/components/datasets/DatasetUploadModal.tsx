"use client";

import React, { useState } from "react";
import { Upload, X } from "lucide-react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button, ErrorBanner } from "@/components/ui/Primitives";
import { lunarisApi, LunarisApiError } from "@/lib/api/client";

export function DatasetUploadModal({
  open,
  onClose,
  onUploaded,
}: {
  open: boolean;
  onClose: () => void;
  onUploaded: (datasetId: string) => void;
}) {
  const qc = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [datasetName, setDatasetName] = useState("");
  const [gsd, setGsd] = useState("0.6");

  const uploadMut = useMutation({
    mutationFn: async () => {
      if (!file) throw new Error("Select a Tier A Lunar GeoTIFF or Tier B PNG/JPEG image first.");
      const fd = new FormData();
      fd.append("file", file);
      if (datasetName.trim()) fd.append("dataset_name", datasetName.trim());
      if (gsd.trim()) fd.append("assumed_gsd_m_per_px", gsd.trim());
      return lunarisApi.uploadDataset(fd);
    },
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: ["datasets"] });
      onUploaded(res.dataset.dataset_id);
      onClose();
    },
  });

  if (!open) return null;

  const errMsg =
    uploadMut.error instanceof LunarisApiError
      ? `${uploadMut.error.detail} (CID: ${uploadMut.error.correlationId ?? "none"})`
      : uploadMut.error?.message;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Upload Lunar Imagery Dataset"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
    >
      <div className="w-full max-w-md rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 text-xs shadow-xl">
        <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2.5">
          <h3 className="font-display text-sm font-semibold">Upload Lunar Imagery (Tier A / Tier B)</h3>
          <button type="button" onClick={onClose} aria-label="Close upload dialog" className="text-[var(--text-secondary)] hover:text-[var(--text-primary)]">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-3 space-y-3">
          <p className="text-[11px] text-[var(--text-secondary)]">
            Supports Lunar GeoTIFF (IAU_2015:30100) or image-local PNG/JPEG with verified pixel scale. Raw
            Tier C planetary products (.img/.cub) require ISIS3/GDAL map-projection prior to upload.
          </p>

          <label className="flex flex-col gap-1">
            <span className="text-[var(--text-secondary)]">Image File</span>
            <input
              type="file"
              accept=".tif,.tiff,.png,.jpg,.jpeg"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-1.5 text-xs"
            />
          </label>

          <label className="flex flex-col gap-1">
            <span className="text-[var(--text-secondary)]">Dataset Label (optional)</span>
            <input
              type="text"
              placeholder="e.g. Custom NAC Strip Crop"
              value={datasetName}
              onChange={(e) => setDatasetName(e.target.value)}
              className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs"
            />
          </label>

          <label className="flex flex-col gap-1">
            <span className="text-[var(--text-secondary)]">Pixel Scale GSD (m/px, required for Tier B PNG/JPEG)</span>
            <input
              type="number"
              min={0.01}
              max={100}
              step={0.05}
              value={gsd}
              onChange={(e) => setGsd(e.target.value)}
              className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1.5 font-mono-tech text-xs"
            />
          </label>

          {errMsg && <ErrorBanner title="Upload Rejected" detail={errMsg} />}

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button variant="primary" disabled={!file || uploadMut.isPending} onClick={() => uploadMut.mutate()}>
              <Upload className="h-3.5 w-3.5" />
              {uploadMut.isPending ? "Validating & Uploading..." : "Upload & Register"}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
