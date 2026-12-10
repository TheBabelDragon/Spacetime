"""CDT ensemble engine — reproducible multi-geometry experiments.

Authoritative numerical path for published claims (Python).
Browser Observatory may mirror algorithms for interactive previews;
results must not be silently mixed.

Experiment classes
------------------
- ``fixed_geometry_sampling_ensemble`` (v0.3): identical flat geometry;
  variability is diffusion-start sampling only.
- ``independent_geometry_ensemble`` (v0.4): Markov-evolved geometries that
  may differ in connectivity; spectral dimension aggregated across geometries.
- ``statistical_geometry_ensemble`` (v0.5): multi-chain statistical validation
  with burn-in, IACT, ESS, and split R-hat diagnostics.
"""

from spacetime.ensemble.config import EnsembleConfig, validate_config
from spacetime.ensemble.engine import run_ensemble, EnsembleResult
from spacetime.ensemble.export import export_json, export_csv_p, export_csv_ds
from spacetime.ensemble.independent import (
    IndependentEnsembleConfig,
    IndependentEnsembleResult,
    run_independent_ensemble,
    validate_independent_config,
)
from spacetime.ensemble.statistical import (
    StatisticalEnsembleConfig,
    StatisticalEnsembleResult,
    run_statistical_ensemble,
    validate_statistical_config,
)

__all__ = [
    "EnsembleConfig",
    "validate_config",
    "run_ensemble",
    "EnsembleResult",
    "export_json",
    "export_csv_p",
    "export_csv_ds",
    "IndependentEnsembleConfig",
    "IndependentEnsembleResult",
    "run_independent_ensemble",
    "validate_independent_config",
    "StatisticalEnsembleConfig",
    "StatisticalEnsembleResult",
    "run_statistical_ensemble",
    "validate_statistical_config",
]
