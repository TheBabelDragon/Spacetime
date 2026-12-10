"""Tests for v0.5 statistical diagnostics and multi-chain experiments."""

from __future__ import annotations

import json
import math

import pytest

from spacetime.ensemble.statistical import (
    StatisticalEnsembleConfig,
    run_statistical_ensemble,
    validate_statistical_config,
)
from spacetime.models.cdt2d.triangulation import CDT2DConfig, CDT2DTriangulation
from spacetime.observables.geometry_obs import (
    count_distinct_classes,
    measure_geometry,
    obs_triangle_count,
    obs_vertex_count,
)
from spacetime.stats.diagnostics import (
    acceptance_from_moves,
    apply_burn_in,
    estimate_ess,
    estimate_integrated_autocorr_time,
    multi_chain_diagnostics,
    split_rhat,
    summarize_series,
)


def test_apply_burn_in_and_thin():
    series = list(range(20))
    assert apply_burn_in(series, burn_in=5, thin=1) == list(range(5, 20))
    assert apply_burn_in(series, burn_in=5, thin=2) == list(range(5, 20, 2))
    assert apply_burn_in(series, burn_in=20, thin=1) == []
    with pytest.raises(ValueError):
        apply_burn_in(series, burn_in=-1)
    with pytest.raises(ValueError):
        apply_burn_in(series, burn_in=0, thin=0)


def test_acceptance_accounting():
    acc = acceptance_from_moves(attempted=10, accepted=4, rejected=6, invalid=1)
    assert acc.acceptance_rate == pytest.approx(0.4)
    d = acc.to_dict()
    assert d["attempted"] == 10
    with pytest.raises(ValueError):
        acceptance_from_moves(attempted=5, accepted=3, rejected=1)


def test_autocorr_short_and_constant():
    short = estimate_integrated_autocorr_time([1.0, 2.0])
    assert not short.reliable
    assert short.reason == "series_too_short"
    const = estimate_integrated_autocorr_time([3.0] * 50)
    assert not const.reliable
    assert const.reason == "constant_or_zero_variance"


def test_ess_on_independent_noise():
    # Uncorrelated synthetic series: IACT near 1, ESS near n
    n = 200
    # Deterministic pseudo-noise (no RNG dependency)
    series = [((i * 47) % 97) / 97.0 for i in range(n)]
    ess = estimate_ess(series)
    assert ess.reliable
    assert ess.ess is not None
    assert ess.ess <= n
    assert ess.ess > n * 0.2  # loose lower bound for weakly correlated series


def test_ess_on_highly_correlated():
    # Random-walk-like: high autocorrelation
    x = [0.0]
    for i in range(199):
        x.append(x[-1] + (1.0 if i % 2 == 0 else -0.5))
    ess = estimate_ess(x)
    assert ess.reliable
    assert ess.tau_int is not None
    assert ess.tau_int > 1.5
    assert ess.ess is not None
    assert ess.ess < len(x) * 0.9


def test_split_rhat_identical_chains():
    base = [float(i % 5) for i in range(40)]
    chains = [list(base), list(base), list(base)]
    r = split_rhat(chains)
    assert r.reliable
    assert r.rhat is not None
    assert r.rhat == pytest.approx(1.0, abs=0.05)


def test_split_rhat_divergent_chains():
    a = [0.0] * 40
    b = [10.0] * 40
    r = split_rhat([a, b])
    # Within variance zero, between nonzero → unreliable or large rhat
    if r.reliable:
        assert r.rhat is not None
        assert r.rhat > 1.5
    else:
        assert r.reason in (
            "zero_within_variance_nonzero_between",
            "series_too_short",
        )


def test_split_rhat_need_two_chains():
    r = split_rhat([[1.0, 2.0, 3.0, 4.0]])
    assert not r.reliable
    assert r.reason == "need_at_least_two_chains"


def test_multi_chain_diagnostics_status():
    chains = [
        [float((i + k) % 7) for i in range(30)]
        for k in range(3)
    ]
    seeds = [1, 2, 3]
    accs = [acceptance_from_moves(20, 10, 10) for _ in range(3)]
    out = multi_chain_diagnostics(
        chains, seeds=seeds, acceptances=accs, burn_in=5, thin=1
    )
    assert out["n_chains"] == 3
    assert out["burn_in"] == 5
    assert len(out["per_chain"]) == 3
    assert out["per_chain"][0]["n_retained"] == 25
    assert "status" in out
    assert out["status"] in ("ok", "unreliable", "divergent", "insufficient_data")


def test_geometry_observables_flat():
    cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=False)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    m = measure_geometry(tri)
    assert m["by_name"]["spatial_extent"] == 4
    assert m["by_name"]["temporal_extent"] == 3
    assert m["by_name"]["vertex_count"] == 12
    # Flat cylinder: 2 triangles per spatial edge per time-gap, 2 gaps → 16
    assert m["by_name"]["triangle_count"] == obs_triangle_count(tri)["value"]
    assert m["by_name"]["vertex_count"] == obs_vertex_count(tri)["value"]


def test_count_distinct_classes():
    assert count_distinct_classes(["a", "b", "a"]) == 2


def test_validate_statistical_config():
    with pytest.raises(ValueError):
        validate_statistical_config(StatisticalEnsembleConfig(n_spatial=2))
    with pytest.raises(ValueError):
        validate_statistical_config(
            StatisticalEnsembleConfig(n_steps=10, burn_in=10)
        )


def test_statistical_ensemble_reproducible():
    cfg = StatisticalEnsembleConfig(
        n_spatial=3,
        n_time=2,
        n_chains=2,
        master_seed=42,
        n_steps=30,
        burn_in=5,
        thin=1,
    )
    r1 = run_statistical_ensemble(cfg)
    r2 = run_statistical_ensemble(cfg)
    assert r1.canonical_payload() == r2.canonical_payload()
    assert r1.canonical_fingerprint() == r2.canonical_fingerprint()
    assert len(r1.canonical_fingerprint()) == 64


def test_statistical_ensemble_raw_vs_retained():
    cfg = StatisticalEnsembleConfig(
        n_spatial=3,
        n_time=2,
        n_chains=2,
        master_seed=1,
        n_steps=20,
        burn_in=5,
        thin=2,
    )
    result = run_statistical_ensemble(cfg)
    assert result.to_dict()["experiment_class"] == "statistical_geometry_ensemble"
    for c in result.chains:
        assert c.n_steps == 20
        assert len(c.raw_primary) == 20
        expected_retained = apply_burn_in(c.raw_primary, 5, 2)
        assert c.retained_primary == expected_retained
        assert c.move_stats["attempted"] == c.move_stats["accepted"] + c.move_stats["rejected"]


def test_statistical_json_schema_roundtrip():
    cfg = StatisticalEnsembleConfig(
        n_spatial=3,
        n_time=2,
        n_chains=2,
        master_seed=7,
        n_steps=15,
        burn_in=3,
    )
    result = run_statistical_ensemble(cfg)
    blob = result.to_json()
    data = json.loads(blob)
    assert data["format"] == "spacetime-statistical-manifest/v1"
    assert data["n_chains"] == 2
    assert "diagnostics" in data
    assert "rhat" in data["diagnostics"]
    assert "per_chain" in data["diagnostics"]
    assert "observable_summaries" in data
    # Ensure no NaN leaked
    assert "NaN" not in blob


def test_independent_seed_chains_differ():
    cfg = StatisticalEnsembleConfig(
        n_spatial=4,
        n_time=3,
        n_chains=2,
        master_seed=99,
        n_steps=40,
        burn_in=5,
    )
    result = run_statistical_ensemble(cfg)
    assert result.chains[0].seed != result.chains[1].seed
    # Primary series need not be identical across seeds
    assert isinstance(result.diagnostics["status"], str)


def test_summarize_series_empty():
    s = summarize_series([])
    assert s["n"] == 0
    assert s["mean"] is None


def test_fixed_and_independent_still_importable():
    from spacetime.ensemble import (
        EnsembleConfig,
        IndependentEnsembleConfig,
        run_ensemble,
        run_independent_ensemble,
    )

    r = run_ensemble(
        EnsembleConfig(
            n_spatial=3, n_time=2, n_geometries=2, master_seed=0, sigma_max=4, n_starts=2
        )
    )
    assert r.to_dict()["experiment_class"] == "fixed_geometry_sampling_ensemble"
    ri = run_independent_ensemble(
        IndependentEnsembleConfig(
            n_spatial=3,
            n_time=2,
            n_geometries=2,
            master_seed=0,
            sigma_max=4,
            n_starts=2,
            n_sweeps=5,
        )
    )
    assert ri.to_dict()["experiment_class"] == "independent_geometry_ensemble"


def test_crossed_plaquette_computed_and_changes():
    """Crossed-plaquette observables are computed from band codes and change under flips."""
    cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=False)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    m0 = measure_geometry(tri)
    assert m0["by_name"]["crossed_plaquette_count"] == 0
    assert m0["by_name"]["crossed_plaquette_fraction"] == 0.0
    assert m0["by_name"]["triangle_count"] == 16  # invariant

    from spacetime.samplers.geometry_moves import IndependentGeometrySampler

    sampler = IndependentGeometrySampler(cdt_config=cfg, seed=7, n_sweeps=0)
    vals = []
    for _ in range(30):
        sampler.step()
        vals.append(measure_geometry(sampler.triangulation)["by_name"]["crossed_plaquette_fraction"])
    assert any(v != 0.0 for v in vals), "fraction should change under valid flips"
    # Reproducible for identical seed
    s2 = IndependentGeometrySampler(cdt_config=cfg, seed=7, n_sweeps=0)
    vals2 = []
    for _ in range(30):
        s2.step()
        vals2.append(measure_geometry(s2.triangulation)["by_name"]["crossed_plaquette_fraction"])
    assert vals == vals2


def test_constant_observable_unsuitable_for_iact():
    series = [4.0] * 40
    ac = estimate_integrated_autocorr_time(series)
    assert not ac.reliable
    assert ac.reason == "constant_or_zero_variance"
    ess = estimate_ess(series)
    assert not ess.reliable


def test_nonconstant_primary_diagnostics():
    """With variation and enough samples, diagnostics can be reliable (heuristic only)."""
    n = 64
    # Mild positive autocorrelation
    series = []
    x = 0.0
    for i in range(n):
        x = 0.7 * x + 0.3 * ((i * 17) % 11) / 11.0
        series.append(x)
    ac = estimate_integrated_autocorr_time(series)
    assert ac.reliable
    assert ac.tau_int is not None and ac.tau_int >= 1.0
    ess = estimate_ess(series)
    assert ess.reliable
    assert ess.ess is not None and ess.ess <= n


def test_iact_independent_reference():
    """Near-independent series: tau_int close to 1."""
    n = 100
    series = [((i * 31) % 101) / 101.0 for i in range(n)]
    ac = estimate_integrated_autocorr_time(series)
    assert ac.reliable
    assert ac.tau_int is not None
    assert 0.5 <= ac.tau_int <= 3.0


def test_iact_positively_correlated_reference():
    x = [0.0]
    for i in range(99):
        x.append(0.8 * x[-1] + 0.2 * ((i * 13) % 7) / 7.0)
    ac = estimate_integrated_autocorr_time(x)
    assert ac.reliable
    assert ac.tau_int is not None and ac.tau_int > 1.5


def test_iact_negatively_correlated_reference():
    # Alternating sign tends to produce negative lag-1 autocorr → early stop
    series = [1.0 if i % 2 == 0 else -1.0 for i in range(80)]
    ac = estimate_integrated_autocorr_time(series)
    # May be reliable with small tau or stop early
    assert ac.n == 80
    if ac.reliable:
        assert ac.tau_int is not None and ac.tau_int < 5.0


def test_iact_rejects_nonfinite():
    with pytest.raises(ValueError):
        estimate_integrated_autocorr_time([1.0, float("nan"), 2.0])
    with pytest.raises(ValueError):
        estimate_integrated_autocorr_time([1.0, float("inf")])


def test_split_rhat_stuck_identical_constant():
    chains = [[5.0] * 20, [5.0] * 20]
    r = split_rhat(chains)
    assert not r.reliable
    assert r.reason == "all_chains_constant_identical"


def test_split_rhat_shifted_chains():
    a = [float(i) for i in range(40)]
    b = [float(i) + 50.0 for i in range(40)]
    r = split_rhat([a, b])
    # Different means → large between variance
    if r.reliable:
        assert r.rhat is not None and r.rhat > 1.2
    else:
        assert r.reason  # any explicit reason


def test_split_rhat_short_chains():
    r = split_rhat([[1.0, 2.0], [3.0, 4.0]])
    assert not r.reliable
    assert r.reason == "series_too_short"


def test_default_primary_is_crossed_fraction():
    cfg = StatisticalEnsembleConfig()
    assert cfg.primary_observable == "crossed_plaquette_fraction"


def test_move_accounting_fields():
    cfg = StatisticalEnsembleConfig(
        n_spatial=3, n_time=2, n_chains=1, master_seed=0, n_steps=12, burn_in=2
    )
    result = run_statistical_ensemble(cfg)
    c = result.chains[0]
    assert c.move_stats["n_recorded_states"] == 12
    assert c.move_stats["n_attempted_updates"] == 11
    assert c.move_stats["attempted"] == c.move_stats["accepted"] + c.move_stats["rejected"]
    assert c.move_stats.get("invalid", 0) <= c.move_stats["rejected"]
