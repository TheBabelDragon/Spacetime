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
    MIN_N_OVER_TAU,
    MIN_RELIABLE_N,
    acceptance_from_moves,
    apply_burn_in,
    estimate_ess,
    estimate_integrated_autocorr_time,
    multi_chain_diagnostics,
    split_rhat,
    summarize_series,
)


def _lcg(seed: int, n: int) -> list[float]:
    """Deterministic LCG in (0, 1) for reproducible reference sequences."""
    x = seed % 2147483647
    if x <= 0:
        x = 1
    out = []
    for _ in range(n):
        x = (1103515245 * x + 12345) % 2147483647
        out.append(x / 2147483647.0)
    return out


def _ar1(seed: int, n: int, phi: float) -> list[float]:
    """AR(1): x_t = phi * x_{t-1} + eps_t with centered unit-scale noise."""
    eps = [e - 0.5 for e in _lcg(seed, n)]
    x = [eps[0]]
    for t in range(1, n):
        x.append(phi * x[-1] + eps[t])
    return x


def _manual_biased_iact(series: list[float]) -> float:
    """Independently recompute biased 1/n IACT with initial-positive truncation."""
    n = len(series)
    mu = sum(series) / n

    def gamma(lag: int) -> float:
        s = 0.0
        for i in range(n - lag):
            s += (series[i] - mu) * (series[i + lag] - mu)
        return s / n

    g0 = gamma(0)
    if g0 <= 0:
        return float("nan")
    lag_sum = 0.0
    max_lag = max(1, n // 4)
    for lag in range(1, max_lag + 1):
        rho = gamma(lag) / g0
        if not math.isfinite(rho) or rho <= 0.0:
            break
        lag_sum += rho
    return 1.0 + 2.0 * lag_sum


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
    n = 200
    series = [((i * 47) % 97) / 97.0 for i in range(n)]
    ess = estimate_ess(series)
    assert ess.reliable
    assert ess.ess is not None
    assert ess.ess <= n
    assert ess.ess > n * 0.2


def test_ess_on_highly_correlated():
    x = [0.0]
    for i in range(199):
        x.append(x[-1] + (1.0 if i % 2 == 0 else -0.5))
    ess = estimate_ess(x)
    assert ess.tau_int is not None
    assert ess.tau_int > 1.5
    assert ess.n_over_tau is not None
    if ess.reliable:
        assert ess.ess is not None
        assert ess.ess < len(x) * 0.9
    else:
        assert ess.reason == "low_information_relative_to_iact"


def test_split_rhat_identical_chains():
    base = [float(i % 5) for i in range(40)]
    chains = [list(base), list(base), list(base)]
    r = split_rhat(chains)
    assert r.reliable
    assert r.rhat is not None
    assert r.bounded_at_one is False
    assert r.rhat == pytest.approx(1.0, abs=0.05)


def test_split_rhat_divergent_chains():
    a = [0.0] * 40
    b = [10.0] * 40
    r = split_rhat([a, b])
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
    chains = [[float((i + k) % 7) for i in range(30)] for k in range(3)]
    seeds = [1, 2, 3]
    accs = [acceptance_from_moves(20, 10, 10) for _ in range(3)]
    out = multi_chain_diagnostics(
        chains, seeds=seeds, acceptances=accs, burn_in=5, thin=1
    )
    assert out["n_chains"] == 3
    assert out["burn_in"] == 5
    assert len(out["per_chain"]) == 3
    assert out["per_chain"][0]["n_retained"] == 25
    assert out["status"] in ("ok", "unreliable", "divergent", "insufficient_data")
    assert out["rhat"]["bounded_at_one"] is False


def test_geometry_observables_flat():
    cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=False)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    m = measure_geometry(tri)
    assert m["by_name"]["spatial_extent"] == 4
    assert m["by_name"]["temporal_extent"] == 3
    assert m["by_name"]["vertex_count"] == 12
    assert m["by_name"]["triangle_count"] == obs_triangle_count(tri)["value"]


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
        n_spatial=3, n_time=2, n_chains=2, master_seed=42, n_steps=30, burn_in=5, thin=1,
    )
    r1 = run_statistical_ensemble(cfg)
    r2 = run_statistical_ensemble(cfg)
    assert r1.canonical_payload() == r2.canonical_payload()
    assert r1.canonical_fingerprint() == r2.canonical_fingerprint()


def test_statistical_ensemble_raw_vs_retained():
    cfg = StatisticalEnsembleConfig(
        n_spatial=3, n_time=2, n_chains=2, master_seed=1, n_steps=20, burn_in=5, thin=2,
    )
    result = run_statistical_ensemble(cfg)
    assert result.to_dict()["experiment_class"] == "statistical_geometry_ensemble"
    for c in result.chains:
        assert len(c.raw_primary) == 20
        assert c.retained_primary == apply_burn_in(c.raw_primary, 5, 2)
        assert c.move_stats["attempted"] == c.move_stats["accepted"] + c.move_stats["rejected"]


def test_statistical_json_schema_roundtrip():
    cfg = StatisticalEnsembleConfig(
        n_spatial=3, n_time=2, n_chains=2, master_seed=7, n_steps=15, burn_in=3,
    )
    result = run_statistical_ensemble(cfg)
    blob = result.to_json()
    data = json.loads(blob)
    assert data["format"] == "spacetime-statistical-manifest/v1"
    assert data["diagnostics"]["rhat"]["bounded_at_one"] is False
    for pc in data["diagnostics"]["per_chain"]:
        assert "n_over_tau" in pc["autocorr"]
        assert "computable" in pc["autocorr"]
    assert "NaN" not in blob


def test_independent_seed_chains_differ():
    cfg = StatisticalEnsembleConfig(
        n_spatial=4, n_time=3, n_chains=2, master_seed=99, n_steps=40, burn_in=5,
    )
    result = run_statistical_ensemble(cfg)
    assert result.chains[0].seed != result.chains[1].seed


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
            n_spatial=3, n_time=2, n_geometries=2, master_seed=0, sigma_max=4, n_starts=2, n_sweeps=5,
        )
    )
    assert ri.to_dict()["experiment_class"] == "independent_geometry_ensemble"


def test_crossed_plaquette_computed_and_changes():
    cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=False)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    m0 = measure_geometry(tri)
    assert m0["by_name"]["crossed_plaquette_count"] == 0
    from spacetime.samplers.geometry_moves import IndependentGeometrySampler
    sampler = IndependentGeometrySampler(cdt_config=cfg, seed=7, n_sweeps=0)
    vals = []
    for _ in range(30):
        sampler.step()
        vals.append(measure_geometry(sampler.triangulation)["by_name"]["crossed_plaquette_fraction"])
    assert any(v != 0.0 for v in vals)


def test_constant_observable_unsuitable_for_iact():
    ac = estimate_integrated_autocorr_time([4.0] * 40)
    assert not ac.reliable
    assert ac.reason == "constant_or_zero_variance"


def test_nonconstant_primary_diagnostics():
    n = 64
    series = []
    x = 0.0
    for i in range(n):
        x = 0.7 * x + 0.3 * ((i * 17) % 11) / 11.0
        series.append(x)
    ac = estimate_integrated_autocorr_time(series)
    assert ac.computable
    assert ac.tau_int is not None and ac.tau_int >= 1.0


def test_iact_independent_reference():
    """Seeded near-independent noise: IACT near 1, matches independent recomputation."""
    series = _lcg(seed=42, n=200)
    ac = estimate_integrated_autocorr_time(series)
    manual = _manual_biased_iact(series)
    assert ac.computable
    assert ac.tau_int is not None
    assert abs(ac.tau_int - manual) < 1e-9
    assert ac.n_over_tau is not None
    assert ac.n_over_tau == pytest.approx(ac.n / ac.tau_int)
    assert ac.tau_int < 5.0
    if ac.n_over_tau >= MIN_N_OVER_TAU and ac.n >= MIN_RELIABLE_N:
        assert ac.reliable
        assert ac.reason == "ok"


def test_iact_positively_correlated_reference():
    """Strongly positively correlated AR(1): elevated tau_int, matches manual."""
    series = _ar1(seed=7, n=300, phi=0.85)
    ac = estimate_integrated_autocorr_time(series)
    manual = _manual_biased_iact(series)
    assert ac.computable
    assert ac.tau_int is not None
    assert abs(ac.tau_int - manual) < 1e-9
    assert ac.tau_int > 2.0
    assert ac.n_over_tau is not None


def test_iact_negatively_correlated_reference():
    """Negatively correlated AR(1): tau_int matches independent recomputation."""
    series = _ar1(seed=99, n=200, phi=-0.6)
    ac = estimate_integrated_autocorr_time(series)
    manual = _manual_biased_iact(series)
    assert ac.computable
    assert ac.tau_int is not None
    assert abs(ac.tau_int - manual) < 1e-9
    assert ac.tau_int >= 1.0


def test_iact_rejects_nonfinite():
    with pytest.raises(ValueError):
        estimate_integrated_autocorr_time([1.0, float("nan"), 2.0])
    with pytest.raises(ValueError):
        estimate_integrated_autocorr_time([1.0, float("inf")])


def test_split_rhat_stuck_identical_constant():
    r = split_rhat([[5.0] * 20, [5.0] * 20])
    assert not r.reliable
    assert r.reason == "all_chains_constant_identical"
    assert r.rhat is None


def test_split_rhat_shifted_chains():
    a = [float(i) for i in range(40)]
    b = [float(i) + 50.0 for i in range(40)]
    r = split_rhat([a, b])
    if r.reliable:
        assert r.rhat is not None and r.rhat > 1.2


def test_split_rhat_short_chains():
    r = split_rhat([[1.0, 2.0], [3.0, 4.0]])
    assert not r.reliable
    assert r.reason == "series_too_short"


def test_default_primary_is_crossed_fraction():
    assert StatisticalEnsembleConfig().primary_observable == "crossed_plaquette_fraction"


def test_move_accounting_fields():
    cfg = StatisticalEnsembleConfig(
        n_spatial=3, n_time=2, n_chains=1, master_seed=0, n_steps=12, burn_in=2
    )
    result = run_statistical_ensemble(cfg)
    c = result.chains[0]
    assert c.move_stats["n_recorded_states"] == 12
    assert c.move_stats["n_attempted_updates"] == 11
    assert c.move_stats["attempted"] == c.move_stats["accepted"] + c.move_stats["rejected"]


def test_iact_low_information_despite_nominal_n():
    """Fixture guaranteed n_over_tau < MIN_N_OVER_TAU → unreliable low-info."""
    series = _ar1(seed=3, n=60, phi=0.99)
    ac = estimate_integrated_autocorr_time(series)
    assert ac.n >= MIN_RELIABLE_N
    assert ac.computable is True
    assert ac.tau_int is not None
    assert ac.n_over_tau is not None
    assert ac.n_over_tau < MIN_N_OVER_TAU, (
        f"fixture n_over_tau={ac.n_over_tau} expected < {MIN_N_OVER_TAU}"
    )
    assert not ac.reliable
    assert ac.reason == "low_information_relative_to_iact"
    ess = estimate_ess(series)
    assert not ess.reliable
    assert ess.reason == "low_information_relative_to_iact"


def test_split_rhat_identical_nonconstant_and_metadata():
    base = [math.sin(i / 3.0) + 0.1 * (i % 7) for i in range(60)]
    r = split_rhat([list(base), list(base)])
    assert r.reliable
    assert r.rhat is not None
    assert r.bounded_at_one is False
    assert abs(r.rhat - 1.0) < 0.08
    assert r.to_dict()["bounded_at_one"] is False


def test_split_rhat_stuck_constant_not_one():
    r = split_rhat([[5.0] * 40, [5.0] * 40])
    assert not r.reliable
    assert r.reason == "all_chains_constant_identical"
    assert r.rhat is None
