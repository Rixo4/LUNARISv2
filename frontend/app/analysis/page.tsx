"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Compass,
  FlaskConical,
  Globe,
  History,
  Loader2,
  Play,
  ShieldAlert,
  Table2,
  Upload,
  XOctagon,
} from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import { BoulderCatalogueTable } from "@/components/scientific/BoulderCatalogueTable";
import { Button, EmptyState, ErrorBanner, MetricRow, StatTile } from "@/components/ui/Primitives";
import { useActiveSession } from "@/hooks/useActiveSession";
import {
  useAnalysisDetailQuery,
  useAnalysisStatusQuery,
  useBoulderSpatialQuery,
  useCancelJobMutation,
  useDatasetMetadataQuery,
  useDatasetsQuery,
  useJobEventsQuery,
  useJobStatusQuery,
  useLayersQuery,
  useModelsQuery,
  useStartAnalysisMutation,
} from "@/hooks/useLunarisQueries";
import { lunarisApi, LunarisApiError } from "@/lib/api/client";
import { useWorkspaceStore } from "@/stores/workspaceStore";

type StudioTab = "wizard" | "catalogue" | "history";

const WIZARD_STEPS = [
  "1. Observation",
  "2. Spatial Check",
  "3. AI Profile",
  "4. Review",
  "5. Processing",
  "6. Results",
];

function AnalysisStudioInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const qc = useQueryClient();

  const { analyses, activeAnalysis, effectiveAnalysisId, effectiveDatasetId, isLoadingAnalyses } =
    useActiveSession();
  const {
    selectedModelId,
    selectedInferenceProfile,
    selectedExecutionMode,
    setModelAndProfile,
    activeJobId,
    setActiveJobId,
    setActiveDatasetId,
    setActiveAnalysisId,
    selectedBoulderId,
    hoveredBoulderId,
    selectBoulder,
    setHoveredBoulder,
    boulderFilters,
    setRenderView,
    setInspectorOpen,
  } = useWorkspaceStore();

  const [tab, setTab] = useState<StudioTab>("catalogue");
  const [wizardStep, setWizardStep] = useState<number>(0);
  const [reuseCached, setReuseCached] = useState<boolean>(true);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [demFile, setDemFile] = useState<File | null>(null);
  const [uploadName, setUploadName] = useState<string>("");
  const [uploadGsd, setUploadGsd] = useState<string>("0.6");
  const [dragOver, setDragOver] = useState<boolean>(false);

  useEffect(() => {
    const stepParam = searchParams.get("step");
    const tabParam = searchParams.get("tab");
    if (stepParam === "upload") {
      setTab("wizard");
      setWizardStep(0);
    } else if (tabParam === "wizard" || tabParam === "catalogue" || tabParam === "history") {
      setTab(tabParam);
    }
  }, [searchParams]);

  const datasets = useDatasetsQuery();
  const datasetMeta = useDatasetMetadataQuery(effectiveDatasetId);
  const models = useModelsQuery();
  const analysisDetail = useAnalysisDetailQuery(effectiveAnalysisId);
  const statusQuery = useAnalysisStatusQuery(effectiveAnalysisId);
  const isCompleted =
    statusQuery.data?.execution_state === "COMPLETED" ||
    statusQuery.data?.execution_state === "COMPLETED_WITH_LIMITATIONS";
  const layersQuery = useLayersQuery(effectiveAnalysisId, isCompleted);
  const orthoLayer = layersQuery.data?.layers?.find((l) => l.layer_id === "orthomosaic") ?? null;
  const spatial = useBoulderSpatialQuery(effectiveAnalysisId, boulderFilters, isCompleted);

  const jobStatus = useJobStatusQuery(activeJobId, Boolean(activeJobId));
  const isJobTerminal = ["COMPLETED", "SUCCEEDED", "FAILED", "CANCELLED"].includes(
    String(jobStatus.data?.status ?? "").toUpperCase()
  );
  const jobEvents = useJobEventsQuery(activeJobId, Boolean(activeJobId), isJobTerminal);
  const cancelJob = useCancelJobMutation();
  const startAnalysis = useStartAnalysisMutation();

  const uploadMut = useMutation({
    mutationFn: async () => {
      if (!uploadFile) throw new Error("Select a Tier A Lunar GeoTIFF or Tier B PNG/JPEG image first.");
      const fd = new FormData();
      fd.append("file", uploadFile);
      if (demFile) fd.append("dem_file", demFile);
      if (uploadName.trim()) fd.append("dataset_name", uploadName.trim());
      if (uploadGsd.trim()) fd.append("assumed_gsd_m_per_px", uploadGsd.trim());
      return lunarisApi.uploadDataset(fd);
    },
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: ["datasets"] });
      selectBoulder(null);
      setActiveAnalysisId(null);
      setActiveJobId(null);
      setActiveDatasetId(res.dataset.dataset_id);
      setWizardStep(1);
    },
  });

  useEffect(() => {
    const st = String(jobStatus.data?.status ?? "").toUpperCase();
    if (st === "COMPLETED" || st === "SUCCEEDED") {
      void qc.invalidateQueries({ queryKey: ["analyses"] });
      void qc.invalidateQueries({ queryKey: ["layers", effectiveAnalysisId] });
      void qc.invalidateQueries({ queryKey: ["hazard-summary", effectiveAnalysisId] });
      void statusQuery.refetch();
      void analysisDetail.refetch();
      void layersQuery.refetch();
      void spatial.refetch();
      if (tab === "wizard" && wizardStep === 4) {
        setWizardStep(5);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobStatus.data?.status]);

  const boulders = spatial.data?.features ?? [];
  const totalUnfiltered = boulders.length;
  const activeModel = models.data?.find((m) => m.model_id === selectedModelId) ?? models.data?.[0];

  const handleLaunchAnalysis = () => {
    startAnalysis.mutate(
      {
        dataset_id: effectiveDatasetId,
        model_id: selectedModelId,
        inference_profile: selectedInferenceProfile,
        execution_mode: selectedExecutionMode,
        reuse_cached_detections: reuseCached,
      },
      {
        onSuccess: (res) => {
          setActiveAnalysisId(res.analysis_id);
          setActiveJobId(res.job_id);
          setWizardStep(4);
        },
      }
    );
  };

  const openBoulderInExplorer = (boulderId: string) => {
    selectBoulder(boulderId);
    setRenderView("regional2d");
    setInspectorOpen(true);
    router.push("/explorer");
  };

  const uploadErrMsg =
    uploadMut.error instanceof LunarisApiError
      ? `${uploadMut.error.detail}`
      : uploadMut.error instanceof Error
        ? uploadMut.error.message
        : null;

  const profileCards = [
    {
      id: "quick_scan" as const,
      title: "Quick Scan",
      method: "Standard YOLO",
      desc: "Fast single-pass whole-tile screening (~331 ms CPU). Benchmarked on shared val (Mask AP50 0.5153).",
    },
    {
      id: "regional_scan" as const,
      title: "Regional Scan",
      method: "Overlapping Native Tiles (512 px, 25% overlap)",
      desc: "Higher small-boulder recall across large orthomosaics (237 Apollo 17 dets). Val benchmark metrics currently unavailable.",
    },
    {
      id: "precision_scan" as const,
      title: "Precision Scan",
      method: "Adaptive Multiscale + ROI Refinement",
      desc: "Highest calibrated accuracy (Val Vector Mask AP50 0.5505, Isotonic ECE 0.0080, Eq-Diam MAE 0.651 m).",
    },
  ];

  return (
    <AppShell
      title="Analysis Studio"
      subtitle="Wizard, Catalogue & Session History"
    >
      <div className="mx-auto max-w-6xl space-y-4">
        <div className="inline-flex min-h-[38px] flex-wrap items-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-well)] p-1">
          <button
            type="button"
            onClick={() => setTab("wizard")}
            className={`inline-flex items-center gap-1.5 rounded-[4px] border px-3 py-1 text-xs font-medium transition-colors duration-150 ${
              tab === "wizard"
                ? "border-[var(--accent-primary)]/50 bg-[var(--accent-primary)]/12 font-semibold text-[var(--text-primary)]"
                : "border-transparent bg-transparent text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
            }`}
          >
            {tab === "wizard" && <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent-primary)]" />}
            <FlaskConical className="h-3.5 w-3.5" />
            New Analysis
          </button>
          <button
            type="button"
            onClick={() => setTab("catalogue")}
            className={`inline-flex items-center gap-1.5 rounded-[4px] border px-3 py-1 text-xs font-medium transition-colors duration-150 ${
              tab === "catalogue"
                ? "border-[var(--accent-primary)]/50 bg-[var(--accent-primary)]/12 font-semibold text-[var(--text-primary)]"
                : "border-transparent bg-transparent text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
            }`}
          >
            {tab === "catalogue" && <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent-primary)]" />}
            <Table2 className="h-3.5 w-3.5" />
            Catalogue
          </button>
          <button
            type="button"
            onClick={() => setTab("history")}
            className={`inline-flex items-center gap-1.5 rounded-[4px] border px-3 py-1 text-xs font-medium transition-colors duration-150 ${
              tab === "history"
                ? "border-[var(--accent-primary)]/50 bg-[var(--accent-primary)]/12 font-semibold text-[var(--text-primary)]"
                : "border-transparent bg-transparent text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
            }`}
          >
            {tab === "history" && <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent-primary)]" />}
            <History className="h-3.5 w-3.5" />
            History ({analyses.length})
          </button>
        </div>
        {/* KPI Strip */}
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <StatTile label="Active Dataset" value={datasetMeta.data?.name ?? effectiveDatasetId} />
          <StatTile label="Active Session" value={activeAnalysis?.analysis_id ?? "None"} mono />
          <StatTile
            label="Mapped Boulders"
            value={
              isLoadingAnalyses || spatial.isLoading
                ? "Loading..."
                : effectiveAnalysisId
                  ? boulders.length
                  : "—"
            }
            mono
            tone="cyan"
          />
          <StatTile
            label="Active Profile"
            value={activeAnalysis?.inference_profile ?? selectedInferenceProfile}
          />
        </div>

        {/* TAB 1: 6-STEP GUIDED ANALYSIS WIZARD */}
        {tab === "wizard" && (
          <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            {/* Stepper Header */}
            <nav aria-label="Analysis steps" className="mb-5 grid grid-cols-2 gap-1.5 border-b border-[var(--border-subtle)] pb-3.5 sm:grid-cols-3 lg:grid-cols-6">
              {WIZARD_STEPS.map((label, idx) => {
                const active = wizardStep === idx;
                const done = wizardStep > idx;
                return (
                  <button
                    key={label}
                    type="button"
                    onClick={() => setWizardStep(idx)}
                    className={`flex items-center gap-2 rounded-[4px] border px-2.5 py-1.5 text-left text-xs transition-colors ${
                      active
                        ? "border-[var(--accent-primary)]/40 bg-[var(--accent-primary)]/12 font-semibold text-[var(--text-primary)]"
                        : done
                          ? "border-transparent text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"
                          : "border-transparent text-[var(--text-muted)] hover:bg-[var(--bg-hover)]"
                    }`}
                  >
                    <span
                      className={`font-mono-tech flex h-5 w-5 shrink-0 items-center justify-center rounded-full border text-[10px] ${
                        active
                          ? "border-[var(--accent-primary)] bg-[var(--accent-primary)] text-white"
                          : done
                            ? "border-[var(--hazard-low)] text-[var(--status-green-text)]"
                            : "border-[var(--border-strong)]"
                      }`}
                    >
                      {done ? "✓" : idx + 1}
                    </span>
                    <span className="truncate">{label.slice(3)}</span>
                  </button>
                );
              })}
            </nav>

            {/* Step 1: Upload Observation */}
            {wizardStep === 0 && (
              <div className="grid gap-5 lg:grid-cols-2">
                <div className="space-y-4">
                  <h2 className="font-display text-base font-semibold">Upload Lunar Observation</h2>
                  <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
                    Accepts <strong>Tier A</strong> map-projected Lunar GeoTIFF (<span className="font-mono-tech">.tif/.tiff</span>, <span className="font-mono-tech">IAU_2015:30100</span>) or <strong>Tier B</strong> PNG/JPEG with verified pixel scale. Raw PDS EDR (<span className="font-mono-tech">.img/.cub</span>) requires ISIS3/GDAL pre-projection.
                  </p>
                  <label
                    onDragOver={(e) => {
                      e.preventDefault();
                      setDragOver(true);
                    }}
                    onDragLeave={() => setDragOver(false)}
                    onDrop={(e) => {
                      e.preventDefault();
                      setDragOver(false);
                      const f = e.dataTransfer.files?.[0];
                      if (f) setUploadFile(f);
                    }}
                    className={`flex cursor-pointer flex-col items-center justify-center rounded-md border border-dashed p-5 text-center transition-colors ${
                      dragOver
                        ? "border-[var(--accent-primary)] bg-[var(--accent-primary)]/10"
                        : "border-[var(--border-strong)] bg-[var(--bg-well)] hover:border-[var(--accent-primary)]/60"
                    }`}
                  >
                    <Upload className="h-6 w-6 text-[var(--accent-primary)]" />
                    <span className="mt-2 text-xs font-medium text-[var(--text-primary)]">
                      {uploadFile ? uploadFile.name : "Drop GeoTIFF / PNG / JPEG here or browse"}
                    </span>
                    <span className="mt-1 text-[11px] text-[var(--text-muted)]">
                      {uploadFile ? `${(uploadFile.size / 1024).toFixed(1)} KiB selected` : "Max upload enforced by backend quota"}
                    </span>
                    <input
                      type="file"
                      accept=".tif,.tiff,.png,.jpg,.jpeg"
                      onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
                      className="sr-only"
                    />
                  </label>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <label className="text-xs">
                      <span className="text-[var(--text-secondary)]">Dataset Label (optional)</span>
                      <input
                        value={uploadName}
                        onChange={(e) => setUploadName(e.target.value)}
                        placeholder="e.g. Fresh3 NAC Strip"
                        className="mt-1 w-full rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2.5 py-1.5 text-xs"
                      />
                    </label>
                    <label className="text-xs">
                      <span className="text-[var(--text-secondary)]">Assumed GSD for Tier B (m/px)</span>
                      <input
                        type="number"
                        step="0.05"
                        min="0.05"
                        value={uploadGsd}
                        onChange={(e) => setUploadGsd(e.target.value)}
                        className="font-mono-tech mt-1 w-full rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2.5 py-1.5 text-xs"
                      />
                    </label>
                    <label className="text-xs sm:col-span-2">
                      <span className="text-[var(--text-secondary)]">Optional Co-Registered Planetary DEM (.tif/.tiff)</span>
                      <input
                        type="file"
                        accept=".tif,.tiff"
                        onChange={(e) => setDemFile(e.target.files?.[0] ?? null)}
                        className="mt-1 block w-full rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2.5 py-1.5 text-xs text-[var(--text-secondary)]"
                      />
                    </label>
                  </div>
                  {uploadErrMsg && <ErrorBanner title="Upload Validation Failed" detail={uploadErrMsg} />}
                  <div className="flex flex-wrap gap-2">
                    <Button
                      variant="primary"
                      disabled={!uploadFile || uploadMut.isPending}
                      onClick={() => uploadMut.mutate()}
                    >
                      {uploadMut.isPending ? "Uploading..." : "Upload & Validate"}
                    </Button>
                    <Button variant="secondary" onClick={() => setWizardStep(1)}>
                      Continue with {effectiveDatasetId} →
                    </Button>
                  </div>
                </div>

                <div className="space-y-3 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-well)] p-4">
                  <div className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                    Or Select Existing Prepared Dataset
                  </div>
                  {(datasets.data ?? []).map((ds) => {
                    const selected = ds.dataset_id === effectiveDatasetId;
                    return (
                      <button
                        key={ds.dataset_id}
                        type="button"
                        onClick={() => {
                          selectBoulder(null);
                          setActiveAnalysisId(null);
                          setActiveJobId(null);
                          setActiveDatasetId(ds.dataset_id);
                        }}
                        className={`flex w-full items-center justify-between rounded-[4px] border p-3 text-left text-xs transition-colors ${
                          selected
                            ? "border-[var(--accent-primary)] border-l-2 border-l-[var(--accent-primary)] bg-[var(--accent-primary)]/10"
                            : "border-[var(--border-subtle)] bg-[var(--bg-surface)] hover:border-[var(--border-strong)]"
                        }`}
                      >
                        <div>
                          <div className="font-medium text-[var(--text-primary)]">{ds.name}</div>
                          <div className="font-mono-tech mt-0.5 text-[11px] text-[var(--text-muted)]">
                            {ds.dataset_id} · {ds.width_px}×{ds.height_px} px · {ds.gsd_m_per_px ?? "unknown"} m/px
                          </div>
                        </div>
                        <span className="rounded-[3px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-0.5 text-[10px] text-[var(--text-secondary)]">
                          {ds.tier}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Step 2: Spatial Configuration */}
            {wizardStep === 1 && (
              <div className="space-y-4">
                <h2 className="font-display text-base font-semibold">Spatial & Coordinate Verification</h2>
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  <StatTile label="Ingest Tier" value={datasetMeta.data?.tier ?? "—"} />
                  <StatTile
                    label="Coordinate Mode"
                    value={datasetMeta.data?.coordinate_system_mode ?? "—"}
                    mono
                  />
                  <StatTile
                    label="Native GSD"
                    value={datasetMeta.data?.gsd_m_per_px ? `${datasetMeta.data.gsd_m_per_px} m/px` : "Unavailable"}
                    mono
                  />
                  <StatTile label="DEM Support" value={datasetMeta.data?.has_dem ? "Available" : "Absent"} />
                </div>
                {datasetMeta.data?.coordinate_system_mode === "image_local" && (
                  <div className="flex items-center gap-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-well)] px-3 py-2 text-xs text-[var(--text-secondary)]">
                    <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-amber-400" aria-hidden="true" />
                    <span>
                      <strong className="text-[var(--text-primary)]">Tier B image-local:</strong> Regional 2D analysis
                      is active; global globe projection and DEM terrain require lunar CRS control.
                    </span>
                  </div>
                )}
                <div className="flex justify-between pt-2">
                  <Button variant="ghost" onClick={() => setWizardStep(0)}>
                    <ArrowLeft className="h-3.5 w-3.5" />
                    Back
                  </Button>
                  <Button variant="primary" onClick={() => setWizardStep(2)}>
                    Configure AI Model
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </div>
            )}

            {/* Step 3: AI Configuration */}
            {wizardStep === 2 && (
              <div className="space-y-5">
                <div>
                  <h2 className="font-display text-base font-semibold">Model Checkpoint & Inference Profile</h2>
                  <p className="mt-1 text-xs text-[var(--text-secondary)]">
                    Active checkpoint: <span className="font-mono-tech">{activeModel?.model_id ?? selectedModelId}</span> ({activeModel?.g1_status ?? "G1 NOT_PASSED"}).
                  </p>
                </div>
                <div className="grid gap-4 md:grid-cols-3">
                  {profileCards.map((p) => {
                    const selected = selectedInferenceProfile === p.id;
                    return (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => setModelAndProfile(selectedModelId, p.id, selectedExecutionMode)}
                        className={`rounded-md border p-4 text-left transition-colors ${
                          selected
                            ? "border-[var(--accent-primary)] bg-[var(--accent-primary)]/10"
                            : "border-[var(--border-subtle)] bg-[var(--bg-well)] hover:border-[var(--border-strong)]"
                        }`}
                      >
                        <div className="font-display text-sm font-semibold text-[var(--text-primary)]">{p.title}</div>
                        <div className="font-mono-tech mt-0.5 text-[11px] text-[var(--accent-primary)]">{p.method}</div>
                        <p className="mt-2 text-xs leading-relaxed text-[var(--text-secondary)]">{p.desc}</p>
                      </button>
                    );
                  })}
                </div>
                <div className="flex flex-wrap items-center justify-between gap-4 border-t border-[var(--border-subtle)] pt-4">
                  <label className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
                    <input
                      type="checkbox"
                      checked={reuseCached}
                      onChange={(e) => setReuseCached(e.target.checked)}
                    />
                    Reuse verified cached detections when dataset + profile match
                  </label>
                  <div className="flex gap-2">
                    <Button variant="ghost" onClick={() => setWizardStep(1)}>
                      <ArrowLeft className="h-3.5 w-3.5" />
                      Back
                    </Button>
                    <Button variant="primary" onClick={() => setWizardStep(3)}>
                      Review Configuration
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                </div>
              </div>
            )}

            {/* Step 4: Review Configuration */}
            {wizardStep === 3 && (
              <div className="space-y-4">
                <h2 className="font-display text-base font-semibold">Review Analysis Configuration</h2>
                <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-well)] p-4">
                  <MetricRow label="Target Dataset" value={`${datasetMeta.data?.name ?? effectiveDatasetId} (${effectiveDatasetId})`} />
                  <MetricRow label="Model Checkpoint" value={selectedModelId} />
                  <MetricRow label="Inference Profile" value={selectedInferenceProfile} />
                  <MetricRow label="Scientific Mode" value={selectedExecutionMode} />
                  <MetricRow label="Reuse Cached Detections" value={reuseCached ? "Enabled" : "Fresh Inference"} />
                  <MetricRow label="Gate Status" value="G1 NOT_PASSED (Provisional Research Screening)" muted />
                </div>
                {startAnalysis.error instanceof Error && (
                  <ErrorBanner title="Analysis Submission Failed" detail={startAnalysis.error.message} />
                )}
                <div className="flex justify-between pt-2">
                  <Button variant="ghost" onClick={() => setWizardStep(2)}>
                    <ArrowLeft className="h-3.5 w-3.5" />
                    Back
                  </Button>
                  <Button
                    variant="primary"
                    disabled={startAnalysis.isPending}
                    onClick={handleLaunchAnalysis}
                  >
                    <Play className="h-3.5 w-3.5" />
                    {startAnalysis.isPending ? "Submitting Job..." : "Start Analysis"}
                  </Button>
                </div>
              </div>
            )}

            {/* Step 5: Processing Experience */}
            {wizardStep === 4 && (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="font-display text-base font-semibold">Scientific Worker Execution</h2>
                  <span className="font-mono-tech text-xs text-[var(--accent-primary)]">
                    {activeJobId ?? "No active job"}
                  </span>
                </div>
                {jobStatus.data ? (
                  <>
                    <div className="flex items-center justify-between text-xs">
                      <span className="inline-flex items-center gap-2 font-medium">
                        {!isJobTerminal && <Loader2 className="h-3.5 w-3.5 animate-spin text-[var(--accent-primary)]" />}
                        Phase: <span className="font-mono-tech">{jobStatus.data.phase ?? jobStatus.data.status}</span>
                      </span>
                      <span className="font-mono-tech">{Math.round((jobStatus.data.progress_fraction ?? 0) * 100)}%</span>
                    </div>
                    <div className="h-[3px] w-full overflow-hidden rounded-full bg-[var(--bg-elevated)]">
                      <div
                        className={`h-full transition-all duration-300 ${
                          !isJobTerminal ? "lunaris-progress-live" : "bg-[var(--accent-primary)]"
                        }`}
                        style={{ width: `${Math.min(100, Math.max(0, (jobStatus.data.progress_fraction ?? 0) * 100))}%` }}
                      />
                    </div>
                    <div className="max-h-48 overflow-y-auto rounded-md border border-[var(--border-subtle)] bg-[var(--bg-well)] p-3 font-mono-tech text-[11px] leading-relaxed text-[var(--text-secondary)]">
                      {(jobEvents.data ?? []).map((ev, idx) => (
                        <div key={idx}>
                          [{ev.status}] {ev.message}
                        </div>
                      ))}
                    </div>
                    <div className="flex gap-2">
                      {!isJobTerminal && activeJobId && (
                        <Button variant="danger" onClick={() => cancelJob.mutate(activeJobId)}>
                          <XOctagon className="h-3.5 w-3.5" />
                          Cancel Job
                        </Button>
                      )}
                      {isJobTerminal && (
                        <Button variant="primary" onClick={() => setWizardStep(5)}>
                          View Results →
                        </Button>
                      )}
                    </div>
                  </>
                ) : (
                  <EmptyState
                    title="No active processing job"
                    description="Submit an analysis in Step 4 or switch to History to inspect completed sessions."
                  />
                )}
              </div>
            )}

            {/* Step 6: Results */}
            {wizardStep === 5 && (
              <div className="space-y-4">
                <div className="flex items-center gap-2 text-[var(--status-green-text)]">
                  <CheckCircle2 className="h-5 w-5" />
                  <h2 className="font-display text-base font-semibold text-[var(--text-primary)]">
                    Analysis Complete — {effectiveAnalysisId}
                  </h2>
                </div>
                <div className="grid gap-4 sm:grid-cols-3">
                  <StatTile label="Mapped Candidates" value={totalUnfiltered} mono tone="cyan" />
                  <StatTile label="Resolution" value={datasetMeta.data?.gsd_m_per_px ? `${datasetMeta.data.gsd_m_per_px} m/px` : "—"} mono />
                  <StatTile label="Active Revision" value={analysisDetail.data?.active_revision_id ?? "rev_0000"} mono />
                </div>
                {effectiveAnalysisId && orthoLayer && (
                  <div className="overflow-hidden rounded-md border border-[var(--border-subtle)] bg-[var(--bg-well)] p-3">
                    <div className="mb-2 flex items-center justify-between text-xs text-[var(--text-secondary)]">
                      <span>Analyzed Observation Preview ({datasetMeta.data?.name ?? effectiveDatasetId})</span>
                      <span className="font-mono-tech text-[11px]">{orthoLayer.width_px}×{orthoLayer.height_px} px</span>
                    </div>
                    <img
                      key={`${effectiveAnalysisId}:${orthoLayer.artifact_version}`}
                      src={lunarisApi.buildLayerPreviewUrl(effectiveAnalysisId, "orthomosaic", {
                        version: orthoLayer.artifact_version,
                        maxDim: 640,
                      })}
                      alt={`Analyzed lunar observation for ${effectiveDatasetId}`}
                      className="max-h-72 w-full rounded-lg object-contain"
                    />
                  </div>
                )}
                <div className="flex flex-wrap gap-2 pt-2">
                  <Button
                    variant="primary"
                    onClick={() => {
                      setRenderView("regional2d");
                      router.push("/explorer");
                    }}
                  >
                    <Globe className="h-3.5 w-3.5" />
                    Open in Explorer
                  </Button>
                  <Button variant="secondary" onClick={() => setTab("catalogue")}>
                    <Table2 className="h-3.5 w-3.5" />
                    View Boulder Catalogue
                  </Button>
                  <Link href="/hazards">
                    <Button variant="secondary">
                      <ShieldAlert className="h-3.5 w-3.5" />
                      Open Hazard Intelligence
                    </Button>
                  </Link>
                  <Link href="/reports">
                    <Button variant="ghost">Export Results →</Button>
                  </Link>
                </div>
              </div>
            )}
          </div>
        )}

        {/* TAB 2: PROFESSIONAL BOULDER CATALOGUE */}
        {tab === "catalogue" && (
          <div className="space-y-4">
            {isLoadingAnalyses || spatial.isLoading ? (
              <div className="space-y-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
                <div className="text-xs font-medium text-[var(--text-secondary)]">
                  Loading authoritative boulder catalogue...
                </div>
                <div className="h-10 animate-pulse rounded bg-[var(--bg-elevated)]" />
                <div className="h-10 animate-pulse rounded bg-[var(--bg-elevated)]" />
                <div className="h-10 animate-pulse rounded bg-[var(--bg-elevated)]" />
              </div>
            ) : spatial.error ? (
              <ErrorBanner
                title="Catalogue Request Error"
                detail={
                  spatial.error instanceof Error ? spatial.error.message : "Failed to load boulder catalogue."
                }
                onRetry={() => void spatial.refetch()}
              />
            ) : boulders.length === 0 ? (
              <EmptyState
                title={
                  totalUnfiltered > 0
                    ? "No candidates match current display filters"
                    : "Zero boulder detections in this session"
                }
                description={
                  totalUnfiltered > 0
                    ? `${totalUnfiltered} candidates exist in the session, but current confidence/diameter filters exclude all rows.`
                    : "This analysis returned zero detected boulder polygons."
                }
                action={
                  <Button variant="secondary" onClick={() => setTab("wizard")}>
                    Open Analysis Wizard
                  </Button>
                }
              />
            ) : (
              <div className="space-y-3">
                {selectedBoulderId && (
                  <div className="flex items-center justify-between rounded-md border border-[var(--accent-primary)]/40 bg-[var(--accent-primary)]/10 px-4 py-2 text-xs">
                    <span>
                      Selected candidate: <strong className="font-mono-tech">{selectedBoulderId}</strong>
                    </span>
                    <Button size="xs" variant="primary" onClick={() => openBoulderInExplorer(selectedBoulderId)}>
                      <Compass className="h-3.5 w-3.5" />
                      Locate in Lunar Explorer
                    </Button>
                  </div>
                )}
                <BoulderCatalogueTable
                  boulders={boulders}
                  selectedBoulderId={selectedBoulderId}
                  hoveredBoulderId={hoveredBoulderId}
                  onSelectBoulder={selectBoulder}
                  onHoverBoulder={setHoveredBoulder}
                  onStartReview={(bid) => {
                    selectBoulder(bid);
                  }}
                />
              </div>
            )}
          </div>
        )}

        {/* TAB 3: ANALYSIS HISTORY */}
        {tab === "history" && (
          <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <h2 className="font-display text-sm font-semibold text-[var(--text-primary)]">
              Persisted Analysis Sessions
            </h2>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">
              Selecting a session switches active context across Explorer, Hazard Intelligence, and Mission Planner without rerunning AI inference.
            </p>
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[var(--border-strong)] text-[11px] uppercase text-[var(--text-secondary)]">
                    <th className="py-2 pr-4">Session ID</th>
                    <th className="py-2 pr-4">Dataset</th>
                    <th className="py-2 pr-4">Model</th>
                    <th className="py-2 pr-4">Profile</th>
                    <th className="py-2 pr-4">Revision</th>
                    <th className="py-2 pr-4">State</th>
                    <th className="py-2 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {analyses.map((a) => {
                    const selected = a.analysis_id === effectiveAnalysisId;
                    return (
                      <tr
                        key={a.analysis_id}
                        className={`border-b border-[var(--border-subtle)]/60 ${
                          selected ? "bg-[var(--accent-primary)]/10" : "hover:bg-[var(--bg-elevated)]/50"
                        }`}
                      >
                        <td className="font-mono-tech py-2.5 pr-4 font-medium text-[var(--accent-primary)]">
                          {a.analysis_id}
                        </td>
                        <td className="py-2.5 pr-4">{a.dataset_id}</td>
                        <td className="font-mono-tech py-2.5 pr-4 text-[11px]">{a.model_id}</td>
                        <td className="py-2.5 pr-4">{a.inference_profile}</td>
                        <td className="font-mono-tech py-2.5 pr-4">{a.active_revision_id}</td>
                        <td className="py-2.5 pr-4">{a.execution_state}</td>
                        <td className="py-2.5 text-right">
                          <div className="inline-flex gap-1.5">
                            <Button
                              size="xs"
                              variant={selected ? "primary" : "secondary"}
                              onClick={() => {
                                setActiveAnalysisId(a.analysis_id);
                                if (a.dataset_id) setActiveDatasetId(a.dataset_id);
                                setRenderView("regional2d");
                                router.push("/explorer");
                              }}
                            >
                              Explorer
                            </Button>
                            <Button
                              size="xs"
                              variant="ghost"
                              onClick={() => {
                                setActiveAnalysisId(a.analysis_id);
                                if (a.dataset_id) setActiveDatasetId(a.dataset_id);
                                router.push("/hazards");
                              }}
                            >
                              Hazards
                            </Button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}

export default function AnalysisStudioPage() {
  return (
    <Suspense fallback={<div className="p-8 text-xs text-[var(--text-secondary)]">Loading Analysis Studio...</div>}>
      <AnalysisStudioInner />
    </Suspense>
  );
}
