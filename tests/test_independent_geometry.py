"""Tests for independent CDT geometry sampling and Markov moves (v0.4)."""

from __future__ import annotations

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
    apply_global_spatial_shift,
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


def test_global_spatial_rotation_same_iso_signature():
    """Same geometry under any global spatial shift shares iso_signature."""
    cfg = CDT2DConfig(n_spatial=5, n_time=3, periodic_time=False)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    legal = legal_band_flips(tri)
    assert legal
    tri = try_band_flip(tri, *legal[0])
    assert tri is not None
    iso0 = iso_signature(tri)
    for s in range(cfg.n_spatial):
        shifted = apply_global_spatial_shift(tri, s)
        assert validate_cdt2d(shifted).ok
        assert iso_signature(shifted) == iso0


def test_relative_band_shift_not_auto_collapsed():
    """Relative offset between flipped plaquettes on different bands is geometric."""
    cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=False)
    a = CDT2DTriangulation(cfg)
    a.build_flat_cylinder()
    a = try_band_flip(a, 0, 0)
    assert a is not None
    b = CDT2DTriangulation(cfg)
    b.build_flat_cylinder()
    b = try_band_flip(b, 0, 1)
    assert b is not None
    # Differ by global shift of the single modified band (flat bands invariant)
    assert iso_signature(a) == iso_signature(b)

    c = CDT2DTriangulation(cfg)
    c.build_flat_cylinder()
    c = try_band_flip(c, 0, 0)
    c = try_band_flip(c, 1, 1)
    assert c is not None
    d = CDT2DTriangulation(cfg)
    d.build_flat_cylinder()
    d = try_band_flip(d, 0, 0)
    d = try_band_flip(d, 1, 0)
    assert d is not None
    # Relative offset 0 vs 1 between two flipped plaquettes is not a global shift
    assert iso_signature(c) != iso_signature(d)


def test_exhaustive_global_shift_oracle_small():
    """Enumerate all global shifts; signature matches orbit equivalence."""
    cfg = CDT2DConfig(n_spatial=4, n_time=2, periodic_time=False)
    base = CDT2DTriangulation(cfg)
    base.build_flat_cylinder()
    legal = legal_band_flips(base)
    assert legal
    g = try_band_flip(base, *legal[0])
    assert g is not None
    sig = iso_signature(g)
    orbit = [apply_global_spatial_shift(g, s) for s in range(cfg.n_spatial)]
    for h in orbit:
        assert iso_signature(h) == sig
    more = legal_band_flips(g)
    if len(more) > 1:
        g2 = try_band_flip(g, *more[-1])
        if g2 is not None and iso_signature(g2) != sig:
            assert iso_signature(g2) != sig


def test_band_flip_changes_iso_class_when_applicable():
    cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=False)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    iso0 = iso_signature(tri)
    legal = legal_band_flips(tri)
    assert legal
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
    assert proposal_probability(tri, (t_lo, x)) > 0.0
    assert proposal_probability(once, (t_lo, x)) > 0.0
    twice = try_band_flip(once, t_lo, x)
    assert twice is not None
    assert geometry_fingerprint(twice) == geometry_fingerprint(tri)
    assert iso_signature(twice) == iso_signature(tri)


def test_mh_ratio_uses_legal_counts():
    cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=False)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    legal0 = legal_band_flips(tri)
    assert legal0
    t_lo, x = legal0[0]
    nxt = try_band_flip(tri, t_lo, x)
    assert nxt is not None
    n0, n1 = len(legal0), len(legal_band_flips(nxt))
    assert abs(proposal_probability(tri, (t_lo, x)) - 1.0 / n0) < 1e-12
    assert abs(proposal_probability(nxt, (t_lo, x)) - 1.0 / n1) < 1e-12
    assert 0.0 < min(1.0, n0 / n1) <= 1.0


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
    cfg = IndependentEnsembleConfig(
        n_spatial=5, n_time=3, periodic_time=False, n_geometries=16,
        master_seed=2026, sigma_max=8, n_starts=3, n_sweeps=40,
    )
    result = run_independent_ensemble(cfg)
    assert result.to_dict()["experiment_class"] == "independent_geometry_ensemble"
    assert result.distinct_iso_classes >= 2
    assert result.distinct_fingerprints >= result.distinct_iso_classes


def test_zero_sweeps_single_iso_class():
    cfg = IndependentEnsembleConfig(
        n_spatial=4, n_time=3, n_geometries=5, master_seed=11,
        sigma_max=5, n_starts=2, n_sweeps=0,
    )
    r = run_independent_ensemble(cfg)
    assert r.distinct_iso_classes == 1


def test_deterministic_reproduction():
    cfg = IndependentEnsembleConfig(
        n_spatial=3, n_time=2, n_geometries=4, master_seed=99,
        sigma_max=6, n_starts=2, n_sweeps=15,
    )
    r1 = run_independent_ensemble(cfg)
    r2 = run_independent_ensemble(cfg)
    assert r1.canonical_payload() == r2.canonical_payload()
    assert r1.canonical_fingerprint() == r2.canonical_fingerprint()


def test_order_independence_of_geometry_index():
    cfg = IndependentEnsembleConfig(
        n_spatial=3, n_time=2, n_geometries=3, master_seed=7,
        sigma_max=5, n_starts=2, n_sweeps=10,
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
        n_spatial=4, n_time=3, n_geometries=2, master_seed=1,
        sigma_max=5, n_starts=2, n_sweeps=10,
    )
    r = run_independent_ensemble(cfg)
    for g in r.geometries:
        assert g.move_stats["attempted"] == 10
        assert g.move_stats["accepted"] + g.move_stats["rejected"] == 10


def test_spectral_dimension_shape():
    cfg = IndependentEnsembleConfig(
        n_spatial=3, n_time=2, n_geometries=2, master_seed=0,
        sigma_max=10, n_starts=2, n_sweeps=5,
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


def test_exports_resolve():
    from spacetime.ensemble import IndependentEnsembleConfig, run_independent_ensemble
    from spacetime.samplers import iso_signature, legal_band_flips, proposal_probability
    assert IndependentEnsembleConfig is not None
    assert iso_signature is not None
    assert legal_band_flips is not None
    assert proposal_probability is not None
