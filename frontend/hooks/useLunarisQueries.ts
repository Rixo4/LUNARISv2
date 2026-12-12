"use client";

import { useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { lunarisApi } from "@/lib/api/client";
import type {
  AnalysisCreateRequest,
  HazardConfigurationInput,
  HazardRecalculateResponse,
  LandingOptimizeRequestPayload,
  MissionComparisonRequestPayload,
  MissionRequirementsInput,
  MissionScenarioCreatePayload,
  ReviewSubmissionRequest,
  RevisionRestoreRequest,
  RoverRouteRequestPayload,
  SimulationRunRequestPayload,
} from "@/types/lunaris";

export function useHealthQuery() {
  return useQuery({
    queryKey: ["health"],
    queryFn: ({ signal }) => lunarisApi.getHealth({ signal }),
    refetchInterval: 20_000,
    retry: 0,
  });
}

export function useReadinessQuery() {
  return useQuery({
    queryKey: ["ready"],
    queryFn: ({ signal }) => lunarisApi.getReadiness(false, { signal }),
    refetchInterval: 25_000,
    retry: 0,
  });
}

export function useModelsQuery() {
  return useQuery({
    queryKey: ["models"],
    queryFn: ({ signal }) => lunarisApi.listModels({ signal }),
  });
}

export function useModelDetailQuery(modelId: string | null) {
  return useQuery({
    queryKey: ["model", modelId],
    queryFn: ({ signal }) => lunarisApi.getModel(modelId!, { signal }),
    enabled: Boolean(modelId),
  });
}

export function useDatasetsQuery() {
  return useQuery({
    queryKey: ["datasets"],
    queryFn: ({ signal }) => lunarisApi.listDatasets({ signal }),
  });
}

export function useDatasetMetadataQuery(datasetId: string | null) {
  return useQuery({
    queryKey: ["dataset-meta", datasetId],
    queryFn: ({ signal }) => lunarisApi.getDatasetMetadata(datasetId!, { signal }),
    enabled: Boolean(datasetId),
  });
}

export function useAnalysesQuery() {
  return useQuery({
    queryKey: ["analyses"],
    queryFn: ({ signal }) => lunarisApi.listAnalyses(50, 0, { signal }),
  });
}

export function useAnalysisDetailQuery(analysisId: string | null) {
  return useQuery({
    queryKey: ["analysis-detail", analysisId],
    queryFn: ({ signal }) => lunarisApi.getAnalysisDetail(analysisId!, { signal }),
    enabled: Boolean(analysisId),
  });
}

export function useAnalysisStatusQuery(analysisId: string | null, pollActive = false) {
  return useQuery({
    queryKey: ["analysis-status", analysisId],
    queryFn: ({ signal }) => lunarisApi.getAnalysisStatus(analysisId!, { signal }),
    enabled: Boolean(analysisId),
    refetchInterval: (q) => {
      const state = q.state.data?.execution_state;
      if (pollActive || state === "PENDING" || state === "RUNNING") return 700;
      return false;
    },
  });
}

export function useLayersQuery(analysisId: string | null, enabled = true) {
  return useQuery({
    queryKey: ["layers", analysisId],
    queryFn: ({ signal }) => lunarisApi.getLayers(analysisId!, { signal }),
    enabled: Boolean(analysisId) && enabled,
  });
}

export function useHazardSummaryQuery(analysisId: string | null, enabled = true) {
  return useQuery({
    queryKey: ["hazard-summary", analysisId],
    queryFn: ({ signal }) => lunarisApi.getHazardsSummary(analysisId!, { signal }),
    enabled: Boolean(analysisId) && enabled,
  });
}

export function useHazardReportQuery(analysisId: string | null, enabled = true) {
  return useQuery({
    queryKey: ["hazard-report", analysisId],
    queryFn: ({ signal }) => lunarisApi.getHazardReport(analysisId!, { signal }),
    enabled: Boolean(analysisId) && enabled,
  });
}

export function useEvidenceSummaryQuery(analysisId: string | null, enabled = true) {
  return useQuery({
    queryKey: ["evidence-summary", analysisId],
    queryFn: ({ signal }) => lunarisApi.getEvidenceSummary(analysisId!, { signal }),
    enabled: Boolean(analysisId) && enabled,
  });
}

export function useBoulderSpatialQuery(
  analysisId: string | null,
  params: {
    minConfidence: number | null;
    minDiameterM: number | null;
    geometryMode: "simplified" | "full" | "centroid";
  },
  enabled = true
) {
  return useQuery({
    queryKey: ["boulders-spatial", analysisId, params],
    queryFn: ({ signal }) =>
      lunarisApi.getBoulderSpatial(
        analysisId!,
        {
          limit: 500,
          geometryMode: params.geometryMode,
          simplifyTolerancePx: 1.5,
          minConfidence: params.minConfidence,
          minDiameterM: params.minDiameterM,
        },
        { signal }
      ),
    enabled: Boolean(analysisId) && enabled,
  });
}

export function useBoulderDetailQuery(analysisId: string | null, boulderId: string | null) {
  return useQuery({
    queryKey: ["boulder-detail", analysisId, boulderId],
    queryFn: ({ signal }) => lunarisApi.getBoulderDetail(analysisId!, boulderId!, { signal }),
    enabled: Boolean(analysisId && boulderId),
  });
}

export function useTerrainMetadataQuery(analysisId: string | null, enabled = true) {
  return useQuery({
    queryKey: ["terrain-meta", analysisId],
    queryFn: ({ signal }) => lunarisApi.getTerrainMetadata(analysisId!, { signal }),
    enabled: Boolean(analysisId) && enabled,
  });
}

export function useTerrainGridQuery(analysisId: string | null, stride = 4, enabled = true) {
  return useQuery({
    queryKey: ["terrain-grid", analysisId, stride],
    queryFn: ({ signal }) => lunarisApi.getTerrainGrid(analysisId!, stride, { signal }),
    enabled: Boolean(analysisId) && enabled,
  });
}

export function useStartAnalysisMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (req: AnalysisCreateRequest) => lunarisApi.createAnalysis(req),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["analyses"] });
    },
  });
}

/**
 * Dynamic hazard recalculation mutation with monotonic sequence & AbortController guard (TASK 19).
 * Prevents slow or out-of-order responses from overwriting newer threshold drafts/results.
 */
export function useHazardRecalculateMutation(analysisId: string | null) {
  const qc = useQueryClient();
  const latestSeqRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);

  return useMutation({
    mutationFn: async (cfg: HazardConfigurationInput): Promise<{ seq: number; data: HazardRecalculateResponse }> => {
      if (!analysisId) throw new Error("No active analysis selected.");
      latestSeqRef.current += 1;
      const mySeq = latestSeqRef.current;
      if (abortRef.current) {
        abortRef.current.abort();
      }
      const ac = new AbortController();
      abortRef.current = ac;
      const data = await lunarisApi.recalculateHazards(analysisId, cfg, { signal: ac.signal });
      return { seq: mySeq, data };
    },
    onSuccess: ({ seq, data }) => {
      if (seq !== latestSeqRef.current) {
        // Out-of-order older result discarded safely
        return;
      }
      if (data.hazard_summary) {
        qc.setQueryData(["hazard-summary", data.analysis_id], data.hazard_summary);
      } else {
        void qc.invalidateQueries({ queryKey: ["hazard-summary", data.analysis_id] });
      }
      void qc.invalidateQueries({ queryKey: ["layers", data.analysis_id] });
      void qc.invalidateQueries({ queryKey: ["analysis-status", data.analysis_id] });
      void qc.invalidateQueries({ queryKey: ["analysis-detail", data.analysis_id] });
      void qc.invalidateQueries({ queryKey: ["hazard-report", data.analysis_id] });
    },
  });
}

export function useMissionAssessMutation(analysisId: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (req: MissionRequirementsInput) => {
      if (!analysisId) throw new Error("No active analysis selected.");
      return lunarisApi.assessMission(analysisId, req);
    },
    onSuccess: () => {
      if (analysisId) {
        void qc.invalidateQueries({ queryKey: ["analysis-detail", analysisId] });
        void qc.invalidateQueries({ queryKey: ["evidence-summary", analysisId] });
      }
    },
  });
}

export function usePointInspectMutation(analysisId: string | null) {
  return useMutation({
    mutationFn: (params: {
      layerId: string;
      row?: number;
      col?: number;
      lon_deg?: number;
      lat_deg?: number;
      px_x?: number;
      px_y?: number;
    }) => {
      if (!analysisId) throw new Error("No active analysis selected.");
      return lunarisApi.inspectLayerPoint(analysisId, params.layerId, {
        row: params.row,
        col: params.col,
        lon_deg: params.lon_deg,
        lat_deg: params.lat_deg,
        px_x: params.px_x,
        px_y: params.px_y,
      });
    },
  });
}

export function useJobStatusQuery(jobId: string | null, enabled = true) {
  return useQuery({
    queryKey: ["job-status", jobId],
    queryFn: ({ signal }) => lunarisApi.getJobStatus(jobId!, { signal }),
    enabled: Boolean(jobId) && enabled,
    refetchInterval: (q) => {
      const s = q.state.data?.status;
      if (s === "COMPLETED" || s === "SUCCEEDED" || s === "FAILED" || s === "CANCELLED") return false;
      return 650;
    },
  });
}

export function useJobEventsQuery(jobId: string | null, enabled = true, isTerminal = false) {
  return useQuery({
    queryKey: ["job-events", jobId],
    queryFn: ({ signal }) => lunarisApi.getJobEvents(jobId!, 0, { signal }),
    enabled: Boolean(jobId) && enabled,
    refetchInterval: isTerminal ? false : 900,
  });
}

export function useCancelJobMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (jobId: string) => lunarisApi.cancelJob(jobId),
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: ["job-status", res.job_id] });
      void qc.invalidateQueries({ queryKey: ["analysis-status", res.analysis_id] });
    },
  });
}

export function useRevisionsQuery(analysisId: string | null, enabled = true) {
  return useQuery({
    queryKey: ["revisions", analysisId],
    queryFn: ({ signal }) => lunarisApi.listRevisions(analysisId!, { signal }),
    enabled: Boolean(analysisId) && enabled,
  });
}

export function useSubmitReviewMutation(analysisId: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: ReviewSubmissionRequest) => {
      if (!analysisId) throw new Error("No active analysis selected.");
      return lunarisApi.submitReview(analysisId, body);
    },
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: ["revisions", res.analysis_id] });
      void qc.invalidateQueries({ queryKey: ["analysis-status", res.analysis_id] });
      void qc.invalidateQueries({ queryKey: ["analysis-detail", res.analysis_id] });
      void qc.invalidateQueries({ queryKey: ["boulders-spatial", res.analysis_id] });
      void qc.invalidateQueries({ queryKey: ["layers", res.analysis_id] });
      void qc.invalidateQueries({ queryKey: ["hazard-summary", res.analysis_id] });
    },
  });
}

export function useRestoreRevisionMutation(analysisId: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (params: { revisionId: string; body: RevisionRestoreRequest }) => {
      if (!analysisId) throw new Error("No active analysis selected.");
      return lunarisApi.restoreRevision(analysisId, params.revisionId, params.body);
    },
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: ["revisions", res.analysis_id] });
      void qc.invalidateQueries({ queryKey: ["analysis-status", res.analysis_id] });
      void qc.invalidateQueries({ queryKey: ["analysis-detail", res.analysis_id] });
      void qc.invalidateQueries({ queryKey: ["boulders-spatial", res.analysis_id] });
      void qc.invalidateQueries({ queryKey: ["layers", res.analysis_id] });
      void qc.invalidateQueries({ queryKey: ["hazard-summary", res.analysis_id] });
    },
  });
}

export function useExportsQuery(analysisId: string | null, enabled = true) {
  return useQuery({
    queryKey: ["exports", analysisId],
    queryFn: ({ signal }) => lunarisApi.listExports(analysisId!, { signal }),
    enabled: Boolean(analysisId) && enabled,
  });
}

export function useCreateExportMutation(analysisId: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (opts?: { create_zip?: boolean; include_visualizations?: boolean }) => {
      if (!analysisId) throw new Error("No active analysis selected.");
      return lunarisApi.createExport(analysisId, opts);
    },
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: ["exports", res.analysis_id] });
      void qc.invalidateQueries({ queryKey: ["job-status", res.job_id] });
    },
  });
}

// ---- Stage 06 Navigator Mission Planning Hooks ----

export function useMissionProfilesQuery() {
  return useQuery({
    queryKey: ["mission-profiles"],
    queryFn: ({ signal }) => lunarisApi.listMissionProfiles({ signal }),
    staleTime: 60_000,
  });
}

export function useLandingResultsQuery(analysisId: string | null, enabled = true) {
  return useQuery({
    queryKey: ["landing-results", analysisId],
    queryFn: ({ signal }) => lunarisApi.listLandingResults(analysisId!, { signal }),
    enabled: Boolean(analysisId) && enabled,
  });
}

export function useRoverResultsQuery(analysisId: string | null, enabled = true) {
  return useQuery({
    queryKey: ["rover-results", analysisId],
    queryFn: ({ signal }) => lunarisApi.listRoverResults(analysisId!, { signal }),
    enabled: Boolean(analysisId) && enabled,
  });
}

export function useOptimizeLandingMutation(analysisId: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: LandingOptimizeRequestPayload) => {
      if (!analysisId) throw new Error("No active analysis selected.");
      return lunarisApi.submitLandingOptimization(analysisId, payload);
    },
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: ["job-status", res.job_id] });
      void qc.invalidateQueries({ queryKey: ["landing-results", res.analysis_id] });
    },
  });
}

export function usePlanRoverMutation(analysisId: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: RoverRouteRequestPayload) => {
      if (!analysisId) throw new Error("No active analysis selected.");
      return lunarisApi.submitRoverRoute(analysisId, payload);
    },
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: ["job-status", res.job_id] });
      void qc.invalidateQueries({ queryKey: ["rover-results", res.analysis_id] });
    },
  });
}

// ---- Stage 06D & 06E Simulation, Scenario & Comparison Hooks ----

export function useSimulationResultsQuery(analysisId: string | null, enabled = true) {
  return useQuery({
    queryKey: ["simulation-results", analysisId],
    queryFn: ({ signal }) => lunarisApi.listSimulations(analysisId!, { signal }),
    enabled: Boolean(analysisId) && enabled,
  });
}

export function useScenariosQuery(analysisId: string | null, enabled = true) {
  return useQuery({
    queryKey: ["mission-scenarios", analysisId],
    queryFn: ({ signal }) => lunarisApi.listScenarios(analysisId!, { signal }),
    enabled: Boolean(analysisId) && enabled,
  });
}

export function useComparisonResultsQuery(analysisId: string | null, enabled = true) {
  return useQuery({
    queryKey: ["comparison-results", analysisId],
    queryFn: ({ signal }) => lunarisApi.listComparisons(analysisId!, { signal }),
    enabled: Boolean(analysisId) && enabled,
  });
}

export function useSimulateTouchdownMutation(analysisId: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: SimulationRunRequestPayload) => {
      if (!analysisId) throw new Error("No active analysis selected.");
      return lunarisApi.submitSimulation(analysisId, payload);
    },
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: ["job-status", res.job_id] });
      void qc.invalidateQueries({ queryKey: ["simulation-results", res.analysis_id] });
    },
  });
}

export function useCreateScenarioMutation(analysisId: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: MissionScenarioCreatePayload) => {
      if (!analysisId) throw new Error("No active analysis selected.");
      return lunarisApi.createScenario(analysisId, payload);
    },
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: ["mission-scenarios", res.analysis_id] });
    },
  });
}

export function useCompareScenariosMutation(analysisId: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: MissionComparisonRequestPayload) => {
      if (!analysisId) throw new Error("No active analysis selected.");
      return lunarisApi.submitComparison(analysisId, payload);
    },
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: ["job-status", res.job_id] });
      void qc.invalidateQueries({ queryKey: ["comparison-results", res.analysis_id] });
    },
  });
}

export function useMissionCapabilitiesQuery(analysisId: string | null, enabled = true) {
  return useQuery({
    queryKey: ["mission-capabilities", analysisId],
    queryFn: ({ signal }) => lunarisApi.getMissionCapabilities(analysisId!, { signal }),
    enabled: Boolean(analysisId) && enabled,
  });
}

export function useHeightClearanceMutation(analysisId: string | null) {
  return useMutation({
    mutationFn: (payload: { underbody_clearance_m: number; use_synthetic_fixture: boolean }) => {
      if (!analysisId) throw new Error("No active analysis selected.");
      return lunarisApi.checkHeightClearance(analysisId, payload);
    },
  });
}

export function useDuplicateScenarioMutation(analysisId: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (params: { scenarioId: string; label: string; notes?: string }) => {
      if (!analysisId) throw new Error("No active analysis selected.");
      return lunarisApi.duplicateScenario(analysisId, params.scenarioId, {
        label: params.label,
        notes: params.notes,
      });
    },
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: ["mission-scenarios", res.analysis_id] });
    },
  });
}

export function useMissionReportMutation(analysisId: string | null) {
  return useMutation({
    mutationFn: () => {
      if (!analysisId) throw new Error("No active analysis selected.");
      return lunarisApi.getMissionReport(analysisId);
    },
  });
}
