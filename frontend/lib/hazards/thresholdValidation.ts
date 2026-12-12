import type { HazardConfigurationInput } from "@/types/lunaris";

export interface ThresholdValidationResult {
  valid: boolean;
  errors: string[];
  warnings: string[];
}

export interface ThresholdChangeDiff {
  field: keyof HazardConfigurationInput;
  label: string;
  previousDisplay: string;
  nextDisplay: string;
  direction: "stricter" | "looser" | "changed";
  impactExplanation: string;
}

export function validateHazardThresholds(
  draft: HazardConfigurationInput,
  gsdMPerPx: number | null,
  g1Passed = false
): ThresholdValidationResult {
  const errors: string[] = [];
  const warnings: string[] = [];

  const dLow = draft.diameter_low_upper_m ?? 2.0;
  const dHigh = draft.diameter_high_above_m ?? 4.0;
  const densLow = draft.density_low_upper_per_100m2 ?? 2.0;
  const densHigh = draft.density_high_above_per_100m2 ?? 5.0;
  const sLow = draft.slope_low_upper_deg ?? 5.0;
  const sHigh = draft.slope_high_above_deg ?? 10.0;
  const buf = draft.obstacle_buffer_m ?? 0.0;

  if (!Number.isFinite(dLow) || !Number.isFinite(dHigh) || dLow <= 0 || dHigh <= 0) {
    errors.push("Diameter cutoffs must be positive finite values in metres.");
  } else if (dLow >= dHigh) {
    errors.push(
      `Diameter Caution cutoff (${dLow.toFixed(1)} m) must be strictly lower than High Hazard cutoff (${dHigh.toFixed(1)} m).`
    );
  }

  if (!Number.isFinite(densLow) || !Number.isFinite(densHigh) || densLow < 0 || densHigh <= 0) {
    errors.push("Boulder density cutoffs must be finite non-negative values per 100 m^2.");
  } else if (densLow >= densHigh) {
    errors.push(
      `Density Caution cutoff (${densLow.toFixed(1)}/100 m^2) must be strictly lower than High Hazard cutoff (${densHigh.toFixed(1)}/100 m^2).`
    );
  }

  if (!Number.isFinite(sLow) || !Number.isFinite(sHigh) || sLow < 0 || sHigh <= 0 || sHigh > 45) {
    errors.push("Slope cutoffs must lie within (0 deg, 45 deg].");
  } else if (sLow >= sHigh) {
    errors.push(
      `Slope Caution cutoff (${sLow.toFixed(1)} deg) must be strictly lower than High Hazard cutoff (${sHigh.toFixed(1)} deg).`
    );
  }

  if (!Number.isFinite(buf) || buf < 0 || buf > 25) {
    errors.push("Obstacle buffer radius must be between 0.0 m and 25.0 m.");
  }

  if (gsdMPerPx && gsdMPerPx > 0) {
    const pxLow = dLow / gsdMPerPx;
    if (pxLow < 5.0) {
      warnings.push(
        `Caution diameter cutoff (${dLow.toFixed(1)} m = ${pxLow.toFixed(1)} px at ${gsdMPerPx.toFixed(2)} m/px) is below the 5.0 px detectability floor (${(gsdMPerPx * 5).toFixed(2)} m); unobserved sub-floor boulders remain plausible.`
      );
    }
  }

  if (draft.mode === "boulder_only") {
    warnings.push(
      "Boulder-Only mode excludes DEM terrain slope from hazard classification; steep macro-slopes will not elevate hazard class."
    );
  }

  if (buf > 0 && !g1Passed) {
    warnings.push(
      `Applying a ${buf.toFixed(2)} m buffer around mapped obstacles expands caution/exclusion zones locally but does not compensate for unvalidated detector recall (G1 NOT_PASSED).`
    );
  }

  return {
    valid: errors.length === 0,
    errors,
    warnings,
  };
}

function numField(cfg: Record<string, unknown> | undefined, key: string, fallback: number): number {
  const v = cfg?.[key];
  return typeof v === "number" && Number.isFinite(v) ? v : fallback;
}

export function computeThresholdChangeDiff(
  appliedConfig: Record<string, unknown> | undefined,
  draft: HazardConfigurationInput
): ThresholdChangeDiff[] {
  if (!appliedConfig) return [];
  const diffs: ThresholdChangeDiff[] = [];

  const curMode = String(appliedConfig.mode ?? "terrain_inclusive");
  const nextMode = draft.mode ?? "terrain_inclusive";
  if (curMode !== nextMode) {
    diffs.push({
      field: "mode",
      label: "Analysis Mode",
      previousDisplay: curMode,
      nextDisplay: nextMode,
      direction: nextMode === "terrain_inclusive" ? "stricter" : "looser",
      impactExplanation:
        nextMode === "boulder_only"
          ? "Stops combining DEM slope with boulder metrics; only mapped boulder diameter, density, and buffer affect cell class."
          : "Re-enables DEM terrain slope rules alongside boulder metrics.",
    });
  }

  const curMetric = String(appliedConfig.diameter_metric ?? "feret_max_m");
  const nextMetric = draft.diameter_metric ?? "feret_max_m";
  if (curMetric !== nextMetric) {
    diffs.push({
      field: "diameter_metric",
      label: "Diameter Metric",
      previousDisplay: curMetric,
      nextDisplay: nextMetric,
      direction: nextMetric === "feret_max_m" ? "stricter" : "looser",
      impactExplanation:
        nextMetric === "feret_max_m"
          ? "Uses maximum polygon span rather than equivalent circle diameter, increasing measured obstacle size for elongated rocks."
          : "Uses equal-area circular diameter, producing smaller nominal diameters for elongated boulders.",
    });
  }

  const numericSpecs: Array<{
    field: keyof HazardConfigurationInput;
    label: string;
    unit: string;
    fallback: number;
    lowerIsStricter: boolean;
    higherImpact: string;
    lowerImpact: string;
  }> = [
    {
      field: "diameter_low_upper_m",
      label: "Diameter Caution Cutoff",
      unit: "m",
      fallback: 2.0,
      lowerIsStricter: true,
      lowerImpact: "Flags smaller mapped boulders as Caution instead of Low/Unknown.",
      higherImpact: "Allows larger mapped boulders before entering Caution.",
    },
    {
      field: "diameter_high_above_m",
      label: "Diameter High Cutoff",
      unit: "m",
      fallback: 4.0,
      lowerIsStricter: true,
      lowerImpact: "Promotes smaller boulders into High Mapped Hazard.",
      higherImpact: "Requires larger boulders before raising High Mapped Hazard.",
    },
    {
      field: "density_low_upper_per_100m2",
      label: "Density Caution Cutoff",
      unit: "/100 m^2",
      fallback: 2.0,
      lowerIsStricter: true,
      lowerImpact: "Flags sparser boulder clusters as Caution.",
      higherImpact: "Tolerates higher rock density before entering Caution.",
    },
    {
      field: "density_high_above_per_100m2",
      label: "Density High Cutoff",
      unit: "/100 m^2",
      fallback: 5.0,
      lowerIsStricter: true,
      lowerImpact: "Promotes moderate density clusters into High Mapped Hazard.",
      higherImpact: "Requires denser rock clustering before flagging High Mapped Hazard.",
    },
    {
      field: "slope_low_upper_deg",
      label: "Slope Caution Cutoff",
      unit: "deg",
      fallback: 5.0,
      lowerIsStricter: true,
      lowerImpact: "Flags gentler 2 m DEM slopes as Caution.",
      higherImpact: "Tolerates steeper slopes before Caution.",
    },
    {
      field: "slope_high_above_deg",
      label: "Slope High Cutoff",
      unit: "deg",
      fallback: 10.0,
      lowerIsStricter: true,
      lowerImpact: "Promotes shallower terrain gradients into High Mapped Hazard.",
      higherImpact: "Requires steeper macro-slopes before flagging High Mapped Hazard.",
    },
    {
      field: "obstacle_buffer_m",
      label: "Obstacle Buffer Radius",
      unit: "m",
      fallback: 0.0,
      lowerIsStricter: false,
      lowerImpact: "Shrinks safety buffer halos around mapped boulder footprints.",
      higherImpact: "Expands exclusion/buffer halos around every mapped boulder footprint.",
    },
  ];

  for (const spec of numericSpecs) {
    const prevVal = numField(appliedConfig, spec.field, spec.fallback);
    const rawNext = draft[spec.field];
    const nextVal = typeof rawNext === "number" && Number.isFinite(rawNext) ? rawNext : prevVal;
    if (Math.abs(prevVal - nextVal) > 1e-4) {
      const increased = nextVal > prevVal;
      const stricter = spec.lowerIsStricter ? !increased : increased;
      diffs.push({
        field: spec.field,
        label: spec.label,
        previousDisplay: `${prevVal.toFixed(2)} ${spec.unit}`,
        nextDisplay: `${nextVal.toFixed(2)} ${spec.unit}`,
        direction: stricter ? "stricter" : "looser",
        impactExplanation: increased ? spec.higherImpact : spec.lowerImpact,
      });
    }
  }

  return diffs;
}
