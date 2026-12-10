"""Geometry-changing Markov moves for 2D CDT triangulations.

This module defines explicit, validity-preserving combinatorial moves that
alter connectivity while preserving causal foliation, spatial S¹ topology
per slice, and (1,2)/(2,1) triangle types.

Moves implemented
-----------------
1. **Band-local (2,2) edge flip** (Alexander-type on a space-time band):
   Within a fixed time-gap between slices t and t+1, two adjacent triangles
   sharing a timelike edge may be rewired to the alternate diagonal when the
   resulting pair remains two valid (1,2)/(2,1) triangles.

2. **Spatial shear** (combinatorial shift of a single slice relative to its
   neighbours): cyclically offsets the spatial labelling of one interior
   slice and rebuilds the adjacent bands. This changes global connectivity
   relative to the flat cylinder while preserving all CDT invariants.

Proposal probabilities and detailed balance
-------------------------------------------
- At each step, with probability ``shear_probability`` propose a spatial
  shear; otherwise propose a band flip.
- **Shear proposal:** pick slice ``t`` uniformly in ``{0,...,T-1}`` and
  nonzero shift ``s`` uniformly in ``{1,...,N-1}``. The reverse move is
  ``(t, N-s mod N)``, which has the same selection probability, so
  ``q(g	o g') = q(g'	o g)`` for shear transitions.
- **Band-flip proposal:** pick a time-gap index and spatial site uniformly
  among legal plaquettes. The flip is an involution on a given plaquette,
  and the reverse uses the same ``(t_lo, x)``, so ``q`` is symmetric.
- Acceptance uses Metropolis–Hastings. With symmetric ``q``, the Hastings
  ratio is 1 and the acceptance probability is ``min(1, exp(-ΔS))`` with
  the 2D Regge action.
- Invalid proposals (failing ``validate_cdt2d``) are rejected and counted
  separately; they do not contribute to the equilibrium measure.
- **No claim** is made that a finite number of sweeps has reached
  equilibrium, nor that samples are statistically independent without
  autocorrelation diagnostics.

Move statistics record attempted / accepted / rejected / invalid counts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from spacetime.models.cdt2d.action import ActionParameters, regge_action_2d
from spacetime.models.cdt2d.triangulation import (
    CDT2DConfig,
    CDT2DTriangulation,
    space_of,
    time_of,
    vertex_id,
)
from spacetime.models.cdt2d.validation import validate_cdt2d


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


def try_spatial_shear(
    tri: CDT2DTriangulation,
    slice_t: int,
    shift: int,
) -> Optional[CDT2DTriangulation]:
    """Cyclically shift spatial labels on slice ``slice_t`` by ``shift`` mod N.

    Returns a new triangulation or None if the move is not applicable.
    """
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

    diag = validate_cdt2d(new)
    if not diag.ok:
        return None
    return new


def try_band_flip(
    tri: CDT2DTriangulation,
    t_lo: int,
    x: int,
) -> Optional[CDT2DTriangulation]:
    """Attempt a local (2,2) rewiring in the band between t_lo and t_hi."""
    cfg = tri.config
    N = cfg.n_spatial
    T = cfg.n_time
    t_hi = (t_lo + 1) % T if cfg.periodic_time and t_lo == T - 1 else t_lo + 1
    if not cfg.periodic_time and t_lo >= T - 1:
        return None

    x_next = (x + 1) % N
    a = vertex_id(t_lo, x, N)
    b = vertex_id(t_lo, x_next, N)
    c = vertex_id(t_hi, x, N)
    d = vertex_id(t_hi, x_next, N)

    new = CDT2DTriangulation.from_dict(tri.to_dict())

    def has(u, v, w) -> bool:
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

    diag = validate_cdt2d(new)
    if not diag.ok:
        return None
    return new


def geometry_fingerprint(tri: CDT2DTriangulation) -> str:
    """SHA-256 of canonical triangulation serialization."""
    import hashlib
    import json

    payload = json.dumps(tri.to_dict(), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass
class IndependentGeometrySampler:
    """Markov-chain sampler producing independently evolved CDT geometries.

    Starts from the flat cylinder/torus and applies a mixture of spatial-shear
    and band-flip proposals. Each call to ``sample_one`` runs a fixed number
    of sweeps from a fresh flat initial condition with a dedicated seed,
    yielding geometries that can differ in connectivity.
    """

    cdt_config: CDT2DConfig
    seed: int
    n_sweeps: int = 50
    action_params: ActionParameters = field(default_factory=ActionParameters)
    shear_probability: float = 0.5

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

    def _propose(self) -> Optional[CDT2DTriangulation]:
        cfg = self.cdt_config
        N = cfg.n_spatial
        T = cfg.n_time
        if self.rng.random() < self.shear_probability:
            t = self.rng.randrange(T)
            shift = self.rng.randrange(1, N)
            return try_spatial_shear(self.triangulation, t, shift)
        if cfg.periodic_time:
            t_lo = self.rng.randrange(T)
        else:
            if T < 2:
                return None
            t_lo = self.rng.randrange(T - 1)
        x = self.rng.randrange(N)
        return try_band_flip(self.triangulation, t_lo, x)

    def step(self) -> bool:
        """One Metropolis–Hastings step. Returns True if accepted.

        Proposal kernel is constructed to be symmetric (see module docstring):
        q(g → g') = q(g' → g), so the Hastings ratio is 1 and Metropolis
        reduces to accept with probability min(1, exp(-(S(g')-S(g)))).
        """
        import math

        self.stats.attempted += 1
        proposed = self._propose()
        if proposed is None:
            self.stats.invalid += 1
            self.stats.rejected += 1
            return False
        s_old = self.current_action()
        s_new = float(regge_action_2d(proposed, self.action_params))
        delta = s_new - s_old
        # Symmetric proposal ⇒ Hastings ratio = 1
        log_accept = -delta
        if log_accept >= 0.0 or self.rng.random() < math.exp(log_accept):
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
        """Reset to flat, run sweeps, return a deep copy of the geometry."""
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
            "triangulation": self.triangulation.to_dict(),
        }
