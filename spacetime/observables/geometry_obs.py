"""Versioned geometry observables for CDT configurations (v0.5).

Observable definitions are separate from sampling logic. Each observable
returns a JSON-serializable dict with name, version, and value fields.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Sequence

from spacetime.models.cdt2d.triangulation import CDT2DTriangulation

OBSERVABLE_SCHEMA_VERSION = "geometry-observables/v1"


def obs_triangle_count(tri: CDT2DTriangulation) -> Dict[str, Any]:
    return {
        "name": "triangle_count",
        "version": "1",
        "value": tri.complex.n_top_simplices(),
    }


def obs_vertex_count(tri: CDT2DTriangulation) -> Dict[str, Any]:
    return {
        "name": "vertex_count",
        "version": "1",
        "value": tri.complex.n_vertices(),
    }


def obs_spatial_extent(tri: CDT2DTriangulation) -> Dict[str, Any]:
    return {
        "name": "spatial_extent",
        "version": "1",
        "value": tri.config.n_spatial,
    }


def obs_temporal_extent(tri: CDT2DTriangulation) -> Dict[str, Any]:
    return {
        "name": "temporal_extent",
        "version": "1",
        "value": tri.config.n_time,
    }


def obs_iso_signature(tri: CDT2DTriangulation) -> Dict[str, Any]:
    # Lazy import avoids circular import: observables ↔ models.action ↔ samplers
    from spacetime.samplers.geometry_moves import iso_signature

    return {
        "name": "iso_signature",
        "version": "1",
        "value": iso_signature(tri),
    }


DEFAULT_GEOMETRY_OBSERVABLES: List[Callable[[CDT2DTriangulation], Dict[str, Any]]] = [
    obs_triangle_count,
    obs_vertex_count,
    obs_spatial_extent,
    obs_temporal_extent,
    obs_iso_signature,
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
        numeric = [float(v) for v in series if isinstance(v, (int, float))]
        if len(numeric) == len(series) and series:
            out[name] = summarize_series(numeric)
        else:
            out[name] = {
                "n": len(series),
                "mean": None,
                "variance": None,
                "std": None,
                "note": "non_numeric_or_empty",
            }
    return out


def count_distinct_classes(iso_signatures: Sequence[str]) -> int:
    return len(set(iso_signatures))
