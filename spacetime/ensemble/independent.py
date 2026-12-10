"""Independent CDT geometry ensemble experiments (v0.4).

Experiment class: ``independent_geometry_ensemble``

Each geometry is produced by a seeded Markov chain starting from the flat
cylinder/torus and applying validity-preserving **band-flip** moves only.
Spectral dimension is measured on each resulting geometry; ensemble
aggregates report geometry-to-geometry variation measured by isomorphism
class (not mere vertex labeling).

This is **distinct** from ``fixed_geometry_sampling_ensemble`` (v0.3), which
uses identical combinatorics and varies only diffusion start vertices.

Action
------
Uses ``regge_action_2d`` with ``ActionParameters`` defaults
(S = kappa0 * chi + kappa2 * N2). Band flips preserve N2 and topology, so
with default couplings Delta S = 0 and Metropolis-Hastings acceptance is
governed by the proposal ratio |L(g)| / |L(g')|.

Non-claims
----------
- Samples are not asserted to be equilibrium draws without diagnostics.
- Distinct isomorphism classes do not imply statistical independence.
- No continuum-limit statement is made.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from spacetime.ensemble.config import LIMITS
from spacetime.ensemble.diffusion import (
    primal_adjacency_from_edges,
    return_probabilities,
    spectral_dimension,
)
from spacetime.ensemble.rng import Mulberry32, geometry_seed
from spacetime.ensemble.stats import aggregate_series
from spacetime.models.cdt2d.triangulation import CDT2DConfig
from spacetime.samplers.geometry_moves import (
    IndependentGeometrySampler,
    geometry_fingerprint,
    iso_signature,
)


def _json_safe(obj: Any) -> Any:
    if isinstance(obj, float):
        if not math.isfinite(obj):
            return None
        return obj
    if isinstance(obj, dict):
        return {k: _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_json_safe(v) for v in obj]
    return obj


@dataclass(frozen=True)
class IndependentEnsembleConfig:
    """Configuration for independent-geometry ensemble experiments."""

    n_spatial: int = 4
    n_time: int = 3
    periodic_time: bool = False
    n_geometries: int = 10
    master_seed: int = 0
    sigma_max: int = 20
    n_starts: int = 8
    n_sweeps: int = 50
    schema_version: str = "independent-ensemble/v1"
    algorithm_version: str = "cdt2d-bandflip+rw-primal/0.4.1"
    engine_version: str = "0.4.1"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "n_spatial": self.n_spatial,
            "n_time": self.n_time,
            "periodic_time": self.periodic_time,
            "n_geometries": self.n_geometries,
            "master_seed": self.master_seed,
            "sigma_max": self.sigma_max,
            "n_starts": self.n_starts,
            "n_sweeps": self.n_sweeps,
            "schema_version": self.schema_version,
            "algorithm_version": self.algorithm_version,
            "engine_version": self.engine_version,
        }


def validate_independent_config(cfg: IndependentEnsembleConfig) -> IndependentEnsembleConfig:
    def _req(name: str, value: int, lo: int, hi: int) -> None:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{name} must be a finite integer")
        if value < lo or value > hi:
            raise ValueError(f"{name} must be in [{lo}, {hi}], got {value}")

    _req("n_spatial", cfg.n_spatial, *LIMITS["n_spatial"])
    _req("n_time", cfg.n_time, *LIMITS["n_time"])
    _req("n_geometries", cfg.n_geometries, *LIMITS["n_geometries"])
    _req("master_seed", cfg.master_seed, *LIMITS["master_seed"])
    _req("sigma_max", cfg.sigma_max, *LIMITS["sigma_max"])
    _req("n_starts", cfg.n_starts, *LIMITS["n_starts"])
    _req("n_sweeps", cfg.n_sweeps, 0, 10_000)
    if not isinstance(cfg.periodic_time, bool):
        raise ValueError("periodic_time must be a boolean")
    return cfg


@dataclass
class IndependentGeometryRecord:
    geometry_index: int
    seed: int
    fingerprint: str
    iso_signature: str
    n0: int
    n2: int
    move_stats: dict
    sigma: List[int]
    P: List[float]
    Ds_sigma: List[int]
    Ds: List[Optional[float]]
    n_starts_used: int

    def to_dict(self) -> dict:
        return {
            "geometry_index": self.geometry_index,
            "run_index": self.geometry_index,
            "seed": self.seed,
            "fingerprint": self.fingerprint,
            "iso_signature": self.iso_signature,
            "n0": self.n0,
            "n2": self.n2,
            "move_stats": self.move_stats,
            "n_starts_used": self.n_starts_used,
            "sigma": self.sigma,
            "P": self.P,
            "Ds_sigma": self.Ds_sigma,
            "Ds": self.Ds,
        }


@dataclass
class IndependentEnsembleResult:
    config: IndependentEnsembleConfig
    geometries: List[IndependentGeometryRecord]
    sigma: List[int]
    P_ensemble: dict
    Ds_ensemble: dict
    distinct_fingerprints: int
    distinct_iso_classes: int
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return _json_safe(
            {
                "format": "spacetime-ensemble-manifest/v1",
                "source": "python",
                "experiment_class": "independent_geometry_ensemble",
                "config": self.config.to_dict(),
                "notes": self.notes,
                "sigma": self.sigma,
                "P_ensemble": self.P_ensemble,
                "Ds_ensemble": self.Ds_ensemble,
                "distinct_fingerprints": self.distinct_fingerprints,
                "distinct_iso_classes": self.distinct_iso_classes,
                "geometries": [g.to_dict() for g in self.geometries],
                "runs": [g.to_dict() for g in self.geometries],
                "n_geometries": len(self.geometries),
                "n_runs": len(self.geometries),
            }
        )

    def canonical_payload(self) -> str:
        payload = {
            "config": self.config.to_dict(),
            "experiment_class": "independent_geometry_ensemble",
            "sigma": self.sigma,
            "P_ensemble": self.P_ensemble,
            "Ds_ensemble": {
                k: self.Ds_ensemble[k]
                for k in (
                    "mean", "variance", "std", "stderr",
                    "ci95_low", "ci95_high", "n_valid", "ci95_method",
                )
                if k in self.Ds_ensemble
            },
            "distinct_fingerprints": self.distinct_fingerprints,
            "distinct_iso_classes": self.distinct_iso_classes,
            "runs": [
                {
                    "run_index": g.geometry_index,
                    "seed": g.seed,
                    "fingerprint": g.fingerprint,
                    "iso_signature": g.iso_signature,
                    "n0": g.n0,
                    "n2": g.n2,
                    "move_stats": g.move_stats,
                    "n_starts_used": g.n_starts_used,
                    "sigma": g.sigma,
                    "P": g.P,
                    "Ds_sigma": g.Ds_sigma,
                    "Ds": g.Ds,
                }
                for g in self.geometries
            ],
        }
        return json.dumps(
            _json_safe(payload), sort_keys=True, separators=(",", ":"), allow_nan=False
        )

    def canonical_fingerprint(self) -> str:
        return hashlib.sha256(self.canonical_payload().encode("utf-8")).hexdigest()


def run_independent_geometry(
    cfg: IndependentEnsembleConfig, geometry_index: int
) -> IndependentGeometryRecord:
    seed = geometry_seed(cfg.master_seed, geometry_index)
    cdt = CDT2DConfig(
        n_spatial=cfg.n_spatial,
        n_time=cfg.n_time,
        periodic_time=cfg.periodic_time,
    )
    sampler = IndependentGeometrySampler(
        cdt_config=cdt,
        seed=seed,
        n_sweeps=cfg.n_sweeps,
    )
    tri = sampler.sample_one()
    fp = geometry_fingerprint(tri)
    iso = iso_signature(tri)
    edges = [(a, b) for a, b in tri.complex.edges()]
    adj = primal_adjacency_from_edges(edges)
    rng = Mulberry32(seed)
    sigma, P, n_used = return_probabilities(adj, cfg.sigma_max, cfg.n_starts, rng)
    ds_s, ds = spectral_dimension(sigma, P)
    return IndependentGeometryRecord(
        geometry_index=geometry_index,
        seed=seed,
        fingerprint=fp,
        iso_signature=iso,
        n0=tri.complex.n_vertices(),
        n2=tri.complex.n_top_simplices(),
        move_stats=sampler.stats.to_dict(),
        sigma=sigma,
        P=P,
        Ds_sigma=ds_s,
        Ds=ds,
        n_starts_used=n_used,
    )


def run_independent_ensemble(
    cfg: IndependentEnsembleConfig,
) -> IndependentEnsembleResult:
    cfg = validate_independent_config(cfg)
    geos = [run_independent_geometry(cfg, i) for i in range(cfg.n_geometries)]
    if not geos:
        raise RuntimeError("no geometries produced")
    fps = {g.fingerprint for g in geos}
    isos = {g.iso_signature for g in geos}
    notes = [
        "source=python authoritative engine",
        "experiment_class=independent_geometry_ensemble",
        "graph=primal (not dual)",
        "geometry=Markov-evolved from flat cylinder/torus via band-flip moves only",
        "shear=not used as geometry-generating move (diagnostic only)",
        "diversity=report distinct_iso_classes (combinatorial); distinct_fingerprints may include label gauge",
        "action=regge_action_2d with ActionParameters (default S=kappa2*N2)",
        "MH=full ratio min(1, exp(-dS)*|L(g)|/|L(g')|)",
        "ci95=normal_approx_1.96_stderr across geometries (null when n_valid < 2)",
        "no equilibrium claim without autocorrelation diagnostics",
        "no continuum-limit claims",
    ]
    return IndependentEnsembleResult(
        config=cfg,
        geometries=geos,
        sigma=geos[0].sigma,
        P_ensemble=aggregate_series([g.P for g in geos]),
        Ds_ensemble=aggregate_series([list(g.Ds) for g in geos]),
        distinct_fingerprints=len(fps),
        distinct_iso_classes=len(isos),
        notes=notes,
    )
