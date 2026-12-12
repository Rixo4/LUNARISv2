"""Stage 06F multi-illumination registration & visibility-aware detection fusion."""
from science.reconstruction.illumination.fusion import fuse_repeated_observations
from science.reconstruction.illumination.observations import validate_repeated_observation_record
from science.reconstruction.illumination.registration import validate_observation_pair_registration

__all__ = [
    "fuse_repeated_observations",
    "validate_observation_pair_registration",
    "validate_repeated_observation_record",
]
