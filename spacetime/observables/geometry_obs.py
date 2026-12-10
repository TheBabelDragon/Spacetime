"""Versioned geometry observables for CDT configurations (v0.5).

Observable definitions are separate from sampling logic. Each observable
returns a JSON-serializable dict with name, version, and value fields.

Note: triangle_count, vertex_count, and extents are invariant under the
implemented band-local (2,2) flips. Prefer crossed_plaquette_fraction as a
primary series for mixing diagnostics.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from spacetime.models.cdt2d.triangulation import CDT2DTriangulation

OBSERVABLE_SCHEMA_VERSION = "geometry-observables/v1"


def _band_codes(tri: CDT2DTriangulation) -> Tuple[Tuple[int, ...], ...]:
    from spacetime.samplers.geometry_moves import _raw_band_codes

    return _raw_band_codes(tri)


def crossed_plaquette_stats(tri: CDT2DTriangulation) -> Dict[str, float]:
    """Count and fraction of crossed (code=1) plaquettes from band codes."""
    bands = _band_codes(tri)
    total = 0
    crossed = 0
    for band in bands:
        for code in band:
            total += 1
            if code == 1:
                crossed += 1
    frac = (crossed / total) if total else 0.0
    return {
        "crossed_plaquette_count": float(crossed),
        "crossed_plaquette_fraction": float(frac),
        "plaquette_total": float(total),
    }


def obs_triangle_count(tri: CDT2DTriangulation) -> Dict[str, Any]:
    return {
        "name": "triangle_count",
        "version": "1",
        "value": tri.complex.n_top_simplices(),
        "invariant_under_band_flip": True,
    }


def obs_vertex_count(tri: CDT2DTriangulation) -> Dict[str, Any]:
    return {
        "name": "vertex_count",
        "version": "1",
        "value": tri.complex.n_vertices(),
        "invariant_under_band_flip": True,
    }


def obs_spatial_extent(tri: CDT2DTriangulation) -> Dict[str, Any]:
    return {
        "name": "spatial_extent",
        "version": "1",
        "value": tri.config.n_spatial,
        "invariant_under_band_flip": True,
    }


def obs_temporal_extent(tri: CDT2DTriangulation) -> Dict[str, Any]:
    return {
        "name": "temporal_extent",
        "version": "1",
        "value": tri.config.n_time,
        "invariant_under_band_flip": True,
    }


def obs_iso_signature(tri: CDT2DTriangulation) -> Dict[str, Any]:
    from spacetime.samplers.geometry_moves import iso_signature

    return {
        "name": "iso_signature",
        "version": "1",
        "value": iso_signature(tri),
        "invariant_under_band_flip": False,
    }


def obs_crossed_plaquette_count(tri: CDT2DTriangulation) -> Dict[str, Any]:
    stats = crossed_plaquette_stats(tri)
    return {
        "name": "crossed_plaquette_count",
        "version": "1",
        "value": int(stats["crossed_plaquette_count"]),
        "invariant_under_band_flip": False,
    }


def obs_crossed_plaquette_fraction(tri: CDT2DTriangulation) -> Dict[str, Any]:
    stats = crossed_plaquette_stats(tri)
    return {
        "name": "crossed_plaquette_fraction",
        "version": "1",
        "value": float(stats["crossed_plaquette_fraction"]),
        "invariant_under_band_flip": False,
    }


DEFAULT_GEOMETRY_OBSERVABLES: List[Callable[[CDT2DTriangulation], Dict[str, Any]]] = [
    obs_triangle_count,
    obs_vertex_count,
    obs_spatial_extent,
    obs_temporal_extent,
    obs_iso_signature,
    obs_crossed_plaquette_count,
    obs_crossed_plaquette_fraction,
]


def measure_geometry(
    tri: CDT2DTriangulation,
    observables: Optional[Sequence[Callable[[CDT2DTriangulation], Dict[str, Any]]]] = None,
) -> Dict[str, Any]:
    """Evaluate the observable suite on a single triangulation."""
    funcs = list(observables) if observables is not None else list(DEFAULT_GEOMETRY_OBSERVABLES)
    results = [f(tri) for f in funcs]
    by_name = {r["name"]: r["value"] for r in results}
    return {
        "schema_version": OBSERVABLE_SCHEMA_VERSION,
        "observables": results,
        "by_name": by_name,
    }


def summarize_observable_traces(
    traces: Dict[str, List[float]],
) -> Dict[str, Dict[str, Any]]:
    """Mean/variance summaries for numeric observable time series."""
    from spacetime.stats.diagnostics import summarize_series

    out: Dict[str, Dict[str, Any]] = {}
    for name, series in traces.items():
        numeric = [float(v) for v in series if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if len(numeric) == len(series) and series:
            summary = summarize_series(numeric)
            if summary.get("constant"):
                summary["suitable_for_iact_ess"] = False
                summary["note"] = "constant_series_unsuitable_for_iact_ess"
            else:
                summary["suitable_for_iact_ess"] = True
            out[name] = summary
        else:
            out[name] = {
                "n": len(series),
                "mean": None,
                "variance": None,
                "std": None,
                "suitable_for_iact_ess": False,
                "note": "non_numeric_or_empty",
            }
    return out


def count_distinct_classes(iso_signatures: Sequence[str]) -> int:
    return len(set(iso_signatures))
