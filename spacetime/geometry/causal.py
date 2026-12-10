"""Causal structure foundation for simplicial complexes.

This module adds explicit time-slicing metadata, spacelike/timelike edge
classification, and *generic* causal-support checks. It is intentionally
independent of any particular CDT move set or dimension-specific physics.

What is implemented
-------------------
* Vertex time labels (non-negative integer slices).
* Edge kind: spacelike (same slice) vs timelike (adjacent slices within gap).
* Structured validation of labels, edges, and a generic causal-support
  heuristic on top simplices.
* Round-trip serialization under schema ``causal-structure/v1``.
* Adapter ``causal_from_cdt2d`` for existing 2D CDT triangulations.

What is *not* claimed
---------------------
* The generic span heuristic (t_max - t_min <= dim) is **not** a physical
  CDT admissibility condition. Dimension-specific CDT rules live in
  separate policy helpers (e.g. 2D triangle types (2,1)/(1,2)).
* A causally-accepted 3-simplex is **not** asserted to be a valid
  2+1D CDT tetrahedron ((1,3)/(2,2)/(3,1) classification is not implemented).
* Full 2+1D triangulation construction, Pachner moves, or continuum limits.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from spacetime.geometry.complex import SimplicialComplex
from spacetime.geometry.simplex import OrientedSimplex, VertexId

CAUSAL_SCHEMA_VERSION = "causal-structure/v1"


class EdgeKind(str, Enum):
    SPACELIKE = "spacelike"
    TIMELIKE = "timelike"
    INVALID = "invalid"


def _is_nonneg_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_pos_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


@dataclass
class CausalStructure:
    """Time-foliation metadata attached to a simplicial complex."""

    complex_: SimplicialComplex
    time_of_vertex: Dict[VertexId, int] = field(default_factory=dict)
    periodic_time: bool = False
    max_time_gap: int = 1
    n_time: Optional[int] = None

    def __post_init__(self) -> None:
        if not _is_pos_int(self.max_time_gap):
            raise ValueError(
                f"max_time_gap must be a positive integer, got {self.max_time_gap!r}"
            )
        if self.n_time is not None and not _is_pos_int(self.n_time):
            raise ValueError(
                f"n_time must be a positive integer when supplied, got {self.n_time!r}"
            )
        for vid, t in list(self.time_of_vertex.items()):
            if not isinstance(vid, int) or isinstance(vid, bool) or vid < 0:
                raise ValueError(f"vertex id must be a non-negative int, got {vid!r}")
            if not _is_nonneg_int(t):
                raise ValueError(f"time label must be a non-negative int, got {t!r} for vertex {vid}")
            if self.n_time is not None and t >= self.n_time:
                raise ValueError(
                    f"time label {t} for vertex {vid} is outside [0, {self.n_time})"
                )
        if self.n_time is None and self.time_of_vertex:
            self.n_time = max(self.time_of_vertex.values()) + 1

    def set_time(self, vid: VertexId, t: int) -> None:
        if not _is_nonneg_int(t):
            raise ValueError(f"time label must be a non-negative int, got {t!r}")
        if vid not in self.complex_.vertices:
            raise ValueError(f"vertex {vid} not in complex")
        if self.n_time is not None and t >= self.n_time:
            raise ValueError(f"time label {t} outside [0, {self.n_time})")
        self.time_of_vertex[vid] = t
        if self.n_time is None or t >= self.n_time:
            self.n_time = t + 1

    def time_of(self, vid: VertexId) -> int:
        if vid not in self.time_of_vertex:
            raise KeyError(f"no time label for vertex {vid}")
        return self.time_of_vertex[vid]

    def has_time_labels(self) -> bool:
        verts = self.complex_.vertices
        labels = set(self.time_of_vertex)
        return labels == verts

    def _delta_t(self, ta: int, tb: int) -> int:
        d = abs(int(ta) - int(tb))
        if self.periodic_time and self.n_time is not None and self.n_time > 0:
            n = self.n_time
            d = min(d, n - d)
            if d < 0:
                d = abs(d)
        return d

    def edge_kind(self, a: VertexId, b: VertexId) -> EdgeKind:
        if a == b:
            return EdgeKind.INVALID
        if a not in self.time_of_vertex or b not in self.time_of_vertex:
            return EdgeKind.INVALID
        ta, tb = self.time_of_vertex[a], self.time_of_vertex[b]
        dt = self._delta_t(ta, tb)
        if dt == 0:
            return EdgeKind.SPACELIKE
        if dt <= self.max_time_gap:
            return EdgeKind.TIMELIKE
        return EdgeKind.INVALID

    def edges_by_kind(self) -> Dict[EdgeKind, Set[Tuple[VertexId, VertexId]]]:
        result: Dict[EdgeKind, Set[Tuple[VertexId, VertexId]]] = {
            EdgeKind.SPACELIKE: set(),
            EdgeKind.TIMELIKE: set(),
            EdgeKind.INVALID: set(),
        }
        for a, b in self.complex_.edges():
            kind = self.edge_kind(a, b)
            edge = (a, b) if a < b else (b, a)
            result[kind].add(edge)
        return result

    def simplex_time_support(self, sigma: OrientedSimplex) -> Set[int]:
        out: Set[int] = set()
        for v in sigma.vertices:
            if v in self.time_of_vertex:
                out.add(self.time_of_vertex[v])
        return out

    def is_generic_causal_support(self, sigma: OrientedSimplex) -> bool:
        """Generic causal-support heuristic (not a CDT physical rule)."""
        if any(v not in self.time_of_vertex for v in sigma.vertices):
            return False
        times = self.simplex_time_support(sigma)
        if not times and sigma.dimension >= 0 and len(sigma.vertices) > 0:
            return False
        for a, b in _pairs(sigma.vertices):
            if self.edge_kind(a, b) == EdgeKind.INVALID:
                return False
        if not self.periodic_time and times:
            t_min, t_max = min(times), max(times)
            if t_max - t_min > sigma.dimension:
                return False
        return True

    def is_causally_allowed_simplex(self, sigma: OrientedSimplex) -> bool:
        return self.is_generic_causal_support(sigma)

    def to_dict(self) -> dict:
        return {
            "schema_version": CAUSAL_SCHEMA_VERSION,
            "periodic_time": self.periodic_time,
            "max_time_gap": self.max_time_gap,
            "n_time": self.n_time,
            "time_of_vertex": {str(k): v for k, v in sorted(self.time_of_vertex.items())},
            "complex": self.complex_.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict, *, strict: bool = True) -> "CausalStructure":
        if not isinstance(data, dict):
            raise ValueError("causal structure payload must be a dict")
        schema = data.get("schema_version")
        if strict:
            if schema != CAUSAL_SCHEMA_VERSION:
                raise ValueError(
                    f"expected schema_version {CAUSAL_SCHEMA_VERSION!r}, got {schema!r}"
                )
        elif schema is not None and schema != CAUSAL_SCHEMA_VERSION:
            raise ValueError(f"unsupported causal schema {schema!r}")

        if "complex" not in data:
            raise ValueError("causal payload missing 'complex'")
        complex_ = SimplicialComplex.from_dict(data["complex"], strict=strict)

        raw_tov = data.get("time_of_vertex", {})
        if not isinstance(raw_tov, dict):
            raise ValueError("time_of_vertex must be a dict")
        tov: Dict[VertexId, int] = {}
        for k, v in raw_tov.items():
            try:
                vid = int(k)
                t = int(v)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"invalid time_of_vertex entry {k!r}: {v!r}") from exc
            if vid < 0 or t < 0:
                raise ValueError(f"negative id or time in time_of_vertex: {vid}, {t}")
            tov[vid] = t

        max_gap = data.get("max_time_gap", 1)
        n_time = data.get("n_time")
        periodic = bool(data.get("periodic_time", False))

        return cls(
            complex_=complex_,
            time_of_vertex=tov,
            periodic_time=periodic,
            max_time_gap=max_gap,
            n_time=n_time,
        )


@dataclass
class CausalDiagnostics:
    """Result of generic causal-support validation."""

    ok: bool
    n_spacelike_edges: int
    n_timelike_edges: int
    n_invalid_edges: int
    all_simplices_allowed: bool
    issues: List[str] = field(default_factory=list)

    def summary(self) -> str:
        status = "OK" if self.ok else "FAIL"
        lines = [
            f"CausalDiagnostics [{status}]",
            f"  spacelike edges = {self.n_spacelike_edges}",
            f"  timelike edges  = {self.n_timelike_edges}",
            f"  invalid edges   = {self.n_invalid_edges}",
            f"  simplices ok    = {self.all_simplices_allowed}",
        ]
        if self.issues:
            lines.append("  issues:")
            for issue in self.issues:
                lines.append(f"    - {issue}")
        return "\n".join(lines)


def validate_causal(structure: CausalStructure) -> CausalDiagnostics:
    """Validate time labels and *generic* causal-support constraints.

    Never raises on malformed labels; all failures are structured issues.
    This is **not** a dimension-specific CDT admissibility check.
    """
    issues: List[str] = []
    complex_ = structure.complex_

    if not _is_pos_int(structure.max_time_gap):
        issues.append(f"invalid max_time_gap: {structure.max_time_gap!r}")
    if structure.n_time is not None and not _is_pos_int(structure.n_time):
        issues.append(f"invalid n_time: {structure.n_time!r}")

    verts = complex_.vertices
    labels = structure.time_of_vertex

    missing = verts - set(labels)
    if missing:
        sample = sorted(missing)[:10]
        issues.append(f"missing time labels for vertices: {sample}")

    extra = set(labels) - verts
    if extra:
        sample = sorted(extra)[:10]
        issues.append(f"time labels reference vertices outside complex: {sample}")

    for vid, t in labels.items():
        if not _is_nonneg_int(t):
            issues.append(f"non-integer or negative time label for vertex {vid}: {t!r}")
            continue
        if structure.n_time is not None and t >= structure.n_time:
            issues.append(
                f"time label {t} for vertex {vid} outside [0, {structure.n_time})"
            )

    try:
        by_kind = structure.edges_by_kind()
    except Exception as exc:
        issues.append(f"edge classification failed: {exc}")
        by_kind = {
            EdgeKind.SPACELIKE: set(),
            EdgeKind.TIMELIKE: set(),
            EdgeKind.INVALID: set(),
        }

    n_sp = len(by_kind[EdgeKind.SPACELIKE])
    n_ti = len(by_kind[EdgeKind.TIMELIKE])
    n_inv = len(by_kind[EdgeKind.INVALID])

    if n_inv > 0:
        sample = list(by_kind[EdgeKind.INVALID])[:5]
        issues.append(f"{n_inv} invalid edges (dt too large); sample {sample}")

    all_allowed = True
    for sigma in complex_.top_simplices():
        try:
            allowed = structure.is_generic_causal_support(sigma)
        except Exception as exc:
            allowed = False
            issues.append(f"support check failed on {sigma.vertices}: {exc}")
        if not allowed:
            all_allowed = False
            issues.append(f"generic causal-support rejected simplex {sigma.vertices}")
            if len(issues) > 30:
                break

    ok = len(issues) == 0 and n_inv == 0 and all_allowed
    return CausalDiagnostics(
        ok=ok,
        n_spacelike_edges=n_sp,
        n_timelike_edges=n_ti,
        n_invalid_edges=n_inv,
        all_simplices_allowed=all_allowed,
        issues=issues,
    )


def is_cdt2d_admissible_triangle(
    structure: CausalStructure, sigma: OrientedSimplex
) -> bool:
    """Dimension-specific 2D CDT policy: type (2,1) or (1,2) on adjacent slices."""
    if sigma.dimension != 2:
        return False
    if any(v not in structure.time_of_vertex for v in sigma.vertices):
        return False
    times = sorted(structure.simplex_time_support(sigma))
    if len(times) != 2:
        return False
    t_lo, t_hi = times
    dt = structure._delta_t(t_lo, t_hi)
    if dt != 1:
        return False
    n_lo = sum(1 for v in sigma.vertices if structure.time_of_vertex[v] == t_lo)
    n_hi = 3 - n_lo
    return (n_lo, n_hi) in ((1, 2), (2, 1))


def _pairs(verts: Sequence[VertexId]) -> Iterable[Tuple[VertexId, VertexId]]:
    n = len(verts)
    for i in range(n):
        for j in range(i + 1, n):
            yield verts[i], verts[j]


def causal_from_cdt2d(tri) -> CausalStructure:
    """Build a CausalStructure adapter from an existing CDT2DTriangulation."""
    from spacetime.models.cdt2d.triangulation import time_of as cdt_time_of

    cfg = tri.config
    tov = {v: cdt_time_of(v, cfg.n_spatial) for v in tri.complex.vertices}
    return CausalStructure(
        complex_=tri.complex,
        time_of_vertex=tov,
        periodic_time=cfg.periodic_time,
        max_time_gap=1,
        n_time=cfg.n_time,
    )
