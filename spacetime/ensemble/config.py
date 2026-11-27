"""Validated ensemble experiment configuration.

Limits are shared with the browser Observatory (site/js/ensemble.js CONFIG_LIMITS).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, Literal


SCHEMA_VERSION = "ensemble/v1"
ALGORITHM_VERSION = "cdt2d-flat+rw-primal/0.3.0"
ENGINE_VERSION = "0.3.0"

LIMITS = {
    "n_spatial": (3, 64),
    "n_time": (2, 64),
    "n_geometries": (1, 500),
    "master_seed": (0, 2**32 - 1),
    "sigma_max": (2, 500),
    "n_starts": (1, 256),
}

StartPolicy = Literal["uniform_seeded"]


@dataclass(frozen=True)
class EnsembleConfig:
    """Configuration for a reproducible CDT ensemble experiment.

    Geometry (v0.3): flat 2D CDT cylinder/torus for (N, T, periodic_time).
    Independent per-geometry RNG streams control diffusion start sampling only.
    """

    n_spatial: int = 4
    n_time: int = 3
    periodic_time: bool = False
    n_geometries: int = 10
    master_seed: int = 0
    sigma_max: int = 20
    n_starts: int = 8
    start_policy: StartPolicy = "uniform_seeded"
    schema_version: str = SCHEMA_VERSION
    algorithm_version: str = ALGORITHM_VERSION
    engine_version: str = ENGINE_VERSION

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _require_int(name: str, value: Any, lo: int, hi: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be a finite integer")
    if value < lo or value > hi:
        raise ValueError(f"{name} must be in [{lo}, {hi}], got {value}")
    return value


def validate_config(cfg: EnsembleConfig) -> EnsembleConfig:
    _require_int("n_spatial", cfg.n_spatial, *LIMITS["n_spatial"])
    _require_int("n_time", cfg.n_time, *LIMITS["n_time"])
    _require_int("n_geometries", cfg.n_geometries, *LIMITS["n_geometries"])
    _require_int("master_seed", cfg.master_seed, *LIMITS["master_seed"])
    _require_int("sigma_max", cfg.sigma_max, *LIMITS["sigma_max"])
    _require_int("n_starts", cfg.n_starts, *LIMITS["n_starts"])
    if not isinstance(cfg.periodic_time, bool):
        raise ValueError("periodic_time must be a boolean")
    if cfg.start_policy not in ("uniform_seeded",):
        raise ValueError(f"unsupported start_policy: {cfg.start_policy}")
    return cfg
