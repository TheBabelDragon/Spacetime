"""Dedicated v0.6 tests: dimensions 0-3, causal validation, serialization."""

from __future__ import annotations

import itertools

import pytest

from spacetime.geometry import (
    OrientedSimplex,
    SimplicialComplex,
    validate_complex,
    CausalStructure,
    EdgeKind,
    validate_causal,
    causal_from_cdt2d,
    is_cdt2d_admissible_triangle,
    CAUSAL_SCHEMA_VERSION,
)
from spacetime.geometry.boundary import boundary, boundary_square_is_zero
from spacetime.observables.combinatorics import simplex_counts
from spacetime.observables.geometry_obs import measure_complex_geometry, measure_geometry
from spacetime.models.cdt2d.triangulation import CDT2DConfig, CDT2DTriangulation


@pytest.mark.parametrize("dim", [0, 1, 2, 3])
def test_complex_dimensions(dim):
    c = SimplicialComplex(dimension=dim)
    assert c.dimension == dim
    verts = c.add_vertices(dim + 1)
    if dim == 0:
        assert c.n_vertices() == 1
        return
    c.add_simplex(verts)
    assert c.n_top_simplices() == 1
    diag = validate_complex(c)
    assert diag.ok


def test_tetrahedron_boundary_and_counts():
    c = SimplicialComplex(dimension=3)
    c.add_simplex([0, 1, 2, 3])
    counts = simplex_counts(c)
    assert counts[0] == 4 and counts[3] == 1
    assert boundary_square_is_zero(OrientedSimplex((0, 1, 2, 3), 1))


def test_canonical_identity_under_permutations_dim2():
    keys = {OrientedSimplex.from_vertices(p).key for p in itertools.permutations((0, 1, 2))}
    assert keys == {(0, 1, 2)}


def test_canonical_identity_under_permutations_dim3():
    keys = {OrientedSimplex.from_vertices(p).key for p in itertools.permutations((0, 1, 2, 3))}
    assert keys == {(0, 1, 2, 3)}


def test_orientation_reversal():
    s = OrientedSimplex((0, 1, 2), 1)
    assert s.opposite().orientation == -1


def test_boundary_of_boundary_zero_all_dims():
    for verts in [(0, 1), (0, 1, 2), (0, 1, 2, 3)]:
        assert boundary_square_is_zero(OrientedSimplex(verts, 1))


def test_disconnected_complex():
    c = SimplicialComplex(dimension=1)
    c.add_simplex([0, 1], allow_lower=True)
    c.add_simplex([2, 3], allow_lower=True)
    assert len(c.connected_components()) == 2


def test_malformed_opposite_orientation_raises():
    c = SimplicialComplex(dimension=2)
    c.add_simplex([0, 1, 2], 1)
    with pytest.raises(ValueError, match="opposite orientation"):
        c.add_simplex([0, 1, 2], -1)


def _labeled_triangle(times=(0, 0, 1), periodic=False, n_time=None, max_gap=1):
    c = SimplicialComplex(dimension=2)
    c.add_simplex([0, 1, 2])
    return CausalStructure(
        complex_=c,
        time_of_vertex={i: times[i] for i in range(3)},
        periodic_time=periodic,
        max_time_gap=max_gap,
        n_time=n_time,
    )


def test_invalid_max_time_gap_rejected():
    c = SimplicialComplex(dimension=1)
    c.add_vertices(2)
    with pytest.raises(ValueError, match="max_time_gap"):
        CausalStructure(complex_=c, max_time_gap=0)


def test_invalid_n_time_rejected():
    c = SimplicialComplex(dimension=1)
    c = c.add_vertices(2)
    with pytest.raises(ValueError, match="n_time"):
        CausalStructure(complex_=c, n_time=0)


def test_negative_time_label_rejected_at_construction():
    c = SimplicialComplex(dimension=1)
    c.add_vertices(2)
    with pytest.raises(ValueError, match="non-negative"):
        CausalStructure(complex_=c, time_of_vertex={0: -1, 1: 0})


def test_out_of_range_label_rejected_when_n_time_set():
    c = SimplicialComplex(dimension=1)
    c.add_vertices(2)
    with pytest.raises(ValueError, match="outside"):
        CausalStructure(complex_=c, time_of_vertex={0: 0, 1: 5}, n_time=3)


def test_missing_labels_structured_failure():
    c = SimplicialComplex(dimension=2)
    c.add_simplex([0, 1, 2])
    cs = CausalStructure(complex_=c, time_of_vertex={0: 0, 1: 0})
    diag = validate_causal(cs)
    assert not diag.ok
    assert any("missing time labels" in i for i in diag.issues)


def test_extra_labels_structured_failure():
    c = SimplicialComplex(dimension=2)
    c.add_simplex([0, 1, 2])
    cs = CausalStructure(complex_=c, time_of_vertex={0: 0, 1: 0, 2: 1, 99: 0})
    diag = validate_causal(cs)
    assert not diag.ok
    assert any("outside complex" in i for i in diag.issues)


def test_isolated_vertex_requires_label():
    c = SimplicialComplex(dimension=1)
    c.add_simplex([0, 1], allow_lower=True)
    c.add_vertex(2)
    cs = CausalStructure(complex_=c, time_of_vertex={0: 0, 1: 0})
    diag = validate_causal(cs)
    assert not diag.ok


def test_invalid_edge_gap_reported():
    c = SimplicialComplex(dimension=1)
    c.add_simplex([0, 1], allow_lower=True)
    cs = CausalStructure(complex_=c, time_of_vertex={0: 0, 1: 3}, max_time_gap=1, n_time=4)
    diag = validate_causal(cs)
    assert not diag.ok and diag.n_invalid_edges >= 1


def test_periodic_boundary_adjacency():
    c = SimplicialComplex(dimension=1)
    c.add_simplex([0, 1], allow_lower=True)
    cs = CausalStructure(
        complex_=c, time_of_vertex={0: 0, 1: 3}, periodic_time=True, n_time=4, max_time_gap=1
    )
    assert cs.edge_kind(0, 1) == EdgeKind.TIMELIKE
    assert validate_causal(cs).ok


def test_periodic_delta_never_negative():
    c = SimplicialComplex(dimension=1)
    c.add_vertices(2)
    cs = CausalStructure(complex_=c, time_of_vertex={0: 0, 1: 0}, periodic_time=True, n_time=5)
    assert cs._delta_t(0, 4) == 1
    assert cs._delta_t(4, 0) == 1


def test_generic_support_rejects_wide_span():
    c = SimplicialComplex(dimension=2)
    c.add_simplex([0, 1, 2])
    cs = CausalStructure(
        complex_=c, time_of_vertex={0: 0, 1: 0, 2: 3}, max_time_gap=3, n_time=4, periodic_time=False
    )
    assert not cs.is_generic_causal_support(c.top_simplices()[0])


def test_validate_causal_never_raises_on_incomplete():
    c = SimplicialComplex(dimension=2)
    c.add_simplex([0, 1, 2])
    diag = validate_causal(CausalStructure(complex_=c))
    assert not diag.ok and diag.issues


def test_cdt2d_admissible_policy_separate_from_generic():
    cs = _labeled_triangle(times=(0, 0, 1), n_time=2)
    sigma = cs.complex_.top_simplices()[0]
    assert cs.is_generic_causal_support(sigma)
    assert is_cdt2d_admissible_triangle(cs, sigma)
    cs2 = _labeled_triangle(times=(0, 0, 0), n_time=1)
    assert not is_cdt2d_admissible_triangle(cs2, cs2.complex_.top_simplices()[0])


def test_generic_support_does_not_claim_3d_cdt():
    c = SimplicialComplex(dimension=3)
    c.add_simplex([0, 1, 2, 3])
    cs = CausalStructure(
        complex_=c, time_of_vertex={0: 0, 1: 0, 2: 1, 3: 1}, max_time_gap=1, n_time=2
    )
    assert cs.is_generic_causal_support(c.top_simplices()[0])
    assert not is_cdt2d_admissible_triangle(cs, c.top_simplices()[0])


def test_complex_roundtrip_deterministic():
    c = SimplicialComplex(dimension=2)
    c.add_simplex([0, 1, 2])
    d1 = c.to_dict()
    assert d1["schema_version"] == "simplicial-complex/v1"
    assert SimplicialComplex.from_dict(d1).to_dict() == d1


def test_complex_strict_requires_schema():
    with pytest.raises(ValueError, match="schema_version"):
        SimplicialComplex.from_dict({"dimension": 1, "vertices": [0], "top_simplices": []})


def test_complex_legacy_path_without_schema():
    c = SimplicialComplex.from_dict(
        {"dimension": 1, "vertices": [0, 1], "top_simplices": [{"vertices": [0, 1], "orientation": 1}]},
        strict=False,
    )
    assert c.n_top_simplices() == 1


def test_complex_rejects_bad_dimension():
    with pytest.raises(ValueError, match="dimension"):
        SimplicialComplex.from_dict(
            {"schema_version": "simplicial-complex/v1", "dimension": -1, "vertices": [], "top_simplices": []}
        )


def test_complex_rejects_invalid_orientation():
    with pytest.raises(ValueError, match="orientation"):
        SimplicialComplex.from_dict(
            {
                "schema_version": "simplicial-complex/v1",
                "dimension": 2,
                "vertices": [0, 1, 2],
                "top_simplices": [{"vertices": [0, 1, 2], "orientation": 0}],
            }
        )


def test_complex_rejects_duplicate_vertices_in_simplex():
    with pytest.raises(ValueError, match="duplicate"):
        SimplicialComplex.from_dict(
            {
                "schema_version": "simplicial-complex/v1",
                "dimension": 2,
                "vertices": [0, 1],
                "top_simplices": [{"vertices": [0, 0, 1], "orientation": 1}],
            }
        )


def test_causal_roundtrip_preserves_times():
    cs = _labeled_triangle(times=(0, 0, 1), n_time=2)
    d = cs.to_dict()
    assert d["schema_version"] == CAUSAL_SCHEMA_VERSION
    cs2 = CausalStructure.from_dict(d)
    assert cs2.time_of_vertex == cs.time_of_vertex


def test_causal_strict_requires_schema():
    payload = _labeled_triangle().to_dict()
    del payload["schema_version"]
    with pytest.raises(ValueError, match="schema_version"):
        CausalStructure.from_dict(payload, strict=True)


def test_causal_rejects_negative_time_in_payload():
    payload = _labeled_triangle().to_dict()
    payload["time_of_vertex"]["0"] = -1
    with pytest.raises(ValueError, match="negative"):
        CausalStructure.from_dict(payload)


def test_causal_from_cdt2d_adapter():
    tri = CDT2DTriangulation(CDT2DConfig(n_spatial=4, n_time=3, periodic_time=False))
    tri.build_flat_cylinder()
    cs = causal_from_cdt2d(tri)
    assert cs.n_time == 3 and cs.has_time_labels()
    assert validate_causal(cs).ok
    for sigma in cs.complex_.top_simplices():
        assert is_cdt2d_admissible_triangle(cs, sigma)


def test_v05_measure_geometry_unchanged():
    tri = CDT2DTriangulation(CDT2DConfig(n_spatial=4, n_time=3))
    tri.build_flat_cylinder()
    result = measure_geometry(tri)
    assert result["schema_version"] == "geometry-observables/v1"
    assert result["by_name"]["triangle_count"] == tri.complex.n_top_simplices()


def test_measure_complex_geometry_dimension_aware():
    c = SimplicialComplex(dimension=3)
    c.add_simplex([0, 1, 2, 3])
    out = measure_complex_geometry(c)
    assert out["schema_version"] == "complex-geometry-observables/v1"
    assert out["dimension"] == 3
    assert out["simplex_counts"]["0"] == 4
    assert out["simplex_counts"]["3"] == 1


def test_strict_rejects_bool_dimension():
    with pytest.raises(ValueError, match="dimension"):
        SimplicialComplex.from_dict(
            {"schema_version": "simplicial-complex/v1", "dimension": True, "vertices": [], "top_simplices": []}
        )


def test_strict_rejects_float_orientation():
    with pytest.raises(ValueError, match="orientation"):
        SimplicialComplex.from_dict(
            {
                "schema_version": "simplicial-complex/v1",
                "dimension": 2,
                "vertices": [0, 1, 2],
                "top_simplices": [{"vertices": [0, 1, 2], "orientation": 1.0}],
            }
        )


def test_strict_rejects_mixed_dimension_top_simplex():
    with pytest.raises(ValueError, match="dimension"):
        SimplicialComplex.from_dict(
            {
                "schema_version": "simplicial-complex/v1",
                "dimension": 2,
                "vertices": [0, 1],
                "top_simplices": [{"vertices": [0, 1], "orientation": 1}],
            }
        )


def test_strict_rejects_simplex_vertex_not_in_vertex_list():
    with pytest.raises(ValueError, match="not in serialized vertex set"):
        SimplicialComplex.from_dict(
            {
                "schema_version": "simplicial-complex/v1",
                "dimension": 2,
                "vertices": [0, 1],
                "top_simplices": [{"vertices": [0, 1, 2], "orientation": 1}],
            }
        )


def test_strict_rejects_duplicate_vertex_ids_in_list():
    with pytest.raises(ValueError, match="duplicate vertex"):
        SimplicialComplex.from_dict(
            {
                "schema_version": "simplicial-complex/v1",
                "dimension": 1,
                "vertices": [0, 0, 1],
                "top_simplices": [],
            }
        )


def test_strict_rejects_non_bool_periodic_time():
    c = SimplicialComplex(dimension=1)
    c.add_simplex([0, 1], allow_lower=True)
    payload = {
        "schema_version": CAUSAL_SCHEMA_VERSION,
        "periodic_time": 1,
        "max_time_gap": 1,
        "n_time": 2,
        "time_of_vertex": {"0": 0, "1": 1},
        "complex": c.to_dict(),
    }
    with pytest.raises(ValueError, match="periodic_time must be a bool"):
        CausalStructure.from_dict(payload)


def test_out_of_range_periodic_label_structured():
    c = SimplicialComplex(dimension=1)
    c.add_simplex([0, 1], allow_lower=True)
    cs = CausalStructure(
        complex_=c,
        time_of_vertex={0: 0, 1: 0},
        periodic_time=True,
        n_time=3,
        max_time_gap=1,
    )
    cs.time_of_vertex[1] = 5
    diag = validate_causal(cs)
    assert not diag.ok
    assert any("outside" in i for i in diag.issues)


def test_measure_complex_geometry_2d_aliases():
    c = SimplicialComplex(dimension=2)
    c.add_simplex([0, 1, 2])
    out = measure_complex_geometry(c)
    assert out["schema_version"] == "complex-geometry-observables/v1"
    assert out["dimension"] == 2
    assert out["triangle_count"] == 1
    assert out["edge_count"] == 3
    assert out["vertex_count"] == 3
    assert "tetrahedron_count" not in out


def test_validate_complex_boundary_square():
    c = SimplicialComplex(dimension=2)
    c.add_simplex([0, 1, 2])
    diag = validate_complex(c)
    assert diag.ok
    assert diag.boundary_square_ok


def test_mixed_dimension_add_raises():
    c = SimplicialComplex(dimension=2)
    with pytest.raises(ValueError, match="expected top simplex"):
        c.add_simplex([0, 1])  # dim 1


def test_serialization_determinism_sorted():
    c = SimplicialComplex(dimension=1)
    c.add_simplex([2, 0])
    c.add_simplex([1, 0])
    d1 = c.to_dict()
    d2 = c.to_dict()
    assert d1 == d2
    assert d1["vertices"] == sorted(d1["vertices"])
    assert d1["top_simplices"][0]["vertices"] == [0, 1] or d1["top_simplices"][0]["vertices"] == [0, 2]


def test_causal_roundtrip_invalid_payload_rejects_float_n_time():
    c = SimplicialComplex(dimension=0)
    c.add_vertex(0)
    payload = {
        "schema_version": CAUSAL_SCHEMA_VERSION,
        "periodic_time": False,
        "max_time_gap": 1,
        "n_time": 2.5,
        "time_of_vertex": {"0": 0},
        "complex": c.to_dict(),
    }
    with pytest.raises(ValueError, match="n_time"):
        CausalStructure.from_dict(payload, strict=True)


# ---------------------------------------------------------------------------
# Periodic _delta_t correctness (regression)
# ---------------------------------------------------------------------------


def test_periodic_wraparound_distance_n4_labels_0_3():
    """n_time=4, labels 0 and 3 → distance 1 (valid wraparound)."""
    c = SimplicialComplex(dimension=1)
    c.add_simplex([0, 1], allow_lower=True)
    cs = CausalStructure(
        complex_=c,
        time_of_vertex={0: 0, 1: 3},
        periodic_time=True,
        n_time=4,
        max_time_gap=1,
    )
    assert cs._delta_t(0, 3) == 1
    assert cs._delta_t(3, 0) == 1
    assert cs.edge_kind(0, 1) == EdgeKind.TIMELIKE
    assert validate_causal(cs).ok


def test_periodic_out_of_range_label_never_spacelike():
    """n_time=4, labels 0 and 5 → invalid; distance must not collapse to 0."""
    c = SimplicialComplex(dimension=1)
    c.add_simplex([0, 1], allow_lower=True)
    cs = CausalStructure(
        complex_=c,
        time_of_vertex={0: 0, 1: 0},
        periodic_time=True,
        n_time=4,
        max_time_gap=1,
    )
    # Mutate after construction (bypasses __post_init__ range check)
    cs.time_of_vertex[1] = 5
    dt = cs._delta_t(0, 5)
    assert dt != 0, "out-of-range periodic distance must never clamp to zero"
    assert dt >= 4
    assert cs.edge_kind(0, 1) == EdgeKind.INVALID
    diag = validate_causal(cs)
    assert not diag.ok
    assert diag.n_invalid_edges >= 1 or any("outside" in i for i in diag.issues)


def test_periodic_negative_label_invalid():
    """n_time=4, negative periodic label → invalid edge, never spacelike."""
    c = SimplicialComplex(dimension=1)
    c.add_simplex([0, 1], allow_lower=True)
    cs = CausalStructure(
        complex_=c,
        time_of_vertex={0: 0, 1: 0},
        periodic_time=True,
        n_time=4,
        max_time_gap=1,
    )
    cs.time_of_vertex[1] = -1
    assert cs._delta_t(0, -1) != 0
    assert cs.edge_kind(0, 1) == EdgeKind.INVALID


def test_direct_construction_rejects_non_bool_periodic_time():
    """periodic_time must be an actual bool at construction, not only in from_dict."""
    c = SimplicialComplex(dimension=1)
    c.add_vertices(2)
    with pytest.raises(ValueError, match="periodic_time must be a bool"):
        CausalStructure(complex_=c, periodic_time=1)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="periodic_time must be a bool"):
        CausalStructure(complex_=c, periodic_time="yes")  # type: ignore[arg-type]


def test_nonperiodic_out_of_range_still_uses_absolute_distance():
    """Non-periodic path unchanged: absolute distance, no wraparound."""
    c = SimplicialComplex(dimension=1)
    c.add_simplex([0, 1], allow_lower=True)
    cs = CausalStructure(
        complex_=c,
        time_of_vertex={0: 0, 1: 5},
        periodic_time=False,
        max_time_gap=1,
        n_time=10,
    )
    assert cs._delta_t(0, 5) == 5
    assert cs.edge_kind(0, 1) == EdgeKind.INVALID
