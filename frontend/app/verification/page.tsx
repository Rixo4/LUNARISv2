"use client";

import React, { useMemo, useState } from "react";
import { AlertTriangle, Maximize2, PenTool, Redo2, Undo2, X } from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import { HumanVerificationPanel } from "@/components/reviews/HumanVerificationPanel";
import { EmptyState, StatTile } from "@/components/ui/Primitives";
import Regional2DCanvas, { resolveFeaturePixelGeometry } from "@/components/viewer/Regional2DCanvas";
import { useActiveSession } from "@/hooks/useActiveSession";
import {
  useAnalysisDetailQuery,
  useBoulderSpatialQuery,
  useLayersQuery,
  useRestoreRevisionMutation,
  useRevisionsQuery,
  useSubmitReviewMutation,
} from "@/hooks/useLunarisQueries";
import { useWorkspaceStore } from "@/stores/workspaceStore";

type QueueFilter = "all" | "uncertain" | "verified" | "flagged";

export default function VerificationStudioPage() {
  const { effectiveAnalysisId, activeAnalysis } = useActiveSession();
  const isCompleted =
    activeAnalysis?.execution_state === "COMPLETED" ||
    activeAnalysis?.execution_state === "COMPLETED_WITH_LIMITATIONS";

  const {
    boulderFilters,
    selectedBoulderId,
    selectBoulder,
    hoveredBoulderId,
    polygonDraft,
    startPolygonDraft,
    setPolygonPoints,
    setSelectedVertexIndex,
    undoPolygonEdit,
    redoPolygonEdit,
    cancelPolygonDraft,
  } = useWorkspaceStore();

  const detail = useAnalysisDetailQuery(effectiveAnalysisId);
  const layers = useLayersQuery(isCompleted ? effectiveAnalysisId : null);
  const spatial = useBoulderSpatialQuery(isCompleted ? effectiveAnalysisId : null, boulderFilters);
  const revisions = useRevisionsQuery(effectiveAnalysisId);
  const submitReview = useSubmitReviewMutation(effectiveAnalysisId);
  const restoreRevision = useRestoreRevisionMutation(effectiveAnalysisId);

  const [queueFilter, setQueueFilter] = useState<QueueFilter>("all");
  const [cameraCommand, setCameraCommand] = useState<{ kind: string; seq: number } | null>(null);

  const activeRevisionId =
    detail.data?.active_revision_id ?? activeAnalysis?.active_revision_id ?? "rev_0000_ai_baseline";

  const features = useMemo(() => spatial.data?.features ?? [], [spatial.data]);
  const orthoLayer = useMemo(
    () => (layers.data?.layers ?? []).find((l) => l.layer_id === "orthomosaic") ?? null,
    [layers.data]
  );

  const filteredQueue = useMemo(() => {
    return features.filter((f) => {
      const status = String(f.properties.review_status ?? "UNREVIEWED").toUpperCase();
      const conf = Number(f.properties.confidence_calibrated ?? f.properties.confidence_raw ?? 1);
      if (queueFilter === "uncertain") return conf < 0.65 || status === "UNCERTAIN";
      if (queueFilter === "verified") return status === "APPROVED" || status === "VERIFIED" || status === "MODIFIED";
      if (queueFilter === "flagged") return status === "REJECTED" || status === "DISPUTED" || status === "FLAGGED";
      return true;
    });
  }, [features, queueFilter]);

  const enabledLayers = useMemo(() => ({ orthomosaic: true, boulder_overlay: true }), []);
  const layerOpacities = useMemo(() => ({ orthomosaic: 1, boulder_overlay: 0.75 }), []);
  const isDraftActive = polygonDraft.mode !== "idle";

  return (
    <AppShell
      title="Verification Studio"
      subtitle="Human Adjudication, Polygon Editing & Immutable Revisions"
    >
      <div className="mx-auto max-w-[1440px] space-y-4">
        {/* Summary KPI Strip */}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <StatTile
            label="Mapped Candidates"
            value={features.length}
            mono
            tone="cyan"
            hint="Active analysis catalogue"
          />
          <StatTile
            label="Active Revision"
            value={activeRevisionId}
            mono
            hint={`Hazard v${detail.data?.hazard_version ?? activeAnalysis?.hazard_version ?? 0}`}
          />
          <StatTile
            label="Revision History"
            value={revisions.data?.length ?? 0}
            mono
            hint="Immutable audit chain"
          />
          <StatTile
            label="Draft State"
            value={isDraftActive ? `${polygonDraft.pointsPx.length} pts` : "Clean"}
            tone={isDraftActive ? "amber" : "green"}
            hint={isDraftActive ? "Unsaved polygon draft" : "No pending geometry edits"}
          />
        </div>

        {isDraftActive && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-amber-500/35 bg-amber-500/10 px-3.5 py-2 text-xs text-[var(--status-amber-text)]">
            <span className="inline-flex items-center gap-1.5 font-medium">
              <AlertTriangle className="h-3.5 w-3.5" />
              Unsaved polygon draft active ({polygonDraft.mode} · {polygonDraft.pointsPx.length} vertices). Submit or cancel before switching revisions.
            </span>
            <button
              type="button"
              onClick={cancelPolygonDraft}
              className="rounded-[3px] border border-amber-500/40 px-2 py-0.5 text-[11px] hover:bg-amber-500/15"
            >
              Discard Draft
            </button>
          </div>
        )}

        {/* Main Studio Split: Large Interactive Polygon Canvas + Queue/Inspector */}
        <div className="grid gap-4 lg:grid-cols-12">
          {/* Left: Large 2D Polygon Editing Canvas */}
          <div className="lg:col-span-7 xl:col-span-8">
            <div className="relative h-[460px] overflow-hidden rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] lg:h-[680px]">
              {/* Compact Editing Toolbar */}
              <div className="pointer-events-none absolute inset-x-3 top-3 z-20 flex flex-wrap items-center justify-between gap-2">
                <div className="glass-hud pointer-events-auto inline-flex items-center gap-1 rounded-md p-1">
                  <button
                    type="button"
                    onClick={() =>
                      startPolygonDraft({ mode: "draw_new", actionKind: "add_missed_boulder" })
                    }
                    className={`inline-flex items-center gap-1 rounded-[3px] px-2 py-1 text-[11px] font-medium transition-colors ${
                      polygonDraft.mode === "draw_new"
                        ? "bg-[var(--accent-primary)]/15 text-[var(--accent-primary)] font-semibold"
                        : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    }`}
                    title="Draw new boulder polygon"
                  >
                    <PenTool className="h-3 w-3" />
                    Draw
                  </button>
                  <button
                    type="button"
                    onClick={undoPolygonEdit}
                    disabled={polygonDraft.undoStack.length === 0}
                    className="inline-flex items-center gap-1 rounded-[3px] px-2 py-1 text-[11px] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] disabled:opacity-40"
                    title="Undo vertex edit"
                  >
                    <Undo2 className="h-3 w-3" />
                    Undo
                  </button>
                  <button
                    type="button"
                    onClick={redoPolygonEdit}
                    disabled={polygonDraft.redoStack.length === 0}
                    className="inline-flex items-center gap-1 rounded-[3px] px-2 py-1 text-[11px] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] disabled:opacity-40"
                    title="Redo vertex edit"
                  >
                    <Redo2 className="h-3 w-3" />
                    Redo
                  </button>
                  {isDraftActive && (
                    <button
                      type="button"
                      onClick={cancelPolygonDraft}
                      className="inline-flex items-center gap-1 rounded-[3px] px-2 py-1 text-[11px] text-[var(--status-red-text)] hover:bg-red-500/10"
                    >
                      <X className="h-3 w-3" />
                      Cancel
                    </button>
                  )}
                </div>

                <button
                  type="button"
                  onClick={() => setCameraCommand({ kind: "fit", seq: Date.now() })}
                  className="glass-hud pointer-events-auto inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-[11px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                >
                  <Maximize2 className="h-3 w-3" />
                  Fit
                </button>
              </div>

              {isCompleted && effectiveAnalysisId ? (
                <Regional2DCanvas
                  analysisId={effectiveAnalysisId}
                  layers={layers.data?.layers ?? []}
                  enabledLayers={enabledLayers}
                  layerOpacities={layerOpacities}
                  boulders={features}
                  selectedBoulderId={selectedBoulderId}
                  hoveredBoulderId={hoveredBoulderId}
                  showPolygons={true}
                  showCentroids={false}
                  activeInspectLayerId="orthomosaic"
                  cameraCommand={cameraCommand}
                  polygonDraft={polygonDraft}
                  onSetPolygonPoints={setPolygonPoints}
                  onSelectVertex={setSelectedVertexIndex}
                  onSelectBoulder={selectBoulder}
                  onSelectCell={() => {}}
                />
              ) : (
                <div className="flex h-full items-center justify-center p-6">
                  <EmptyState
                    title="Completed Analysis Required"
                    description="Select a completed analysis session before adjudicating or editing boulder polygons."
                  />
                </div>
              )}
            </div>
          </div>

          {/* Right: Adjudication Queue + HumanVerificationPanel */}
          <div className="space-y-4 lg:col-span-5 xl:col-span-4">
            <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3.5 space-y-2.5">
              <div className="flex items-center justify-between">
                <h2 className="font-display text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                  Adjudication Queue ({filteredQueue.length})
                </h2>
                <div className="flex gap-1">
                  {(["all", "uncertain", "verified", "flagged"] as const).map((qf) => (
                    <button
                      key={qf}
                      type="button"
                      onClick={() => setQueueFilter(qf)}
                      className={`rounded-[3px] px-2 py-0.5 text-[10px] font-medium capitalize ${
                        queueFilter === qf
                          ? "bg-[var(--accent-primary)]/15 text-[var(--accent-primary)]"
                          : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                      }`}
                    >
                      {qf}
                    </button>
                  ))}
                </div>
              </div>

              <div className="max-h-40 space-y-1 overflow-y-auto pr-1">
                {filteredQueue.slice(0, 60).map((f) => {
                  const active = selectedBoulderId === f.properties.boulder_id;
                  return (
                    <button
                      key={f.properties.boulder_id}
                      type="button"
                      onClick={() => selectBoulder(f.properties.boulder_id)}
                      className={`flex w-full items-center justify-between rounded-[3px] border px-2.5 py-1.5 text-left text-[11px] transition-colors ${
                        active
                          ? "border-[var(--accent-primary)]/60 border-l-2 border-l-[var(--accent-primary)] bg-[var(--accent-primary)]/10"
                          : "border-[var(--border-subtle)] bg-[var(--bg-well)] hover:border-[var(--border-strong)]"
                      }`}
                    >
                      <span className="truncate font-mono-tech text-[var(--text-primary)]">
                        {f.properties.boulder_id}
                      </span>
                      <span className="shrink-0 font-mono-tech text-[10px] text-[var(--text-secondary)]">
                        {f.properties.equivalent_diameter_m != null
                          ? `${Number(f.properties.equivalent_diameter_m).toFixed(2)}m`
                          : "—"}{" "}
                        · {Math.round(Number(f.properties.confidence_calibrated ?? f.properties.confidence_raw ?? 0) * 100)}%
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>

            <HumanVerificationPanel
              analysisId={effectiveAnalysisId}
              activeRevisionId={activeRevisionId}
              isDemonstration={Boolean(detail.data?.is_demonstration)}
              selectedBoulderId={selectedBoulderId}
              boulderFeatures={features}
              revisions={revisions.data ?? []}
              polygonDraft={polygonDraft}
              isSubmitting={submitReview.isPending}
              isRestoring={restoreRevision.isPending}
              submitError={submitReview.error instanceof Error ? submitReview.error.message : null}
              onStartPolygonDraft={startPolygonDraft}
              onUndoPolygon={undoPolygonEdit}
              onRedoPolygon={redoPolygonEdit}
              onCancelDraft={cancelPolygonDraft}
              onSubmitReview={(payload) =>
                submitReview.mutate({
                  expected_parent_revision_id: activeRevisionId,
                  is_demonstration_only: payload.isDemoOnly,
                  summary_reason: payload.reason,
                  actions: [
                    {
                      action: payload.action,
                      target_boulder_id: payload.targetBoulderId ?? undefined,
                      polygon_px: payload.polygonPx ?? undefined,
                      reason: payload.reason,
                      notes: payload.notes,
                    },
                  ],
                })
              }
              onRestoreRevision={(revId) =>
                restoreRevision.mutate({
                  revisionId: revId,
                  body: {
                    expected_parent_revision_id: activeRevisionId,
                    reason: "Restore baseline/previous revision from Verification Studio",
                  },
                })
              }
              onRefreshRevisions={() => revisions.refetch()}
              extractSelectedPolygonPx={(feat) => {
                const widthPx = orthoLayer?.width_px ?? 840;
                const heightPx = orthoLayer?.height_px ?? 840;
                return (
                  resolveFeaturePixelGeometry(
                    feat,
                    orthoLayer?.bounds_lonlat_deg ?? null,
                    widthPx,
                    heightPx
                  ).polyPx ?? []
                );
              }}
            />
          </div>
        </div>
      </div>
    </AppShell>
  );
}
