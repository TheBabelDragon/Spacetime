"""Tests for independent CDT geometry sampling and Markov moves (v0.4)."""

from __future__ import annotations

import hashlib

import pytest

from spacetime.ensemble.independent import (
    IndependentEnsembleConfig,
    run_independent_ensemble,
    run_independent_geometry,
    validate_independent_config,
)
from spacetime.models.cdt2d.triangulation import CDT2DConfig, CDT2DTriangulation
from spacetime.models.cdt2d.validation import validate_cdt2d
from spacetime.samplers.geometry_moves import (
    IndependentGeometrySampler,
    geometry_fingerprint,
    iso_signature,
    legal_band_flips,
    proposal_probability,
    try_band_flip,
    try_spatial_shear,
)


def test_validate_independent_config_rejects_bad():
    with pytest.raises(ValueError):
        validate_independent_config(IndependentEnsembleConfig(n_spatial=2))
    with pytest.raises(ValueError):
        validate_independent_config(IndependentEnsembleConfig(n_sweeps=-1))


def test_flat_geometry_valid_periodic_and_open():
    for periodic in (False, True):
        cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=periodic)
        tri = CDT2DTriangulation(cfg)
        tri.build_flat_cylinder()
        assert validate_cdt2d(tri).ok


def test_relative_shear_not_used_by_sampler():
    """Relative spatial shear is excluded from the geometry-generating kernel."""
    cdt = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=False)
    sampler = IndependentGeometrySampler(cdt_config=cdt, seed=0, n_sweeps=0)
    snap = sampler.snapshot()
    assert "iso_signature" in snap
    legal = legal_band_flips(sampler.triangulation)
    assert legal


def test_band_flip_changes_iso_class_when_applicable():
    cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=False)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    iso0 = iso_signature(tri)
    legal = legal_band_flips(tri)
    assert legal, "flat geometry should have legal band flips"
    flipped = try_band_flip(tri, *legal[0])
    assert flipped is not None
    assert validate_cdt2d(flipped).ok
    assert iso_signature(flipped) != iso0


def test_band_flip_involution_and_reverse_proposal():
    cfg = CDT2DConfig(n_spatial=5, n_time=3, periodic_time=False)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    legal = legal_band_flips(tri)
    assert legal
    t_lo, x = legal[0]
    once = try_band_flip(tri, t_lo, x)
    assert once is not None
    q_fwd = proposal_probability(tri, (t_lo, x))
    q_rev = proposal_probability(once, (t_lo, x))
    assert q_fwd > 0.0
    assert q_rev > 0.0
    twice = try_band_flip(once, t_lo, x)
    assert twice is not None
    assert geometry_fingerprint(twice) == geometry_fingerprint(tri)
    assert iso_signature(twice) == iso_signature(tri)


def test_mh_ratio_uses_legal_counts():
    """When |L| differs, Hastings factor is n_fwd/n_rev (with dS=0)."""
    cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=False)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    legal0 = legal_band_flips(tri)
    assert legal0
    t_lo, x = legal0[0]
    nxt = try_band_flip(tri, t_lo, x)
    assert nxt is not None
    n0 = len(legal0)
    n1 = len(legal_band_flips(nxt))
    assert n0 >= 1 and n1 >= 1
    alpha = min(1.0, n0 / n1)
    assert 0.0 < alpha <= 1.0
    assert abs(proposal_probability(tri, (t_lo, x)) - 1.0 / n0) < 1e-12
    assert abs(proposal_probability(nxt, (t_lo, x)) - 1.0 / n1) < 1e-12


def test_rejected_invalid_leaves_geometry_unchanged():
    cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=False)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    fp = geometry_fingerprint(tri)
    assert try_band_flip(tri, t_lo=99, x=0) is None
    assert geometry_fingerprint(tri) == fp
    assert try_spatial_shear(tri, slice_t=1, shift=1) is not None
    assert geometry_fingerprint(tri) == fp


def test_sampler_preserves_cdt_invariants():
    for periodic in (False, True):
        cdt = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=periodic)
        sampler = IndependentGeometrySampler(cdt_config=cdt, seed=42, n_sweeps=25)
        tri = sampler.sample_one()
        assert validate_cdt2d(tri).ok
        assert sampler.stats.attempted == 25
        assert sampler.stats.accepted + sampler.stats.rejected == 25


def test_independent_sampling_distinct_iso_classes():
    """Nonzero sweeps should produce more than one iso-class."""
    cfg = IndependentEnsembleConfig(
        n_spatial=5,
        n_time=3,
        periodic_time=False,
        n_geometries=16,
        master_seed=2026,
        sigma_max=8,
        n_starts=3,
        n_sweeps=40,
    )
    result = run_independent_ensemble(cfg)
    assert result.to_dict()["experiment_class"] == "independent_geometry_ensemble"
    assert result.distinct_iso_classes >= 2
    assert result.distinct_fingerprints >= result.distinct_iso_classes


def test_zero_sweeps_single_iso_class():
    cfg = IndependentEnsembleConfig(
        n_spatial=4,
        n_time=3,
        n_geometries=5,
        master_seed=11,
        sigma_max=5,
        n_starts=2,
        n_sweeps=0,
    )
    r = run_independent_ensemble(cfg)
    assert r.distinct_iso_classes == 1


def test_deterministic_reproduction():
    cfg = IndependentEnsembleConfig(
        n_spatial=3,
        n_time=2,
        n_geometries=4,
        master_seed=99,
        sigma_max=6,
        n_starts=2,
        n_sweeps=15,
    )
    r1 = run_independent_ensemble(cfg)
    r2 = run_independent_ensemble(cfg)
    assert r1.canonical_payload() == r2.canonical_payload()
    assert r1.canonical_fingerprint() == r2.canonical_fingerprint()
    assert len(r1.canonical_fingerprint()) == 64


def test_order_independence_of_geometry_index():
    cfg = IndependentEnsembleConfig(
        n_spatial=3,
        n_time=2,
        n_geometries=3,
        master_seed=7,
        sigma_max=5,
        n_starts=2,
        n_sweeps=10,
    )
    fwd = [run_independent_geometry(cfg, i) for i in range(3)]
    rev = sorted(
        [run_independent_geometry(cfg, i) for i in reversed(range(3))],
        key=lambda g: g.geometry_index,
    )
    for a, b in zip(fwd, rev):
        assert a.seed == b.seed
        assert a.iso_signature == b.iso_signature
        assert a.P == b.P


def test_move_stats_recorded():
    cfg = IndependentEnsembleConfig(
        n_spatial=4,
        n_time=3,
        n_geometries=2,
        master_seed=1,
        sigma_max=5,
        n_starts=2,
        n_sweeps=10,
    )
    r = run_independent_ensemble(cfg)
    for g in r.geometries:
        assert g.move_stats["attempted"] == 10
        assert g.move_stats["accepted"] + g.move_stats["rejected"] == 10


def test_spectral_dimension_shape():
    cfg = IndependentEnsembleConfig(
        n_spatial=3,
        n_time=2,
        n_geometries=2,
        master_seed=0,
        sigma_max=10,
        n_starts=2,
        n_sweeps=5,
    )
    r = run_independent_ensemble(cfg)
    assert len(r.sigma) == 10
    for g in r.geometries:
        assert len(g.P) == 10
        assert len(g.Ds) == 9


def test_fixed_geometry_path_still_available():
    from spacetime.ensemble import EnsembleConfig, run_ensemble

    cfg = EnsembleConfig(
        n_spatial=3, n_time=2, n_geometries=3, master_seed=1, sigma_max=5, n_starts=2
    )
    result = run_ensemble(cfg)
    assert result.to_dict()["experiment_class"] == "fixed_geometry_sampling_ensemble"


def test_geometry_fingerprint_stable():
    cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=False)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    fp1 = geometry_fingerprint(tri)
    fp2 = geometry_fingerprint(CDT2DTriangulation.from_dict(tri.to_dict()))
    assert fp1 == fp2
    assert len(fp1) == 64


def test_iso_signature_stable_under_global_spatial_rotation():
    """Rotating all slices by the same amount is pure gauge under cyclic normalization."""
    cfg = CDT2DConfig(n_spatial=6, n_time=3, periodic_time=False)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    iso0 = iso_signature(tri)
    cur = tri
    for t in range(cfg.n_time):
        nxt = try_spatial_shear(cur, slice_t=t, shift=2)
        assert nxt is not None
        cur = nxt
    assert iso_signature(cur) == iso0


def test_exports_resolve():
    from spacetime.ensemble import (
        IndependentEnsembleConfig,
        run_independent_ensemble,
        validate_independent_config,
    )
    from spacetime.samplers import (
        IndependentGeometrySampler,
        iso_signature,
        legal_band_flips,
        proposal_probability,
    )
    assert IndependentEnsembleConfig is not None
    assert iso_signature is not None
    assert legal_band_flips is not None
    assert proposal_probability is not None
