import type {
  DatasetMetadataResponse,
  EvidenceDashboardResponse,
  HazardSummaryResponse,
  SpatialBoulderFeature,
} from "@/types/lunaris";

export interface BoulderSummaryMetrics {
  totalBoulders: number;
  largestDiameterM: number | null;
  smallestDiameterM: number | null;
  meanDiameterM: number | null;
  medianDiameterM: number | null;
  avgConfidence: number | null;
  densityPer100m2: number | null;
  observedAreaM2: number | null;
}

export interface HistogramBin {
  id: string;
  chartKind: "size" | "confidence" | "area";
  label: string;
  rangeLabel: string;
  count: number;
  boulderIds: string[];
}

export function getBoulderDiameterM(feat: SpatialBoulderFeature): number | null {
  const val =
    feat.properties.authoritative_equivalent_diameter_m ??
    feat.properties.equivalent_diameter_m;
  return typeof val === "number" && Number.isFinite(val) && val > 0 ? val : null;
}

export function getBoulderFeretM(feat: SpatialBoulderFeature): number | null {
  const val =
    feat.properties.authoritative_feret_max_m ?? feat.properties.feret_max_m;
  return typeof val === "number" && Number.isFinite(val) && val > 0 ? val : null;
}

export function getBoulderAreaM2(feat: SpatialBoulderFeature): number | null {
  const val = feat.properties.authoritative_area_m2 ?? feat.properties.area_m2;
  return typeof val === "number" && Number.isFinite(val) && val > 0 ? val : null;
}

export function getBoulderConfidence(feat: SpatialBoulderFeature): number | null {
  const val = feat.properties.confidence_calibrated ?? feat.properties.confidence_raw;
  return typeof val === "number" && Number.isFinite(val) ? val : null;
}

export function computeBoulderSummaryMetrics(
  boulders: SpatialBoulderFeature[],
  totalMatched: number | undefined,
  hazardSummary?: HazardSummaryResponse,
  evidenceSummary?: EvidenceDashboardResponse,
  dataset?: DatasetMetadataResponse
): BoulderSummaryMetrics {
  const totalBoulders = Math.max(boulders.length, totalMatched ?? 0);
  const diameters = boulders
    .map(getBoulderDiameterM)
    .filter((v): v is number => v !== null)
    .sort((a, b) => a - b);

  const largestDiameterM = diameters.length > 0 ? diameters[diameters.length - 1] : null;
  const smallestDiameterM = diameters.length > 0 ? diameters[0] : null;
  const meanDiameterM =
    diameters.length > 0
      ? diameters.reduce((acc, v) => acc + v, 0) / diameters.length
      : null;
  const medianDiameterM =
    diameters.length > 0
      ? diameters.length % 2 === 1
        ? diameters[(diameters.length - 1) / 2]
        : (diameters[diameters.length / 2 - 1] + diameters[diameters.length / 2]) / 2
      : null;

  const confs = boulders
    .map(getBoulderConfidence)
    .filter((v): v is number => v !== null);
  const avgConfidence =
    confs.length > 0 ? confs.reduce((acc, v) => acc + v, 0) / confs.length : null;

  const observedAreaRaw = evidenceSummary?.source_evidence?.observed_area_m2;
  const gsd = dataset?.gsd_m_per_px;
  const fallbackAreaM2 =
    typeof gsd === "number" &&
    gsd > 0 &&
    typeof dataset?.width_px === "number" &&
    typeof dataset?.height_px === "number"
      ? dataset.width_px * gsd * (dataset.height_px * gsd)
      : null;
  const observedAreaM2 =
    typeof observedAreaRaw === "number" && Number.isFinite(observedAreaRaw) && observedAreaRaw > 0
      ? observedAreaRaw
      : fallbackAreaM2;

  const summaryDensity = hazardSummary?.density_summary?.density_per_100m2_mean;
  const densityPer100m2 =
    typeof summaryDensity === "number" && Number.isFinite(summaryDensity)
      ? summaryDensity
      : observedAreaM2 && observedAreaM2 > 0
        ? totalBoulders / (observedAreaM2 / 100)
        : null;

  return {
    totalBoulders,
    largestDiameterM,
    smallestDiameterM,
    meanDiameterM,
    medianDiameterM,
    avgConfidence,
    densityPer100m2,
    observedAreaM2,
  };
}

export function buildSizeHistogram(boulders: SpatialBoulderFeature[]): HistogramBin[] {
  const specs = [
    { id: "size-0", label: "<1m", rangeLabel: "< 1.0 m", min: 0, max: 1.0 },
    { id: "size-1", label: "1–2m", rangeLabel: "1.0 – 2.0 m", min: 1.0, max: 2.0 },
    { id: "size-2", label: "2–3m", rangeLabel: "2.0 – 3.0 m", min: 2.0, max: 3.0 },
    { id: "size-3", label: "3–5m", rangeLabel: "3.0 – 5.0 m", min: 3.0, max: 5.0 },
    { id: "size-4", label: "5–8m", rangeLabel: "5.0 – 8.0 m", min: 5.0, max: 8.0 },
    { id: "size-5", label: "≥8m", rangeLabel: "≥ 8.0 m", min: 8.0, max: Infinity },
  ];

  const bins: HistogramBin[] = specs.map((s) => ({
    id: s.id,
    chartKind: "size",
    label: s.label,
    rangeLabel: s.rangeLabel,
    count: 0,
    boulderIds: [],
  }));

  for (const feat of boulders) {
    const d = getBoulderDiameterM(feat);
    if (d === null) continue;
    const idx = specs.findIndex((s) => d >= s.min && d < s.max);
    if (idx >= 0) {
      bins[idx].count += 1;
      bins[idx].boulderIds.push(feat.properties.boulder_id);
    }
  }
  return bins;
}

export function buildConfidenceHistogram(boulders: SpatialBoulderFeature[]): HistogramBin[] {
  const specs = [
    { id: "conf-0", label: "<50%", rangeLabel: "< 50% confidence", min: 0, max: 0.5 },
    { id: "conf-1", label: "50–65%", rangeLabel: "50% – 65% confidence", min: 0.5, max: 0.65 },
    { id: "conf-2", label: "65–80%", rangeLabel: "65% – 80% confidence", min: 0.65, max: 0.8 },
    { id: "conf-3", label: "80–90%", rangeLabel: "80% – 90% confidence", min: 0.8, max: 0.9 },
    { id: "conf-4", label: "≥90%", rangeLabel: "≥ 90% confidence", min: 0.9, max: 1.01 },
  ];

  const bins: HistogramBin[] = specs.map((s) => ({
    id: s.id,
    chartKind: "confidence",
    label: s.label,
    rangeLabel: s.rangeLabel,
    count: 0,
    boulderIds: [],
  }));

  for (const feat of boulders) {
    const c = getBoulderConfidence(feat);
    if (c === null) continue;
    const idx = specs.findIndex((s) => c >= s.min && c < s.max);
    if (idx >= 0) {
      bins[idx].count += 1;
      bins[idx].boulderIds.push(feat.properties.boulder_id);
    }
  }
  return bins;
}

export function buildAreaHistogram(boulders: SpatialBoulderFeature[]): HistogramBin[] {
  const specs = [
    { id: "area-0", label: "<1m²", rangeLabel: "< 1.0 m²", min: 0, max: 1.0 },
    { id: "area-1", label: "1–3m²", rangeLabel: "1.0 – 3.0 m²", min: 1.0, max: 3.0 },
    { id: "area-2", label: "3–8m²", rangeLabel: "3.0 – 8.0 m²", min: 3.0, max: 8.0 },
    { id: "area-3", label: "8–20m²", rangeLabel: "8.0 – 20.0 m²", min: 8.0, max: 20.0 },
    { id: "area-4", label: "20–50m²", rangeLabel: "20.0 – 50.0 m²", min: 20.0, max: 50.0 },
    { id: "area-5", label: "≥50m²", rangeLabel: "≥ 50.0 m²", min: 50.0, max: Infinity },
  ];

  const bins: HistogramBin[] = specs.map((s) => ({
    id: s.id,
    chartKind: "area",
    label: s.label,
    rangeLabel: s.rangeLabel,
    count: 0,
    boulderIds: [],
  }));

  for (const feat of boulders) {
    const a = getBoulderAreaM2(feat);
    if (a === null) continue;
    const idx = specs.findIndex((s) => a >= s.min && a < s.max);
    if (idx >= 0) {
      bins[idx].count += 1;
      bins[idx].boulderIds.push(feat.properties.boulder_id);
    }
  }
  return bins;
}
