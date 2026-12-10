"""Causal structure foundation for simplicial complexes.

Generic causal-support checks are separate from 2D CDT admissibility policy.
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
    return type(value) is int and value >= 0


def _is_pos_int(value: object) -> bool:
    return type(value) is int and value >= 1


@dataclass
class CausalStructure:
    complex_: SimplicialComplex
    time_of_vertex: Dict[VertexId, int] = field(default_factory=dict)
    periodic_time: bool = False
    max_time_gap: int = 1
    n_time: Optional[int] = None

    def __post_init__(self) -> None:
        if type(self.periodic_time) is not bool:
            raise ValueError(f"periodic_time must be a bool, got {self.periodic_time!r}")
        if not _is_pos_int(self.max_time_gap):
            raise ValueError(f"max_time_gap must be a positive integer, got {self.max_time_gap!r}")
        if self.n_time is not None and not _is_pos_int(self.n_time):
            raise ValueError(f"n_time must be a positive integer when supplied, got {self.n_time!r}")
        for vid, t in list(self.time_of_vertex.items()):
            if type(vid) is not int or vid < 0:
                raise ValueError(f"vertex id must be a non-negative int, got {vid!r}")
            if not _is_nonneg_int(t):
                raise ValueError(f"time label must be a non-negative int, got {t!r} for vertex {vid}")
            if self.n_time is not None and t >= self.n_time:
                raise ValueError(f"time label {t} for vertex {vid} is outside [0, {self.n_time})")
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
        return set(self.time_of_vertex) == self.complex_.vertices

    def _delta_t(self, ta: int, tb: int) -> int:
        """Minimal absolute time difference; never negative.

        When periodic_time is enabled, both labels must lie in ``[0, n_time)``.
        Out-of-range labels do **not** clamp to distance 0; a value larger than
        any valid periodic gap is returned so ``edge_kind`` classifies the edge
        as INVALID.
        """
        ta_i = int(ta)
        tb_i = int(tb)
        d = abs(ta_i - tb_i)
        if self.periodic_time and self.n_time is not None and self.n_time > 0:
            n = int(self.n_time)
            if not (0 <= ta_i < n and 0 <= tb_i < n):
                # Invalid periodic labels: never report spacelike (dt==0).
                # n is strictly larger than any valid min(d, n-d) distance.
                return n
            d = min(d, n - d)
        return max(0, d)

    def edge_kind(self, a: VertexId, b: VertexId) -> EdgeKind:
        if a == b:
            return EdgeKind.INVALID
        if a not in self.time_of_vertex or b not in self.time_of_vertex:
            return EdgeKind.INVALID
        dt = self._delta_t(self.time_of_vertex[a], self.time_of_vertex[b])
        if dt == 0:
            return EdgeKind.SPACELIKE
        if dt <= self.max_time_gap:
            return EdgeKind.TIMELIKE
        return EdgeKind.INVALID

    def edges_by_kind(self) -> Dict[EdgeKind, Set[Tuple[VertexId, VertexId]]]:
        result = {EdgeKind.SPACELIKE: set(), EdgeKind.TIMELIKE: set(), EdgeKind.INVALID: set()}
        for a, b in self.complex_.edges():
            kind = self.edge_kind(a, b)
            edge = (a, b) if a < b else (b, a)
            result[kind].add(edge)
        return result

    def simplex_time_support(self, sigma: OrientedSimplex) -> Set[int]:
        return {self.time_of_vertex[v] for v in sigma.vertices if v in self.time_of_vertex}

    def is_generic_causal_support(self, sigma: OrientedSimplex) -> bool:
        if any(v not in self.time_of_vertex for v in sigma.vertices):
            return False
        times = self.simplex_time_support(sigma)
        if not times and len(sigma.vertices) > 0:
            return False
        for a, b in _pairs(sigma.vertices):
            if self.edge_kind(a, b) == EdgeKind.INVALID:
                return False
        if not self.periodic_time and times:
            if max(times) - min(times) > sigma.dimension:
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
                raise ValueError(f"expected schema_version {CAUSAL_SCHEMA_VERSION!r}, got {schema!r}")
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
            if isinstance(k, str) and k.lstrip("-").isdigit():
                vid = int(k)
            elif type(k) is int:
                vid = k
            else:
                raise ValueError(f"invalid time_of_vertex key: {k!r}")
            if vid < 0:
                raise ValueError(f"negative id in time_of_vertex: {vid}")
            if strict:
                if type(v) is not int:
                    raise ValueError(f"invalid time label for vertex {vid}: {v!r}")
                t = v
            else:
                try:
                    t = int(v)
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"invalid time_of_vertex entry {k!r}: {v!r}") from exc
            if t < 0:
                raise ValueError(f"negative time in time_of_vertex: {vid}, {t}")
            tov[vid] = t
        max_gap_raw = data.get("max_time_gap", 1)
        if strict:
            if type(max_gap_raw) is not int:
                raise ValueError(f"invalid max_time_gap: {max_gap_raw!r}")
            max_gap = max_gap_raw
        else:
            max_gap = int(max_gap_raw)
        n_time_raw = data.get("n_time")
        if n_time_raw is None:
            n_time = None
        elif strict:
            if type(n_time_raw) is not int:
                raise ValueError(f"invalid n_time: {n_time_raw!r}")
            n_time = n_time_raw
        else:
            n_time = int(n_time_raw)
        periodic_raw = data.get("periodic_time", False)
        if strict:
            if type(periodic_raw) is not bool:
                raise ValueError(f"periodic_time must be a bool, got {periodic_raw!r}")
            periodic = periodic_raw
        else:
            periodic = bool(periodic_raw)
        return cls(
            complex_=complex_,
            time_of_vertex=tov,
            periodic_time=periodic,
            max_time_gap=max_gap,
            n_time=n_time,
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
    if not _is_pos_int(structure.max_time_gap):
        issues.append(f"invalid max_time_gap: {structure.max_time_gap!r}")
    if structure.n_time is not None and not _is_pos_int(structure.n_time):
        issues.append(f"invalid n_time: {structure.n_time!r}")
    verts = complex_.vertices
    labels = structure.time_of_vertex
    missing = verts - set(labels)
    if missing:
        issues.append(f"missing time labels for vertices: {sorted(missing)[:10]}")
    extra = set(labels) - verts
    if extra:
        issues.append(f"time labels reference vertices outside complex: {sorted(extra)[:10]}")
    for vid, t in labels.items():
        if not _is_nonneg_int(t):
            issues.append(f"non-integer or negative time label for vertex {vid}: {t!r}")
            continue
        if structure.n_time is not None and t >= structure.n_time:
            issues.append(f"time label {t} for vertex {vid} outside [0, {structure.n_time})")
    try:
        by_kind = structure.edges_by_kind()
    except Exception as exc:
        issues.append(f"edge classification failed: {exc}")
        by_kind = {EdgeKind.SPACELIKE: set(), EdgeKind.TIMELIKE: set(), EdgeKind.INVALID: set()}
    n_sp = len(by_kind[EdgeKind.SPACELIKE])
    n_ti = len(by_kind[EdgeKind.TIMELIKE])
    n_inv = len(by_kind[EdgeKind.INVALID])
    if n_inv > 0:
        issues.append(f"{n_inv} invalid edges (dt too large); sample {list(by_kind[EdgeKind.INVALID])[:5]}")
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


def is_cdt2d_admissible_triangle(structure: CausalStructure, sigma: OrientedSimplex) -> bool:
    if sigma.dimension != 2:
        return False
    if any(v not in structure.time_of_vertex for v in sigma.vertices):
        return False
    times = sorted(structure.simplex_time_support(sigma))
    if len(times) != 2:
        return False
    if structure._delta_t(times[0], times[1]) != 1:
        return False
    n_lo = sum(1 for v in sigma.vertices if structure.time_of_vertex[v] == times[0])
    return (n_lo, 3 - n_lo) in ((1, 2), (2, 1))


def _pairs(verts: Sequence[VertexId]) -> Iterable[Tuple[VertexId, VertexId]]:
    n = len(verts)
    for i in range(n):
        for j in range(i + 1, n):
            yield verts[i], verts[j]


def causal_from_cdt2d(tri) -> CausalStructure:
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
