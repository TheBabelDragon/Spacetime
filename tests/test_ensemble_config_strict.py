"""Strict configuration validation aligned with browser CONFIG_LIMITS."""

from __future__ import annotations

import pytest

from spacetime.ensemble.config import EnsembleConfig, LIMITS, validate_config
from spacetime.ensemble.rng import Mulberry32, geometry_seed


def test_defaults_valid():
    assert validate_config(EnsembleConfig()) is not None


@pytest.mark.parametrize(
    "field,lo,hi",
    [
        ("n_spatial", *LIMITS["n_spatial"]),
        ("n_time", *LIMITS["n_time"]),
        ("n_geometries", *LIMITS["n_geometries"]),
        ("master_seed", *LIMITS["master_seed"]),
        ("sigma_max", *LIMITS["sigma_max"]),
        ("n_starts", *LIMITS["n_starts"]),
    ],
)
def test_boundaries_accepted(field, lo, hi):
    validate_config(EnsembleConfig(**{field: lo}))
    validate_config(EnsembleConfig(**{field: hi}))


@pytest.mark.parametrize(
    "field,lo,hi",
    [
        ("n_spatial", *LIMITS["n_spatial"]),
        ("n_time", *LIMITS["n_time"]),
        ("n_geometries", *LIMITS["n_geometries"]),
        ("master_seed", *LIMITS["master_seed"]),
        ("sigma_max", *LIMITS["sigma_max"]),
        ("n_starts", *LIMITS["n_starts"]),
    ],
)
def test_just_outside_rejected(field, lo, hi):
    with pytest.raises(ValueError):
        validate_config(EnsembleConfig(**{field: lo - 1}))
    with pytest.raises(ValueError):
        validate_config(EnsembleConfig(**{field: hi + 1}))


def test_bool_rejected_as_int():
    with pytest.raises(ValueError):
        validate_config(EnsembleConfig(n_spatial=True))  # type: ignore[arg-type]


def test_periodic_time_must_be_bool():
    with pytest.raises(ValueError):
        validate_config(EnsembleConfig(periodic_time="yes"))  # type: ignore[arg-type]


def test_limits_match_documented_browser():
    assert LIMITS["n_spatial"] == (3, 64)
    assert LIMITS["n_time"] == (2, 64)
    assert LIMITS["n_geometries"] == (1, 500)
    assert LIMITS["master_seed"] == (0, 2**32 - 1)
    assert LIMITS["sigma_max"] == (2, 500)
    assert LIMITS["n_starts"] == (1, 256)


def test_mulberry32_known_vectors():
    # Shared with site/js/ensemble.js KNOWN_VECTORS
    r0 = Mulberry32(0)
    assert [r0.next_u32() for _ in range(5)] == [
        1144304738,
        1416247,
        958946056,
        627933444,
        2007157716,
    ]
    r42 = Mulberry32(42)
    assert [r42.next_u32() for _ in range(5)] == [
        2581720956,
        1925393290,
        3661312704,
        2876485805,
        750819978,
    ]


def test_geometry_seed_derivation():
    assert geometry_seed(0, 0) == (0 + 10007 * 1) & 0xFFFFFFFF
    assert geometry_seed(1, 2) == (1 + 10007 * 3) & 0xFFFFFFFF
