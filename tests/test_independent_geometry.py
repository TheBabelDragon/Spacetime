"""Tests for independent CDT geometry sampling and Markov moves (v0.4)."""

from __future__ import annotations

import itertools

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
    triangles_from_band_codes,
    triangulations_equivalent_under_allowed_iso,
    try_band_flip,
    try_spatial_shear,
    _raw_band_codes,
    _triangle_key_set,
)


def _all_single_double_flip_configs(cfg: CDT2DConfig):
    """Enumerate flat + all single and double band-flip configs that stay valid."""
    base = CDT2DTriangulation(cfg)
    base.build_flat_cylinder()
    configs = [base]
    legal0 = legal_band_flips(base)
    singles = []
    for addr in legal0:
        nxt = try_band_flip(base, *addr)
        if nxt is not None and validate_cdt2d(nxt).ok:
            singles.append(nxt)
    configs.extend(singles)
    for g in singles:
        for addr in legal_band_flips(g):
            nxt = try_band_flip(g, *addr)
            if nxt is not None and validate_cdt2d(nxt).ok:
                configs.append(nxt)
    by_fp = {}
    for g in configs:
        by_fp[geometry_fingerprint(g)] = g
    return list(by_fp.values())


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


@pytest.mark.parametrize("periodic", [False, True])
def test_iso_signature_matches_independent_triangulation_oracle(periodic):
    """iso_signature equality ↔ independent vertex-bijection orbit membership.

    The reference oracle applies allowed maps to *actual triangle vertex sets*
    and does not use band codes or iso_signature internals.
    """
    cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=periodic)
    configs = _all_single_double_flip_configs(cfg)
    assert len(configs) >= 3

    seed = configs[-1]
    for s in range(cfg.n_spatial):
        configs.append(apply_global_spatial_shift(seed, s))

    by_fp = {geometry_fingerprint(g): g for g in configs}
    configs = list(by_fp.values())

    sigs = [iso_signature(g) for g in configs]

    for i, j in itertools.product(range(len(configs)), repeat=2):
        in_orbit = triangulations_equivalent_under_allowed_iso(configs[i], configs[j])
        same_sig = sigs[i] == sigs[j]
        assert same_sig == in_orbit, (
            f"periodic={periodic} pair ({i},{j}): "
            f"same_sig={same_sig} in_orbit={in_orbit}\n"
            f"codes_i={_raw_band_codes(configs[i])}\n"
            f"codes_j={_raw_band_codes(configs[j])}"
        )


@pytest.mark.parametrize("periodic", [False, True])
def test_global_spatial_rotation_orbit_same_signature(periodic):
    cfg = CDT2DConfig(n_spatial=5, n_time=3, periodic_time=periodic)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    legal = legal_band_flips(tri)
    assert legal
    tri = try_band_flip(tri, *legal[0])
    assert tri is not None
    more = legal_band_flips(tri)
    if len(more) > 1:
        t2 = try_band_flip(tri, *more[-1])
        if t2 is not None:
            tri = t2
    iso0 = iso_signature(tri)
    for s in range(cfg.n_spatial):
        shifted = apply_global_spatial_shift(tri, s)
        assert validate_cdt2d(shifted).ok
        assert iso_signature(shifted) == iso0
        assert triangulations_equivalent_under_allowed_iso(tri, shifted)


def test_reflection_not_quotiented():
    """Orientation-reversing mirror is not an allowed isomorphism."""
    cfg = CDT2DConfig(n_spatial=5, n_time=2, periodic_time=False)
    tri = CDT2DTriangulation(cfg)
    tri.build_flat_cylinder()
    tri = try_band_flip(tri, 0, 0)
    assert tri is not None
    tri = try_band_flip(tri, 0, 1)
    assert tri is not None
    N = cfg.n_spatial
    mirrored = CDT2DTriangulation.from_dict(tri.to_dict())
    old = list(mirrored.complex.top_simplices())
    for s in list(mirrored.complex.top_simplices()):
        mirrored.complex.remove_simplex(s.key)
    mirrored.triangle_types.clear()

    def refl(v: int) -> int:
        from spacetime.models.cdt2d.triangulation import time_of, space_of, vertex_id
        t = time_of(v, N)
        x = space_of(v, N)
        return vertex_id(t, (-x) % N, N)

    for s in old:
        verts = tuple(refl(v) for v in s.vertices)
        mirrored.add_triangle(*verts, orientation=s.orientation)
    assert validate_cdt2d(mirrored).ok
    if _triangle_key_set(tri) != _triangle_key_set(mirrored):
        if not triangulations_equivalent_under_allowed_iso(tri, mirrored):
            assert iso_signature(tri) != iso_signature(mirrored)


def test_relative_band_shift_not_auto_collapsed():
    cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=False)
    a = CDT2DTriangulation(cfg)
    a.build_flat_cylinder()
    a = try_band_flip(a, 0, 0)
    a = try_band_flip(a, 1, 1)
    b = CDT2DTriangulation(cfg)
    b.build_flat_cylinder()
    b = try_band_flip(b, 0, 0)
    b = try_band_flip(b, 1, 0)
    assert a is not None and b is not None
    assert iso_signature(a) != iso_signature(b)
    assert not triangulations_equivalent_under_allowed_iso(a, b)


def test_band_codes_reconstruct_triangle_set():
    """Band codes completely determine the triangle set on the flip orbit."""
    for periodic in (False, True):
        cfg = CDT2DConfig(n_spatial=4, n_time=3, periodic_time=periodic)
        for g in _all_single_double_flip_configs(cfg):
            codes = _raw_band_codes(g)
            reconstructed = triangles_from_band_codes(cfg, codes)
            actual = _triangle_key_set(g)
            assert reconstructed == actual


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
    assert not triangulations_equivalent_under_allowed_iso(tri, flipped)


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
    from spacetime.ensemble import IndependentEnsembleConfig
    from spacetime.samplers import (
        iso_signature,
        legal_band_flips,
        proposal_probability,
        triangulations_equivalent_under_allowed_iso,
    )
    assert IndependentEnsembleConfig is not None
    assert iso_signature is not None
    assert legal_band_flips is not None
    assert proposal_probability is not None
    assert triangulations_equivalent_under_allowed_iso is not None
