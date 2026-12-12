"""LUNARIS V3.1 Stage 03F (LUNARIS HORIZON) statistical boulder population modeling package."""
from science.population.abundance import AbundanceConsistencyResult, compute_modelled_rock_abundance
from science.population.catalogue import (
    ALLOWED_DIAMETER_DEFINITIONS,
    DiameterDefinition,
    PopulationCatalogue,
    PopulationRecord,
    load_population_catalogue,
)
from science.population.completeness import CompletenessAssessment, assess_detection_completeness
from science.population.distributions import (
    DistributionFamily,
    PopulationDistributionModel,
    make_exponential_model,
    make_power_law_model,
    make_weibull_model,
)
from science.population.encounter import (
    ConditionalEncounterEstimate,
    FootprintGeometrySpec,
    compute_conditional_poisson_encounter,
)
from science.population.extrapolation import UnresolvedExtrapolationResult, estimate_conditional_unresolved_population
from science.population.fitting import FitResult, fit_distribution_mle, sweep_lower_cutoff_sensitivity
from science.population.literature import (
    VERIFIED_LUNAR_POPULATION_LITERATURE,
    check_parameter_transfer_validity,
    list_literature_references,
)
from science.population.model_selection import ModelComparisonResult, compare_candidate_models
from science.population.pipeline import Stage03FPopulationPipeline, Stage03FPopulationResult
from science.population.schema import (
    ALLOWED_POPULATION_STATUSES,
    POPULATION_SCHEMA_VERSION,
    PopulationModelRecord,
    PopulationValidationStatus,
)
from science.population.size_frequency import ObservedSizeFrequencyResult, compute_observed_size_frequency
from science.population.spatial_strata import SpatialHeterogeneityResult, analyze_spatial_heterogeneity
from science.population.uncertainty import PopulationUncertaintyResult, propagate_population_uncertainty
from science.population.validation import (
    ExternalValidationReport,
    audit_external_validation_availability,
    evaluate_synthetic_population_suite,
    generate_synthetic_boulder_catalogue,
)

__all__ = [
    "ALLOWED_DIAMETER_DEFINITIONS",
    "ALLOWED_POPULATION_STATUSES",
    "POPULATION_SCHEMA_VERSION",
    "VERIFIED_LUNAR_POPULATION_LITERATURE",
    "AbundanceConsistencyResult",
    "CompletenessAssessment",
    "ConditionalEncounterEstimate",
    "DiameterDefinition",
    "DistributionFamily",
    "ExternalValidationReport",
    "FitResult",
    "FootprintGeometrySpec",
    "ModelComparisonResult",
    "ObservedSizeFrequencyResult",
    "PopulationCatalogue",
    "PopulationDistributionModel",
    "PopulationModelRecord",
    "PopulationRecord",
    "PopulationUncertaintyResult",
    "PopulationValidationStatus",
    "SpatialHeterogeneityResult",
    "Stage03FPopulationPipeline",
    "Stage03FPopulationResult",
    "UnresolvedExtrapolationResult",
    "analyze_spatial_heterogeneity",
    "assess_detection_completeness",
    "audit_external_validation_availability",
    "check_parameter_transfer_validity",
    "compare_candidate_models",
    "compute_conditional_poisson_encounter",
    "compute_modelled_rock_abundance",
    "compute_observed_size_frequency",
    "estimate_conditional_unresolved_population",
    "evaluate_synthetic_population_suite",
    "fit_distribution_mle",
    "generate_synthetic_boulder_catalogue",
    "list_literature_references",
    "load_population_catalogue",
    "make_exponential_model",
    "make_power_law_model",
    "make_weibull_model",
    "propagate_population_uncertainty",
    "sweep_lower_cutoff_sensitivity",
]
