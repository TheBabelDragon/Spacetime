"""Spacetime — Quantum Geometry & Gravity Research Engine.

v0.5: Statistical validation layer over independent 2D CDT geometry ensembles.
"""

__version__ = "0.5.0"

from spacetime.geometry.complex import SimplicialComplex
from spacetime.geometry.simplex import OrientedSimplex, VertexId

__all__ = [
    "SimplicialComplex",
    "OrientedSimplex",
    "VertexId",
    "__version__",
]
