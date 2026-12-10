"""Multi-chain statistical validation experiments over independent CDT geometry (v0.5).

Experiment class: ``statistical_geometry_ensemble``

Runs several independent Markov chains (distinct seeds), records per-step
geometry observables, applies configurable burn-in/thinning, and attaches
finite-run diagnostics (acceptance, IACT, ESS, split R-hat).

Non-claims
----------
Diagnostics are heuristics for finite runs. They do not prove equilibrium,
mixing, continuum limits, or independence of retained samples.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from spacetime.ensemble.config import LIMITS
from spacetime.ensemble.rng import geometry_seed
from spacetime.models.cdt2d.triangulation import CDT2DConfig
from spacetime.observables.geometry_obs import (
    OBSERVABLE_SCHEMA_VERSION,
    count_distinct_classes,
    measure_geometry,
    summarize_observable_traces,
)
from spacetime.samplers.geometry_moves import IndependentGeometrySampler
from spacetime.stats.diagnostics import (
    AcceptanceStats,
    acceptance_from_moves,
    apply_burn_in,
    multi_chain_diagnostics,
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
class StatisticalEnsembleConfig:
    """Configuration for multi-chain statistical geometry experiments."""

    n_spatial: int = 4
    n_time: int = 3
    periodic_time: bool = False
    n_chains: int = 2
    master_seed: int = 0
    n_steps: int = 100
    burn_in: int = 20
    thin: int = 1
    primary_observable: str = "crossed_plaquette_fraction"
    schema_version: str = "statistical-ensemble/v1"
    algorithm_version: str = "cdt2d-bandflip+stats/0.5.0"
    engine_version: str = "0.5.0"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "n_spatial": self.n_spatial,
            "n_time": self.n_time,
            "periodic_time": self.periodic_time,
            "n_chains": self.n_chains,
            "master_seed": self.master_seed,
            "n_steps": self.n_steps,
            "burn_in": self.burn_in,
            "thin": self.thin,
            "primary_observable": self.primary_observable,
            "schema_version": self.schema_version,
            "algorithm_version": self.algorithm_version,
            "engine_version": self.engine_version,
        }


def validate_statistical_config(cfg: StatisticalEnsembleConfig) -> StatisticalEnsembleConfig:
    def _req(name: str, value: int, lo: int, hi: int) -> None:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{name} must be a finite integer")
        if value < lo or value > hi:
            raise ValueError(f"{name} must be in [{lo}, {hi}], got {value}")

    _req("n_spatial", cfg.n_spatial, *LIMITS["n_spatial"])
    _req("n_time", cfg.n_time, *LIMITS["n_time"])
    _req("n_chains", cfg.n_chains, 1, 64)
    _req("master_seed", cfg.master_seed, *LIMITS["master_seed"])
    _req("n_steps", cfg.n_steps, 1, 100_000)
    _req("burn_in", cfg.burn_in, 0, 50_000)
    _req("thin", cfg.thin, 1, 1000)
    if cfg.burn_in >= cfg.n_steps:
        raise ValueError("burn_in must be < n_steps")
    if not isinstance(cfg.periodic_time, bool):
        raise ValueError("periodic_time must be a boolean")
    if not isinstance(cfg.primary_observable, str) or not cfg.primary_observable:
        raise ValueError("primary_observable must be a non-empty string")
    return cfg


@dataclass
class ChainRecord:
    chain_id: int
    seed: int
    n_steps: int
    move_stats: dict
    raw_primary: List[float]
    retained_primary: List[float]
    raw_iso_signatures: List[str]
    retained_iso_signatures: List[str]
    raw_traces: Dict[str, List[Any]]
    retained_traces: Dict[str, List[Any]]

    def to_dict(self) -> dict:
        return {
            "chain_id": self.chain_id,
            "seed": self.seed,
            "n_steps": self.n_steps,
            "move_stats": self.move_stats,
            "raw_primary": self.raw_primary,
            "retained_primary": self.retained_primary,
            "raw_iso_signatures": self.raw_iso_signatures,
            "retained_iso_signatures": self.retained_iso_signatures,
            "raw_traces": self.raw_traces,
            "retained_traces": self.retained_traces,
            "n_raw": len(self.raw_primary),
            "n_retained": len(self.retained_primary),
        }


@dataclass
class StatisticalEnsembleResult:
    config: StatisticalEnsembleConfig
    chains: List[ChainRecord]
    diagnostics: Dict[str, Any]
    observable_summaries: Dict[str, Any]
    distinct_iso_classes_retained: int
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return _json_safe(
            {
                "format": "spacetime-statistical-manifest/v1",
                "source": "python",
                "experiment_class": "statistical_geometry_ensemble",
                "config": self.config.to_dict(),
                "observable_schema_version": OBSERVABLE_SCHEMA_VERSION,
                "notes": self.notes,
                "diagnostics": self.diagnostics,
                "observable_summaries": self.observable_summaries,
                "distinct_iso_classes_retained": self.distinct_iso_classes_retained,
                "chains": [c.to_dict() for c in self.chains],
                "n_chains": len(self.chains),
            }
        )

    def to_json(self, *, indent: Optional[int] = 2) -> str:
        return json.dumps(
            self.to_dict(), sort_keys=True, indent=indent, allow_nan=False
        )

    def canonical_payload(self) -> str:
        payload = self.to_dict()
        return json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)

    def canonical_fingerprint(self) -> str:
        return hashlib.sha256(self.canonical_payload().encode("utf-8")).hexdigest()


def run_statistical_chain(
    cfg: StatisticalEnsembleConfig,
    chain_id: int,
) -> ChainRecord:
    """Run one chain: record n_steps states (1 initial + n_steps-1 updates).

    n_recorded_states = n_steps; n_attempted_updates = n_steps - 1.
    invalid proposals are counted inside rejected (accepted + rejected == attempted).
    """
    seed = geometry_seed(cfg.master_seed, chain_id)
    cdt = CDT2DConfig(
        n_spatial=cfg.n_spatial,
        n_time=cfg.n_time,
        periodic_time=cfg.periodic_time,
    )
    sampler = IndependentGeometrySampler(
        cdt_config=cdt,
        seed=seed,
        n_sweeps=0,
    )
    raw_traces: Dict[str, List[Any]] = {}
    primary: List[float] = []
    iso_sigs: List[str] = []

    def _record(tri) -> None:
        m = measure_geometry(tri)
        for name, val in m["by_name"].items():
            raw_traces.setdefault(name, []).append(val)
        if cfg.primary_observable not in m["by_name"]:
            raise KeyError(
                f"primary_observable {cfg.primary_observable!r} not in measured set"
            )
        pval = m["by_name"][cfg.primary_observable]
        primary.append(float(pval))
        iso_sigs.append(str(m["by_name"].get("iso_signature", "")))

    _record(sampler.triangulation)
    n_attempted_updates = cfg.n_steps - 1
    for _ in range(n_attempted_updates):
        sampler.step()
        _record(sampler.triangulation)

    retained_primary = apply_burn_in(primary, cfg.burn_in, cfg.thin)
    retained_iso = apply_burn_in(iso_sigs, cfg.burn_in, cfg.thin)
    retained_traces: Dict[str, List[Any]] = {
        k: apply_burn_in(v, cfg.burn_in, cfg.thin) for k, v in raw_traces.items()
    }
    move_stats = sampler.stats.to_dict()
    move_stats["n_recorded_states"] = len(primary)
    move_stats["n_attempted_updates"] = n_attempted_updates
    move_stats["note"] = (
        "accepted + rejected == attempted; invalid is a subset of rejected"
    )
    return ChainRecord(
        chain_id=chain_id,
        seed=seed,
        n_steps=cfg.n_steps,
        move_stats=move_stats,
        raw_primary=primary,
        retained_primary=retained_primary,
        raw_iso_signatures=iso_sigs,
        retained_iso_signatures=retained_iso,
        raw_traces=raw_traces,
        retained_traces=retained_traces,
    )


def run_statistical_ensemble(
    cfg: StatisticalEnsembleConfig,
) -> StatisticalEnsembleResult:
    cfg = validate_statistical_config(cfg)
    chains = [run_statistical_chain(cfg, i) for i in range(cfg.n_chains)]
    acceptances = [
        acceptance_from_moves(
            attempted=c.move_stats["attempted"],
            accepted=c.move_stats["accepted"],
            rejected=c.move_stats["rejected"],
            invalid=c.move_stats.get("invalid", 0),
        )
        for c in chains
    ]
    diag = multi_chain_diagnostics(
        [c.raw_primary for c in chains],
        seeds=[c.seed for c in chains],
        acceptances=acceptances,
        burn_in=cfg.burn_in,
        thin=cfg.thin,
    )
    merged_retained: Dict[str, List[float]] = {}
    all_iso: List[str] = []
    for c in chains:
        all_iso.extend(c.retained_iso_signatures)
        for name, series in c.retained_traces.items():
            if series and isinstance(series[0], (int, float)):
                merged_retained.setdefault(name, []).extend(float(v) for v in series)
    summaries = summarize_observable_traces(merged_retained)
    notes = [
        "source=python authoritative engine",
        "experiment_class=statistical_geometry_ensemble",
        "geometry=Markov-evolved via band-flip MH only",
        "diagnostics=finite_run_heuristics",
        "no equilibrium claim",
        "no continuum-limit claims",
        "raw_vs_retained samples distinguished",
        "primary_default=crossed_plaquette_fraction",
    ]
    return StatisticalEnsembleResult(
        config=cfg,
        chains=chains,
        diagnostics=diag,
        observable_summaries=summaries,
        distinct_iso_classes_retained=count_distinct_classes(all_iso),
        notes=notes,
    )
