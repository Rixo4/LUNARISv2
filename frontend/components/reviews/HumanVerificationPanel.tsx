"use client";

import React, { useState } from "react";
import {
  Check,
  Edit3,
  HelpCircle,
  History,
  PenTool,
  Plus,
  Redo2,
  RotateCcw,
  ShieldAlert,
  Undo2,
  X,
} from "lucide-react";
import { AvailabilityBadge, Button, ErrorBanner, PanelCard, SectionHeader } from "@/components/ui/Primitives";
import type { PolygonDraftState } from "@/stores/workspaceStore";
import type { ReviewActionLiteral, RevisionSummaryResponse, SpatialBoulderFeature } from "@/types/lunaris";

export function HumanVerificationPanel({
  analysisId,
  activeRevisionId,
  isDemonstration,
  selectedBoulderId,
  boulderFeatures,
  revisions,
  polygonDraft,
  isSubmitting,
  isRestoring,
  submitError,
  onStartPolygonDraft,
  onUndoPolygon,
  onRedoPolygon,
  onCancelDraft,
  onSubmitReview,
  onRestoreRevision,
  onRefreshRevisions,
  extractSelectedPolygonPx,
}: {
  analysisId: string | null;
  activeRevisionId: string;
  isDemonstration: boolean;
  selectedBoulderId: string | null;
  boulderFeatures: SpatialBoulderFeature[];
  revisions: RevisionSummaryResponse[];
  polygonDraft: PolygonDraftState;
  isSubmitting: boolean;
  isRestoring: boolean;
  submitError?: string | null;
  onStartPolygonDraft: (params: {
    mode: "draw_new" | "edit_selected";
    actionKind: "add_missed_boulder" | "edit_polygon" | "mark_unusable_area";
    targetBoulderId?: string | null;
    initialPoints?: Array<[number, number]>;
  }) => void;
  onUndoPolygon: () => void;
  onRedoPolygon: () => void;
  onCancelDraft: () => void;
  onSubmitReview: (params: {
    action: ReviewActionLiteral;
    targetBoulderId?: string | null;
    polygonPx?: Array<[number, number]> | null;
    reason: string;
    notes: string;
    isDemoOnly: boolean;
  }) => void;
  onRestoreRevision: (targetRevId: string, isDemoOnly: boolean) => void;
  onRefreshRevisions: () => void;
  extractSelectedPolygonPx: (feat: SpatialBoulderFeature) => Array<[number, number]>;
}) {
  const [reason, setReason] = useState("Independent reviewer visual adjudication");
  const [notes, setNotes] = useState("");
  const [isDemoOnly, setIsDemoOnly] = useState(isDemonstration);

  const selectedFeat = boulderFeatures.find((f) => f.properties.boulder_id === selectedBoulderId) ?? null;

  const submitQuickAction = (action: ReviewActionLiteral) => {
    if (!analysisId) return;
    if ((action === "accept_detection" || action === "reject_false_positive" || action === "mark_uncertain") && !selectedBoulderId) {
      return;
    }
    onSubmitReview({
      action,
      targetBoulderId: selectedBoulderId,
      polygonPx: null,
      reason: reason.trim() || `Manual ${action}`,
      notes: notes.trim(),
      isDemoOnly,
    });
  };

  const submitDraftPolygon = () => {
    if (!analysisId || polygonDraft.pointsPx.length < 3 || polygonDraft.pointsPx.length > 512) return;
    onSubmitReview({
      action: polygonDraft.actionKind,
      targetBoulderId: polygonDraft.actionKind === "edit_polygon" ? polygonDraft.targetBoulderId : null,
      polygonPx: polygonDraft.pointsPx,
      reason: reason.trim() || `Polygon ${polygonDraft.actionKind}`,
      notes: notes.trim(),
      isDemoOnly,
    });
    onCancelDraft();
  };

  return (
    <div className="flex flex-col gap-3">
      {/* Quick Candidate Adjudication & Polygon Editor */}
      <PanelCard>
        <SectionHeader
          title="Human Verification & Polygon Editor"
          subtitle={`Parent Rev: ${activeRevisionId} • AI Baseline Immutable`}
          action={<Edit3 className="h-4 w-4 text-[var(--accent-primary)]" />}
        />

        <div className="space-y-2.5 p-3 text-xs">
          <div className="rounded border border-[#e9c46a]/40 bg-[#e9c46a]/10 p-2 text-[10px] text-[var(--status-amber-text)]">
            <ShieldAlert className="mr-1 inline h-3 w-3" />
            Human verification produces a new audited revision and never overwrites{" "}
            <span className="font-mono-tech">rev_0000_ai_baseline</span> or automatically establishes ground truth.
          </div>

          <label className="flex items-center gap-2 text-[11px] text-[var(--text-secondary)]">
            <input
              type="checkbox"
              checked={isDemoOnly}
              onChange={(e) => setIsDemoOnly(e.target.checked)}
            />
            <span>Label revision as demonstration-only</span>
          </label>

          <label className="flex flex-col gap-1 text-[11px]">
            <span className="text-[var(--text-secondary)]">Adjudication Reason</span>
            <input
              type="text"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2 py-1 text-xs"
            />
          </label>

          <label className="flex flex-col gap-1 text-[11px]">
            <span className="text-[var(--text-secondary)]">Reviewer Notes (Optional)</span>
            <textarea
              rows={2}
              placeholder="Edge shadow ambiguity, crater wall boulder..."
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2 py-1 text-xs"
            />
          </label>

          {/* Selected Boulder Actions */}
          <div className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-2">
            <div className="mb-1.5 flex items-center justify-between font-mono-tech text-[10px]">
              <span className="text-[var(--text-secondary)]">Selected Candidate:</span>
              <span className="font-semibold text-[var(--text-primary)]">
                {selectedBoulderId ?? "None selected"}
              </span>
            </div>
            <div className="grid grid-cols-3 gap-1.5">
              <Button
                size="xs"
                variant="secondary"
                disabled={!selectedBoulderId || isSubmitting}
                onClick={() => submitQuickAction("accept_detection")}
              >
                <Check className="h-3 w-3 text-[var(--status-green-text)]" />
                Accept
              </Button>
              <Button
                size="xs"
                variant="secondary"
                disabled={!selectedBoulderId || isSubmitting}
                onClick={() => submitQuickAction("mark_uncertain")}
              >
                <HelpCircle className="h-3 w-3 text-[var(--status-amber-text)]" />
                Uncertain
              </Button>
              <Button
                size="xs"
                variant="danger"
                disabled={!selectedBoulderId || isSubmitting}
                onClick={() => submitQuickAction("reject_false_positive")}
              >
                <X className="h-3 w-3" />
                Reject
              </Button>
            </div>
          </div>

          {/* Interactive Vertex-Bounded Polygon Tools */}
          <div className="space-y-2 rounded-[4px] border border-[var(--border-subtle)] p-2">
            <div className="flex items-center justify-between text-[11px]">
              <span className="font-semibold text-[var(--text-primary)]">Polygon Geometry Editor</span>
              <span className="font-mono-tech text-[10px] text-[var(--text-secondary)]">
                {polygonDraft.pointsPx.length} / 512 vertices
              </span>
            </div>

            {polygonDraft.mode === "idle" ? (
              <div className="grid grid-cols-2 gap-1.5">
                <Button
                  size="xs"
                  variant="secondary"
                  disabled={!analysisId || isSubmitting}
                  onClick={() =>
                    onStartPolygonDraft({
                      mode: "draw_new",
                      actionKind: "add_missed_boulder",
                      initialPoints: [],
                    })
                  }
                >
                  <Plus className="h-3 w-3 text-[var(--accent-primary)]" />
                  Draw Missed Boulder
                </Button>
                <Button
                  size="xs"
                  variant="secondary"
                  disabled={!selectedFeat || isSubmitting}
                  onClick={() => {
                    if (!selectedFeat) return;
                    onStartPolygonDraft({
                      mode: "edit_selected",
                      actionKind: "edit_polygon",
                      targetBoulderId: selectedFeat.properties.boulder_id,
                      initialPoints: extractSelectedPolygonPx(selectedFeat),
                    });
                  }}
                >
                  <PenTool className="h-3 w-3 text-[var(--accent-secondary)]" />
                  Edit Selected Ring
                </Button>
              </div>
            ) : (
              <div className="space-y-2">
                <p className="font-mono-tech text-[10px] text-[var(--accent-primary)]">
                  {polygonDraft.mode === "draw_new"
                    ? "Click on the 2D Regional Canvas to place >= 3 vertices."
                    : `Drag cyan/purple vertices on 2D Canvas for ${polygonDraft.targetBoulderId}.`}
                </p>
                <div className="flex flex-wrap gap-1.5">
                  <Button
                    size="xs"
                    variant="secondary"
                    disabled={polygonDraft.undoStack.length === 0}
                    onClick={onUndoPolygon}
                    title="Undo vertex edit (Ctrl+Z)"
                  >
                    <Undo2 className="h-3 w-3" />
                    Undo
                  </Button>
                  <Button
                    size="xs"
                    variant="secondary"
                    disabled={polygonDraft.redoStack.length === 0}
                    onClick={onRedoPolygon}
                    title="Redo vertex edit (Ctrl+Shift+Z)"
                  >
                    <Redo2 className="h-3 w-3" />
                    Redo
                  </Button>
                  <Button size="xs" variant="ghost" onClick={onCancelDraft}>
                    Cancel Draft
                  </Button>
                  <Button
                    size="xs"
                    variant="primary"
                    disabled={polygonDraft.pointsPx.length < 3 || isSubmitting}
                    onClick={submitDraftPolygon}
                  >
                    {isSubmitting ? "Submitting..." : "Submit Polygon Revision"}
                  </Button>
                </div>
              </div>
            )}
          </div>

          {submitError && (
            <ErrorBanner
              title="Review Revision Failed"
              detail={submitError}
              onRetry={onRefreshRevisions}
            />
          )}
        </div>
      </PanelCard>

      {/* Audited Revision History & Baseline Restore */}
      <PanelCard>
        <SectionHeader
          title={`Revision Timeline (${revisions.length})`}
          subtitle="Optimistic concurrency protected (expected_parent_revision_id)"
          action={<History className="h-4 w-4 text-[var(--accent-secondary)]" />}
        />
        <div className="max-h-64 divide-y divide-[var(--border-subtle)]/50 overflow-y-auto text-[11px]">
          {revisions.length === 0 ? (
            <div className="p-3 text-[var(--text-secondary)]">No revisions recorded yet.</div>
          ) : (
            revisions.map((rev) => {
              const isActive = rev.revision_id === activeRevisionId;
              return (
                <div key={rev.revision_id} className="space-y-1.5 p-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono-tech font-semibold text-[var(--text-primary)]">
                      #{rev.revision_number} • {rev.revision_id}
                    </span>
                    {isActive ? (
                      <AvailabilityBadge status="AVAILABLE" />
                    ) : (
                      <Button
                        size="xs"
                        variant="secondary"
                        disabled={isRestoring}
                        onClick={() => onRestoreRevision(rev.revision_id, isDemoOnly)}
                      >
                        <RotateCcw className="h-3 w-3" />
                        Restore
                      </Button>
                    )}
                  </div>
                  <p className="text-[var(--text-secondary)]">{rev.summary_reason}</p>
                  <div className="flex flex-wrap gap-2 font-mono-tech text-[10px] text-[var(--text-secondary)]">
                    <span>Boulders: {rev.active_boulder_count}</span>
                    <span>Acc: {rev.accepted_count}</span>
                    <span>Rej: {rev.rejected_count}</span>
                    <span>Edit: {rev.edited_count}</span>
                    <span>Add: {rev.human_added_count}</span>
                    {rev.is_demonstration_only && <span className="text-[var(--status-amber-text)]">DEMO-ONLY</span>}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </PanelCard>
    </div>
  );
}
