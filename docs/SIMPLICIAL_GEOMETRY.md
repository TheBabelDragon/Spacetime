# Simplicial Geometry Architecture (v0.6)

## Purpose

v0.6 establishes a **dimension-independent geometry foundation** so the simulation is no longer structurally restricted to 2D, while preserving the existing 2D CDT implementation and its reproducibility guarantees.

This release does **not** implement full 2+1D CDT (no 3-simplex causal triangulation constructor, no 2+1D moves, no 2+1D continuum claims).

## Layer separation

| Layer | Module(s) | Responsibility |
|-------|-----------|----------------|
| Topology | `geometry.simplex`, `geometry.complex`, `geometry.boundary` | Oriented simplices, incidence, boundary operator, combinatorial identity |
| Structural validation | `geometry.validation` | Connectivity, ∂² = 0, dimension consistency (not manifold checks) |
| Causal metadata | `geometry.causal` | Time labels, spacelike/timelike edges, causal consistency |
| 2D CDT model | `models.cdt2d` | Foliation, (2,1)/(1,2) triangles, flat cylinder/torus, existing moves |
| Observables | `observables.geometry_obs`, `observables.combinatorics` | Versioned 2D suite (unchanged) + dimension-aware complex summaries |

Topology does not know about time. Causal structure is an optional overlay. Embedding / coordinates are not part of this layer.

## Data model

### OrientedSimplex

* A k-simplex is (k+1) distinct vertices plus an orientation ±1.
* Canonical form: vertices sorted ascending, orientation relative to that order.
* `OrientedSimplex.from_vertices` reduces any ordering via permutation parity.
* Identity (`key`) is the sorted vertex tuple — independent of presentation order.

### SimplicialComplex

* Stores oriented **top** simplices of a fixed maximum dimension.
* Lower faces are derived via the boundary operator / combinatorial enumeration.
* Serialization schema: `simplicial-complex/v1` (deterministic key order).

### CausalStructure

* Maps each vertex to a non-negative integer time slice.
* Classifies edges: `spacelike` (Δt = 0), `timelike` (0 < Δt ≤ max_time_gap), `invalid`.
* Validates that top simplices occupy a causally allowed set of slices.
* Schema: `causal-structure/v1`.
* Adapter `causal_from_cdt2d` exposes the existing 2D foliation without rewriting CDT2D.

## Compatibility strategy for 2D CDT

* `CDT2DTriangulation` continues to own its own `triangle_types`, band codes, and validation.
* Existing v0.5 observables (`measure_geometry`, triangle/vertex counts, crossed-plaquette fraction, iso_signature) are unchanged in name and semantics.
* New `measure_complex_geometry` operates on any `SimplicialComplex` and adds dimension metadata; for dim = 2 it also emits the familiar `triangle_count` alias.
* Statistical ensemble runner and Observatory panel consume the same JSON shapes as v0.5.

## What is implemented vs remaining for 2+1D CDT

**Implemented (v0.6)**

* Dimension-independent oriented simplices and complexes (dims 0–3 tested).
* Canonical identity under vertex permutations.
* Boundary operator and ∂² = 0.
* Causal time labels, edge kinds, and consistency validation.
* Versioned, deterministic serialization with round-trip tests.
* Dimension-aware combinatorial observables.
* Full backward compatibility with 2D CDT + v0.5 stats.

**Not implemented (future work)**

* Construction of causal 3-simplices (tetrahedra of types (1,3), (2,2), (3,1)).
* 2+1D Pachner / CDT moves and ergodicity arguments.
* Spatial 2-sphere (or higher) triangulations per slice.
* Continuum-limit analysis or physical claims in 2+1D.
* Manifold / pseudo-manifold certification beyond structural checks.

## Non-claims

* Data structures alone do not imply physical spacetime.
* Passing causal validation does not imply a valid CDT configuration in dimensions > 2.
* No change to the meaning of existing 2D observables or ensemble diagnostics.
