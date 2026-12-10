"""Dimension-independent discrete geometry primitives.

Modules
-------
simplex
    OrientedSimplex with canonical vertex ordering and orientation.
complex
    SimplicialComplex: topology only (no embedding, no causal labels).
boundary
    Oriented boundary operator and ∂² = 0 check.
validation
    Structural (non-manifold) diagnostics.
causal
    Optional time-foliation metadata, spacelike/timelike edges, causal checks.

Topology, embedding, and causal structure are deliberately separated so that
2D CDT continues to work unchanged while higher-dimensional foundations can
be added without rewriting the existing sampler.
"""

from spacetime.geometry.complex import SimplicialComplex
from spacetime.geometry.simplex import OrientedSimplex, VertexId
from spacetime.geometry.boundary import boundary, boundary_square_is_zero
from spacetime.geometry.validation import GeometryDiagnostics, validate_complex
from spacetime.geometry.causal import (
    CausalStructure,
    CausalDiagnostics,
    EdgeKind,
    validate_causal,
    causal_from_cdt2d,
    is_cdt2d_admissible_triangle,
    CAUSAL_SCHEMA_VERSION,
)

__all__ = [
    "SimplicialComplex",
    "OrientedSimplex",
    "VertexId",
    "boundary",
    "boundary_square_is_zero",
    "GeometryDiagnostics",
    "validate_complex",
    "CausalStructure",
    "CausalDiagnostics",
    "EdgeKind",
    "validate_causal",
    "causal_from_cdt2d",
    "is_cdt2d_admissible_triangle",
    "CAUSAL_SCHEMA_VERSION",
]
