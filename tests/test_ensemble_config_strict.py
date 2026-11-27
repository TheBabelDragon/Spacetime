"""Strict configuration validation aligned with browser CONFIG_LIMITS."""

from __future__ import annotations

import pytest

from spacetime.ensemble.config import EnsembleConfig, LIMITS, validate_config


def test_defaults_valid():
    assert validate_config(EnsembleConfig()) is not None


@pytest.mark.parametrize(
    "field,value",
    [
        ("n_spatial", 2),
        ("n_spatial", 65),
        ("n_time", 1),
        ("n_time", 65),
        ("n_geometries", 0),
        ("n_geometries", 501),
        ("master_seed", -1),
        ("master_seed", 2**32),
        ("sigma_max", 1),
        ("sigma_max", 501),
        ("n_starts", 0),
        ("n_starts", 257),
    ],
)
def test_out_of_range(field, value):
    kwargs = {field: value}
    with pytest.raises(ValueError):
        validate_config(EnsembleConfig(**kwargs))


def test_bool_rejected_as_int():
    with pytest.raises(ValueError):
        validate_config(EnsembleConfig(n_spatial=True))  # type: ignore[arg-type]


def test_periodic_time_must_be_bool():
    cfg = EnsembleConfig()
    # frozen dataclass — construct with wrong type via object.__setattr__ path
    with pytest.raises(ValueError):
        validate_config(EnsembleConfig(periodic_time="yes"))  # type: ignore[arg-type]


def test_limits_match_documented_browser():
    assert LIMITS["n_spatial"] == (3, 64)
    assert LIMITS["n_time"] == (2, 64)
    assert LIMITS["n_geometries"] == (1, 500)
    assert LIMITS["master_seed"] == (0, 2**32 - 1)
    assert LIMITS["sigma_max"] == (2, 500)
    assert LIMITS["n_starts"] == (1, 256)
