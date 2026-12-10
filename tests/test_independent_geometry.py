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
    try_band_flip,
    try_spatial_shear,
)


def test_validate_independent_config_rejects_bad():
    with pytest.raises(ValueError):
        validate_independent_config(IndependentEnsembleConfig(n_spatial=2))
    with pytest.raises(ValueError):
        validate_independent_config(IndependentEnsembleConfig(n_sweeps=-1))
    with pytest.raises(ValueError):
        validate_independent_config(IndependentEnsembleConfig(shear_probability=1.5))


def test_flat_geometry_valid():
    cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=False)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    assert validate_cdt2d(tri).ok


def test_spatial_shear_preserves_validity():
    cfg = CDT2DConfig(n_spatial=5, n_time=4, periodic_time=True)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    fp0 = geometry_fingerprint(tri)
    sheared = try_spatial_shear(tri, slice_t=1, shift=2)
    assert sheared is not None
    assert validate_cdt2d(sheared).ok
    assert geometry_fingerprint(sheared) != fp0


def test_spatial_shear_zero_is_noop_none():
    cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=False)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    assert try_spatial_shear(tri, slice_t=1, shift=0) is None
    assert try_spatial_shear(tri, slice_t=1, shift=4) is None


def test_band_flip_roundtrip_or_identity():
    cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=False)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    result = try_band_flip(tri, t_lo=0, x=0)
    if result is not None:
        assert validate_cdt2d(result).ok
        result2 = try_band_flip(result, t_lo=0, x=0)
        if result2 is not None:
            assert validate_cdt2d(result2).ok


def test_sampler_produces_valid_geometry():
    cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=False)
    sampler = IndependentGeometrySampler(cdt_config=cfg, seed=42, n_sweeps=20)
    tri = sampler.sample_one()
    assert validate_cdt2d(tri).ok
    assert sampler.stats.attempted == 20


def test_independent_sampling_can_differ():
    """With enough sweeps and shears, distinct fingerprints are possible."""
    cfg = IndependentEnsembleConfig(
        n_spatial=5,
        n_time=4,
        periodic_time=True,
        n_geometries=12,
        master_seed=2026,
        sigma_max=8,
        n_starts=3,
        n_sweeps=30,
        shear_probability=0.8,
    )
    result = run_independent_ensemble(cfg)
    assert result.to_dict()["experiment_class"] == "independent_geometry_ensemble"
    assert result.distinct_fingerprints >= 1
    assert result.distinct_fingerprints >= 2 or cfg.n_sweeps == 0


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
    assert r1.canonical_fingerprint() == hashlib.sha256(
        r1.canonical_payload().encode()
    ).hexdigest()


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
        assert a.fingerprint == b.fingerprint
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
        assert "attempted" in g.move_stats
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
    """v0.3 fixed-geometry ensemble remains usable."""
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


def test_spatial_shear_reversibility():
    """Shear by s then by -s returns the original fingerprint."""
    cfg = CDT2DConfig(n_spatial=6, n_time=3, periodic_time=True)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    fp0 = geometry_fingerprint(tri)
    s = 2
    mid = try_spatial_shear(tri, slice_t=1, shift=s)
    assert mid is not None
    assert validate_cdt2d(mid).ok
    assert geometry_fingerprint(mid) != fp0
    back = try_spatial_shear(mid, slice_t=1, shift=(cfg.n_spatial - s) % cfg.n_spatial)
    assert back is not None
    assert validate_cdt2d(back).ok
    assert geometry_fingerprint(back) == fp0


def test_band_flip_involution():
    """Double band-flip restores original geometry when both flips succeed."""
    cfg = CDT2DConfig(n_spatial=5, n_time=3, periodic_time=False)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    fp0 = geometry_fingerprint(tri)
    once = try_band_flip(tri, t_lo=0, x=1)
    if once is None:
        pytest.skip("band flip not applicable on this plaquette")
    assert validate_cdt2d(once).ok
    twice = try_band_flip(once, t_lo=0, x=1)
    assert twice is not None
    assert validate_cdt2d(twice).ok
    assert geometry_fingerprint(twice) == fp0


def test_invalid_shift_rejected():
    cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=False)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    assert try_spatial_shear(tri, slice_t=-1, shift=1) is None
    assert try_spatial_shear(tri, slice_t=99, shift=1) is None


def test_proposal_symmetry_shear_counts():
    """Under uniform slice and uniform nonzero shift, reverse has same measure."""
    N = 5
    shifts = list(range(1, N))
    assert len(shifts) == N - 1
    for s in shifts:
        inv = (N - s) % N
        assert inv in shifts
        assert (inv + s) % N == 0


def test_zero_sweeps_identical_to_flat():
    cfg = IndependentEnsembleConfig(
        n_spatial=4,
        n_time=3,
        n_geometries=3,
        master_seed=11,
        sigma_max=5,
        n_starts=2,
        n_sweeps=0,
    )
    r = run_independent_ensemble(cfg)
    assert r.distinct_fingerprints == 1


def test_exports_resolve():
    from spacetime.ensemble import (
        IndependentEnsembleConfig,
        IndependentEnsembleResult,
        run_independent_ensemble,
        validate_independent_config,
    )
    from spacetime.samplers import (
        IndependentGeometrySampler,
        MoveStats,
        geometry_fingerprint,
        try_band_flip,
        try_spatial_shear,
    )
    assert IndependentEnsembleConfig is not None
    assert run_independent_ensemble is not None
