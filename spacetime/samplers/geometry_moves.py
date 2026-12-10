"""Geometry-changing Markov moves for 2D CDT triangulations.

Moves
-----
**Band-local (2,2) edge flip.** Within a fixed time-gap between slices
``t_lo`` and ``t_hi``, the two triangles covering one spatial plaquette may
be rewired between the flat diagonal pair and the crossed diagonal pair
when both pairings remain valid (1,2)/(2,1) CDT triangles.

Spatial shear is **not** used as a geometry-generating move (diagnostic only).

Proposal kernel and Metropolis-Hastings
---------------------------------------
Let ``L(g)`` be the set of legal band-flip addresses at configuration ``g``.
Pick ``a`` uniformly in ``L(g)`` (if nonempty). Then
``q(g -> g') = 1/|L(g)|`` and ``q(g' -> g) = 1/|L(g')|`` (involution).

Acceptance (full Metropolis-Hastings):

    alpha = min(1, exp(-(S(g') - S(g))) * |L(g)| / |L(g')|)

With default ``S = kappa2 * N2`` and moves that preserve ``N2``, Delta S = 0.

Canonical signature (allowed isomorphisms)
------------------------------------------
Allowed vertex relabelings for ``iso_signature`` (orientation-preserving):

* Preserve the causal foliation (time index of every vertex fixed).
* Act as the **same** cyclic spatial shift on every time slice
  (global spatial rotation of the cylinder/torus).
* If ``periodic_time``: cyclic permutation of the band sequence
  (time rotation of the torus).

Not allowed:

* Independent (slice-dependent) spatial shifts — change inter-slice incidence.
* Global spatial reflection / orientation reversal — oriented geometries
  that differ by a mirror remain distinct.

``iso_signature`` forms coordinate band plaquette codes and takes the
lexicographically minimal image under the allowed group. Relative
inter-band alignment is preserved because every band receives the same
spatial shift.

This is a canonical form for the restricted CDT band-code representation
under that group. ``distinct_iso_classes`` counts equivalence classes under
this explicitly defined band-code symmetry group. Tests compare
``iso_signature`` against an independent triangulation-level orbit oracle
(vertex bijections applied to actual simplex sets), not against another
band-code transform.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

from spacetime.models.cdt2d.action import ActionParameters, regge_action_2d
from spacetime.models.cdt2d.triangulation import (
    CDT2DConfig,
    CDT2DTriangulation,
    space_of,
    time_of,
    vertex_id,
)
from spacetime.models.cdt2d.validation import validate_cdt2d

Address = Tuple[int, int]


@dataclass
class MoveStats:
    attempted: int = 0
    accepted: int = 0
    rejected: int = 0
    invalid: int = 0

    @property
    def acceptance_rate(self) -> float:
        return self.accepted / self.attempted if self.attempted else 0.0

    def to_dict(self) -> dict:
        return {
            "attempted": self.attempted,
            "accepted": self.accepted,
            "rejected": self.rejected,
            "invalid": self.invalid,
            "acceptance_rate": self.acceptance_rate,
        }


def _time_pairs(cfg: CDT2DConfig) -> List[Tuple[int, int]]:
    T = cfg.n_time
    pairs = [(t, t + 1) for t in range(T - 1)]
    if cfg.periodic_time:
        pairs.append((T - 1, 0))
    return pairs


def try_band_flip(
    tri: CDT2DTriangulation,
    t_lo: int,
    x: int,
) -> Optional[CDT2DTriangulation]:
    """Attempt a local (2,2) rewiring at plaquette (t_lo, x). Does not mutate tri."""
    cfg = tri.config
    N = cfg.n_spatial
    T = cfg.n_time
    t_hi = (t_lo + 1) % T if cfg.periodic_time and t_lo == T - 1 else t_lo + 1
    if not cfg.periodic_time and t_lo >= T - 1:
        return None
    if t_lo < 0 or x < 0 or x >= N:
        return None

    x_next = (x + 1) % N
    a = vertex_id(t_lo, x, N)
    b = vertex_id(t_lo, x_next, N)
    c = vertex_id(t_hi, x, N)
    d = vertex_id(t_hi, x_next, N)

    new = CDT2DTriangulation.from_dict(tri.to_dict())

    def has(u: int, v: int, w: int) -> bool:
        return new.complex.has_simplex((u, v, w))

    flat_present = has(a, b, c) and has(b, c, d)
    crossed_present = has(a, b, d) and has(a, c, d)

    if flat_present and not crossed_present:
        new.complex.remove_simplex((a, b, c))
        new.complex.remove_simplex((b, c, d))
        new.triangle_types.pop(tuple(sorted((a, b, c))), None)
        new.triangle_types.pop(tuple(sorted((b, c, d))), None)
        try:
            new.add_triangle(a, b, d)
            new.add_triangle(a, c, d)
        except ValueError:
            return None
    elif crossed_present and not flat_present:
        new.complex.remove_simplex((a, b, d))
        new.complex.remove_simplex((a, c, d))
        new.triangle_types.pop(tuple(sorted((a, b, d))), None)
        new.triangle_types.pop(tuple(sorted((a, c, d))), None)
        try:
            new.add_triangle(a, b, c)
            new.add_triangle(b, c, d)
        except ValueError:
            return None
    else:
        return None

    if not validate_cdt2d(new).ok:
        return None
    return new


def legal_band_flips(tri: CDT2DTriangulation) -> List[Address]:
    cfg = tri.config
    N = cfg.n_spatial
    out: List[Address] = []
    for t_lo, _t_hi in _time_pairs(cfg):
        for x in range(N):
            if try_band_flip(tri, t_lo, x) is not None:
                out.append((t_lo, x))
    return out


def proposal_probability(tri: CDT2DTriangulation, address: Address) -> float:
    legal = legal_band_flips(tri)
    if not legal or address not in legal:
        return 0.0
    return 1.0 / len(legal)


def try_spatial_shear(
    tri: CDT2DTriangulation,
    slice_t: int,
    shift: int,
) -> Optional[CDT2DTriangulation]:
    """Label-level spatial shear (diagnostic only; not used by the sampler)."""
    cfg = tri.config
    N = cfg.n_spatial
    T = cfg.n_time
    if shift % N == 0:
        return None
    if slice_t < 0 or slice_t >= T:
        return None

    new = CDT2DTriangulation.from_dict(tri.to_dict())
    old_triangles = list(new.complex.top_simplices())
    for s in list(new.complex.top_simplices()):
        new.complex.remove_simplex(s.key)
    new.triangle_types.clear()

    def remap(v: int) -> int:
        t = time_of(v, N)
        if t != slice_t:
            return v
        x = space_of(v, N)
        return vertex_id(t, (x + shift) % N, N)

    for s in old_triangles:
        verts = tuple(remap(v) for v in s.vertices)
        try:
            new.add_triangle(*verts, orientation=s.orientation)
        except ValueError:
            return None

    if not validate_cdt2d(new).ok:
        return None
    return new


def _plaquette_code(tri: CDT2DTriangulation, t_lo: int, t_hi: int, x: int) -> int:
    """0 = flat diagonals, 1 = crossed, 2 = other."""
    N = tri.config.n_spatial
    x_next = (x + 1) % N
    a = vertex_id(t_lo, x, N)
    b = vertex_id(t_lo, x_next, N)
    c = vertex_id(t_hi, x, N)
    d = vertex_id(t_hi, x_next, N)
    flat = tri.complex.has_simplex((a, b, c)) and tri.complex.has_simplex((b, c, d))
    crossed = tri.complex.has_simplex((a, b, d)) and tri.complex.has_simplex((a, c, d))
    if flat and not crossed:
        return 0
    if crossed and not flat:
        return 1
    return 2


def _raw_band_codes(tri: CDT2DTriangulation) -> Tuple[Tuple[int, ...], ...]:
    """Band plaquette codes in coordinate order (no normalization)."""
    cfg = tri.config
    N = cfg.n_spatial
    bands: List[Tuple[int, ...]] = []
    for t_lo, t_hi in _time_pairs(cfg):
        codes = tuple(_plaquette_code(tri, t_lo, t_hi, x) for x in range(N))
        bands.append(codes)
    return tuple(bands)


def _shift_bands(
    bands: Tuple[Tuple[int, ...], ...], shift: int
) -> Tuple[Tuple[int, ...], ...]:
    """Apply the same cyclic spatial shift to every band."""
    if not bands:
        return bands
    n = len(bands[0])
    s = shift % n
    if s == 0:
        return bands
    return tuple(b[s:] + b[:s] for b in bands)


def _reflect_bands(
    bands: Tuple[Tuple[int, ...], ...]
) -> Tuple[Tuple[int, ...], ...]:
    """Global spatial reflection of band codes (diagnostic; not an allowed iso)."""
    return tuple(tuple(reversed(b)) for b in bands)


def iso_signature(tri: CDT2DTriangulation) -> str:
    """Canonical signature under orientation-preserving global spatial shifts.

    Allowed isomorphisms (explicit):
      - Preserve time labels (causal foliation).
      - Same cyclic spatial shift on every time slice.
      - If ``periodic_time``: cyclic permutation of the band sequence.

    Not allowed:
      - Independent per-slice spatial shifts.
      - Global spatial reflection / orientation reversal (oriented geometries
        that differ by a mirror are kept distinct).

    Algorithm: form the tuple of coordinate band codes; take the
    lexicographically minimal image under all global spatial shifts
    (and time-band rotations when periodic). Every band receives the same
    spatial shift, so relative inter-band alignment is preserved.
    """
    cfg = tri.config
    raw = _raw_band_codes(tri)
    n = cfg.n_spatial
    candidates: List[Tuple[Tuple[int, ...], ...]] = []

    for s in range(max(n, 1)):
        shifted = _shift_bands(raw, s)
        if cfg.periodic_time and shifted:
            m = len(shifted)
            for t in range(m):
                candidates.append(shifted[t:] + shifted[:t])
        else:
            candidates.append(shifted)

    best = min(candidates) if candidates else raw
    payload = {
        "n_spatial": cfg.n_spatial,
        "n_time": cfg.n_time,
        "periodic_time": cfg.periodic_time,
        "bands": [list(b) for b in best],
        "iso_group": "foliation_preserving_global_spatial_shift",
    }
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def geometry_fingerprint(tri: CDT2DTriangulation) -> str:
    """Label-dependent SHA-256 of full triangulation serialization."""
    payload = json.dumps(tri.to_dict(), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def apply_global_spatial_shift(tri: CDT2DTriangulation, shift: int) -> CDT2DTriangulation:
    """Apply the same spatial shift to every time slice (allowed isomorphism)."""
    cfg = tri.config
    N = cfg.n_spatial
    if shift % N == 0:
        return CDT2DTriangulation.from_dict(tri.to_dict())
    cur = tri
    for t in range(cfg.n_time):
        nxt = try_spatial_shear(cur, slice_t=t, shift=shift % N)
        if nxt is None:
            raise RuntimeError(f"global shift failed at slice {t}")
        cur = nxt
    return cur


def _triangle_key_set(tri: CDT2DTriangulation) -> frozenset:
    """Unordered set of sorted vertex triples (label-dependent)."""
    return frozenset(tuple(sorted(s.vertices)) for s in tri.complex.top_simplices())


def apply_allowed_vertex_map(
    tri: CDT2DTriangulation,
    *,
    spatial_shift: int = 0,
    time_shift: int = 0,
) -> frozenset:
    """Image of the triangle set under an allowed orientation-preserving map.

    Vertex map: (t, x) -> ((t + time_shift) mod T, (x + spatial_shift) mod N).
    ``time_shift`` must be 0 unless ``periodic_time``.
    Operates on actual simplex vertices — independent of band-code machinery.
    """
    cfg = tri.config
    N = cfg.n_spatial
    T = cfg.n_time
    if time_shift % T != 0 and not cfg.periodic_time:
        raise ValueError("time_shift only allowed when periodic_time is True")
    ss = spatial_shift % N
    ts = time_shift % T if cfg.periodic_time else 0

    def map_v(v: int) -> int:
        t = time_of(v, N)
        x = space_of(v, N)
        return vertex_id((t + ts) % T, (x + ss) % N, N)

    out = []
    for s in tri.complex.top_simplices():
        out.append(tuple(sorted(map_v(v) for v in s.vertices)))
    return frozenset(out)


def triangulations_equivalent_under_allowed_iso(
    a: CDT2DTriangulation,
    b: CDT2DTriangulation,
) -> bool:
    """Independent reference oracle: true iff some allowed vertex bijection
    maps the triangle set of ``a`` onto that of ``b``.

    Enumerates global spatial shifts and (if periodic) time shifts; applies
    each map to the actual vertices of ``a``; compares resulting simplex sets
    to ``b``. Does **not** use band codes or ``iso_signature``.
    """
    if a.config.n_spatial != b.config.n_spatial:
        return False
    if a.config.n_time != b.config.n_time:
        return False
    if a.config.periodic_time != b.config.periodic_time:
        return False
    target = _triangle_key_set(b)
    N = a.config.n_spatial
    T = a.config.n_time
    time_shifts = range(T) if a.config.periodic_time else (0,)
    for ss in range(N):
        for ts in time_shifts:
            if apply_allowed_vertex_map(a, spatial_shift=ss, time_shift=ts) == target:
                return True
    return False


def triangles_from_band_codes(
    cfg: CDT2DConfig,
    bands: Tuple[Tuple[int, ...], ...],
) -> frozenset:
    """Reconstruct the expected triangle vertex-set from coordinate band codes.

    Code 0 → flat diagonals; code 1 → crossed. Independent check that band
    codes completely determine the triangulation on the supported representation.
    """
    N = cfg.n_spatial
    pairs = _time_pairs(cfg)
    if len(bands) != len(pairs):
        raise ValueError("band count does not match time-gap count")
    tris = []
    for (t_lo, t_hi), codes in zip(pairs, bands):
        if len(codes) != N:
            raise ValueError("band width does not match n_spatial")
        for x, code in enumerate(codes):
            x_next = (x + 1) % N
            a = vertex_id(t_lo, x, N)
            b = vertex_id(t_lo, x_next, N)
            c = vertex_id(t_hi, x, N)
            d = vertex_id(t_hi, x_next, N)
            if code == 0:
                tris.append(tuple(sorted((a, b, c))))
                tris.append(tuple(sorted((b, c, d))))
            elif code == 1:
                tris.append(tuple(sorted((a, b, d))))
                tris.append(tuple(sorted((a, c, d))))
            else:
                raise ValueError(f"unsupported plaquette code {code}")
    return frozenset(tris)


@dataclass
class IndependentGeometrySampler:
    """Markov-chain sampler over band-flip connectivity of 2D CDT geometries."""

    cdt_config: CDT2DConfig
    seed: int
    n_sweeps: int = 50
    action_params: ActionParameters = field(default_factory=ActionParameters)

    def __post_init__(self) -> None:
        import random

        self.rng = random.Random(self.seed)
        self.stats = MoveStats()
        self.triangulation = CDT2DTriangulation(self.cdt_config)
        self.triangulation.build_flat_cylinder()
        diag = validate_cdt2d(self.triangulation)
        if not diag.ok:
            raise RuntimeError(f"initial flat geometry invalid:\n{diag.summary()}")

    def current_action(self) -> float:
        return float(regge_action_2d(self.triangulation, self.action_params))

    def step(self) -> bool:
        self.stats.attempted += 1
        legal = legal_band_flips(self.triangulation)
        if not legal:
            self.stats.invalid += 1
            self.stats.rejected += 1
            return False

        t_lo, x = legal[self.rng.randrange(len(legal))]
        n_forward = len(legal)
        proposed = try_band_flip(self.triangulation, t_lo, x)
        if proposed is None:
            self.stats.invalid += 1
            self.stats.rejected += 1
            return False

        n_reverse = len(legal_band_flips(proposed))
        if n_reverse == 0:
            self.stats.rejected += 1
            return False

        s_old = self.current_action()
        s_new = float(regge_action_2d(proposed, self.action_params))
        delta = s_new - s_old
        log_ratio = -delta + math.log(n_forward) - math.log(n_reverse)
        if log_ratio >= 0.0 or self.rng.random() < math.exp(log_ratio):
            self.triangulation = proposed
            self.stats.accepted += 1
            return True
        self.stats.rejected += 1
        return False

    def run_sweeps(self, n: Optional[int] = None) -> MoveStats:
        n = self.n_sweeps if n is None else n
        for _ in range(n):
            self.step()
        return self.stats

    def sample_one(self) -> CDT2DTriangulation:
        self.triangulation = CDT2DTriangulation(self.cdt_config)
        self.triangulation.build_flat_cylinder()
        self.stats = MoveStats()
        self.run_sweeps()
        return CDT2DTriangulation.from_dict(self.triangulation.to_dict())

    def snapshot(self) -> dict:
        return {
            "seed": self.seed,
            "n_sweeps": self.n_sweeps,
            "stats": self.stats.to_dict(),
            "action": self.current_action(),
            "fingerprint": geometry_fingerprint(self.triangulation),
            "iso_signature": iso_signature(self.triangulation),
            "triangulation": self.triangulation.to_dict(),
        }
