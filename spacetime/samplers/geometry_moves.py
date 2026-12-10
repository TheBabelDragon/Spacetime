"""Geometry-changing Markov moves for 2D CDT triangulations.

Moves
-----
**Band-local (2,2) edge flip.** Within a fixed time-gap between slices
``t_lo`` and ``t_hi``, the two triangles covering one spatial plaquette may
be rewired between the flat diagonal pair and the crossed diagonal pair
when both pairings remain valid (1,2)/(2,1) CDT triangles.

Spatial shear (vertex relabeling within a time slice) is **not** used as a
geometry-generating move: under foliation-preserving cyclic spatial
relabelings it is gauge-equivalent to the identity on the band-flip orbit
and is retained only as a diagnostic tool.

Proposal kernel and Metropolis-Hastings
---------------------------------------
Let ``L(g)`` be the set of legal band-flip addresses ``(t_lo, x)`` at
configuration ``g``. The proposal:

1. If ``L(g)`` is empty, the proposal is invalid (counted, rejected).
2. Otherwise pick ``a`` in ``L(g)`` uniformly and set ``g' = flip(g, a)``.

Then ``q(g -> g') = 1 / |L(g)|``. The reverse address is the same ``a``
(involution), so ``q(g' -> g) = 1 / |L(g')|``.

Acceptance (full Metropolis-Hastings):

    alpha = min(1, exp(-(S(g') - S(g))) * |L(g)| / |L(g')|)

With default ``S = kappa2 * N2`` and moves that preserve ``N2``, Delta S = 0
and alpha reduces to ``min(1, |L(g)| / |L(g')|)``.

Isomorphism
-----------
``iso_signature`` canonicalizes each band by cyclic spatial rotation of its
flat/crossed plaquette code (and the band sequence if periodic in time).
It is the diversity measure for geometries in the **band-flip orbit** of the
flat cylinder/torus. Report ``distinct_iso_classes``, not raw fingerprints,
when claiming distinct geometries.

Non-claims
----------
Finite sweeps do not imply equilibrium. Distinct iso-classes do not imply
statistically independent samples without autocorrelation diagnostics.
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
    """All addresses (t_lo, x) at which a band flip is currently legal."""
    cfg = tri.config
    N = cfg.n_spatial
    out: List[Address] = []
    for t_lo, _t_hi in _time_pairs(cfg):
        for x in range(N):
            if try_band_flip(tri, t_lo, x) is not None:
                out.append((t_lo, x))
    return out


def proposal_probability(tri: CDT2DTriangulation, address: Address) -> float:
    """q(g -> flip(g, address)) under uniform selection among legal flips."""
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


def _min_rotation(seq: Sequence[int]) -> Tuple[int, ...]:
    if not seq:
        return ()
    n = len(seq)
    best = tuple(seq)
    for k in range(1, n):
        rot = tuple(list(seq[k:]) + list(seq[:k]))
        if rot < best:
            best = rot
    return best


def _band_pattern(tri: CDT2DTriangulation, t_lo: int, t_hi: int) -> Tuple[int, ...]:
    cfg = tri.config
    N = cfg.n_spatial
    codes: List[int] = []
    for x in range(N):
        x_next = (x + 1) % N
        a = vertex_id(t_lo, x, N)
        b = vertex_id(t_lo, x_next, N)
        c = vertex_id(t_hi, x, N)
        d = vertex_id(t_hi, x_next, N)
        flat = tri.complex.has_simplex((a, b, c)) and tri.complex.has_simplex((b, c, d))
        crossed = tri.complex.has_simplex((a, b, d)) and tri.complex.has_simplex((a, c, d))
        if flat and not crossed:
            codes.append(0)
        elif crossed and not flat:
            codes.append(1)
        else:
            codes.append(2)
    return _min_rotation(codes)


def iso_signature(tri: CDT2DTriangulation) -> str:
    """Foliation-preserving cyclic-normalized signature for the band-flip orbit."""
    cfg = tri.config
    bands = [_band_pattern(tri, t_lo, t_hi) for t_lo, t_hi in _time_pairs(cfg)]
    if cfg.periodic_time and bands:
        n = len(bands)
        best = tuple(bands)
        for k in range(1, n):
            rot = tuple(bands[k:] + bands[:k])
            if rot < best:
                best = rot
        bands_key = best
    else:
        bands_key = tuple(bands)
    payload = {
        "n_spatial": cfg.n_spatial,
        "n_time": cfg.n_time,
        "periodic_time": cfg.periodic_time,
        "bands": [list(b) for b in bands_key],
    }
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def geometry_fingerprint(tri: CDT2DTriangulation) -> str:
    """Label-dependent SHA-256 of full triangulation serialization."""
    payload = json.dumps(tri.to_dict(), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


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
        """One Metropolis-Hastings band-flip step. Returns True if accepted."""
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
