"use client";

import { useEffect } from "react";
import { useAnalysesQuery } from "@/hooks/useLunarisQueries";
import { useWorkspaceStore } from "@/stores/workspaceStore";

/** Resolves the active analysis & dataset consistently across all App Router pages. */
export function useActiveSession() {
  const { activeDatasetId, activeAnalysisId, setActiveDatasetId, setActiveAnalysisId } = useWorkspaceStore();
  const analyses = useAnalysesQuery();

  const resolvedById = activeAnalysisId
    ? analyses.data?.find((a) => a.analysis_id === activeAnalysisId) ?? null
    : null;

  // When activeAnalysisId is explicitly cleared (e.g. new dataset upload/selection),
  // match only an analysis belonging to activeDatasetId rather than snapping back to analyses[0].
  const resolvedAnalysis =
    resolvedById ??
    (activeDatasetId
      ? analyses.data?.find((a) => a.dataset_id === activeDatasetId) ?? null
      : analyses.data?.[0] ?? null);

  useEffect(() => {
    if (!activeAnalysisId && resolvedAnalysis) {
      setActiveAnalysisId(resolvedAnalysis.analysis_id);
      if (resolvedAnalysis.dataset_id && resolvedAnalysis.dataset_id !== activeDatasetId) {
        setActiveDatasetId(resolvedAnalysis.dataset_id);
      }
    }
  }, [activeAnalysisId, activeDatasetId, resolvedAnalysis, setActiveAnalysisId, setActiveDatasetId]);

  const effectiveAnalysisId = activeAnalysisId ?? resolvedAnalysis?.analysis_id ?? null;
  const effectiveDatasetId = resolvedAnalysis?.dataset_id ?? activeDatasetId;

  return {
    analyses: analyses.data ?? [],
    isLoadingAnalyses: analyses.isLoading,
    activeAnalysis: resolvedAnalysis,
    effectiveAnalysisId,
    effectiveDatasetId,
  };
}
