"""Causal structure foundation for simplicial complexes.

This module adds explicit time-slicing metadata, spacelike/timelike edge
classification, and causal consistency checks. It is intentionally
independent of any particular CDT move set or dimension-specific physics.

What is implemented
-------------------
* Vertex time labels (integer slices).
* Edge kind: spacelike (same slice) vs timelike (adjacent slices).
* Validation of allowed causal relationships on edges and top simplices.
* Rejection of malformed or causally inconsistent complexes.

What is *not* claimed
---------------------
* Full 2+1D (or higher) CDT triangulation construction.
* Causal dynamical moves beyond the existing 2D band-flip.
* Continuum or physical validity from metadata alone.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from spacetime.geometry.complex import SimplicialComplex
from spacetime.geometry.simplex import OrientedSimplex, VertexId


class EdgeKind(str, Enum):
    SPACELIKE = "spacelike"
    TIMELIKE = "timelike"
    INVALID = "invalid"


@dataclass
class CausalStructure:
    """Time-foliation metadata attached to a simplicial complex.

    Parameters
    ----------
    complex_ :
        Underlying combinatorial complex (topology only).
    time_of_vertex :
        Map vertex id → non-negative integer time slice.
    periodic_time :
        If True, the last and first slices are considered adjacent.
    max_time_gap :
        Maximum allowed |Δt| for a timelike edge (default 1).
    """

    complex_: SimplicialComplex
    time_of_vertex: Dict[VertexId, int] = field(default_factory=dict)
    periodic_time: bool = False
    max_time_gap: int = 1
    n_time: Optional[int] = None

    def __post_init__(self) -> None:
        if self.max_time_gap < 1:
            raise ValueError("max_time_gap must be ≥ 1")
        if self.n_time is None and self.time_of_vertex:
            self.n_time = max(self.time_of_vertex.values()) + 1

    def set_time(self, vid: VertexId, t: int) -> None:
        if t < 0:
            raise ValueError(f"time label must be non-negative, got {t}")
        if vid not in self.complex_.vertices:
            raise ValueError(f"vertex {vid} not in complex")
        self.time_of_vertex[vid] = t
        if self.n_time is None or t >= self.n_time:
            self.n_time = t + 1

    def time_of(self, vid: VertexId) -> int:
        if vid not in self.time_of_vertex:
            raise KeyError(f"no time label for vertex {vid}")
        return self.time_of_vertex[vid]

    def has_time_labels(self) -> bool:
        return len(self.time_of_vertex) == self.complex_.n_vertices() and (
            self.complex_.n_vertices() == 0 or len(self.time_of_vertex) > 0
        )

    def _delta_t(self, ta: int, tb: int) -> int:
        if self.n_time is None:
            return abs(ta - tb)
        n = self.n_time
        d = abs(ta - tb)
        if self.periodic_time and n > 0:
            d = min(d, n - d)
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
        return {self.time_of(v) for v in sigma.vertices}

    def is_causally_allowed_simplex(self, sigma: OrientedSimplex) -> bool:
        times = self.simplex_time_support(sigma)
        if not times:
            return False
        t_min, t_max = min(times), max(times)
        for a, b in _pairs(sigma.vertices):
            if self.edge_kind(a, b) == EdgeKind.INVALID:
                return False
        if not self.periodic_time:
            if t_max - t_min > sigma.dimension:
                return False
        return True

    def to_dict(self) -> dict:
        return {
            "schema_version": "causal-structure/v1",
            "periodic_time": self.periodic_time,
            "max_time_gap": self.max_time_gap,
            "n_time": self.n_time,
            "time_of_vertex": {str(k): v for k, v in sorted(self.time_of_vertex.items())},
            "complex": self.complex_.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> CausalStructure:
        complex_ = SimplicialComplex.from_dict(data["complex"])
        tov = {int(k): int(v) for k, v in data.get("time_of_vertex", {}).items()}
        return cls(
            complex_=complex_,
            time_of_vertex=tov,
            periodic_time=bool(data.get("periodic_time", False)),
            max_time_gap=int(data.get("max_time_gap", 1)),
            n_time=data.get("n_time"),
        )


@dataclass
class CausalDiagnostics:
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
    issues: List[str] = []
    complex_ = structure.complex_

    if complex_.n_vertices() > 0 and not structure.has_time_labels():
        missing = complex_.vertices - set(structure.time_of_vertex)
        issues.append(f"missing time labels for vertices: {sorted(missing)[:10]}")

    by_kind = structure.edges_by_kind()
    n_sp = len(by_kind[EdgeKind.SPACELIKE])
    n_ti = len(by_kind[EdgeKind.TIMELIKE])
    n_inv = len(by_kind[EdgeKind.INVALID])

    if n_inv > 0:
        sample = list(by_kind[EdgeKind.INVALID])[:5]
        issues.append(f"{n_inv} invalid edges (Δt too large); sample {sample}")

    all_allowed = True
    for sigma in complex_.top_simplices():
        if not structure.is_causally_allowed_simplex(sigma):
            all_allowed = False
            issues.append(f"causally disallowed simplex {sigma.vertices}")
            if len(issues) > 20:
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
