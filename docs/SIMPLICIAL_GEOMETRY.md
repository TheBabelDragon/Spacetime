# Simplicial Geometry (v0.6)

Dimension-independent geometry foundation for Spacetime.
This release prepares the data model for higher-dimensional CDT without rewriting the existing 2D engine.

## Implemented and tested

| Area | Status |
|------|--------|
| Oriented simplices, canonical identity under vertex permutation | Implemented + tested (dims 0–3) |
| SimplicialComplex (topology only) | Implemented + tested |
| Boundary operator, ∂² = 0 | Implemented + tested (edges, triangles, tetrahedra) |
| Incidence, adjacency, connected components | Implemented + tested |
| Versioned serialization `simplicial-complex/v1` (strict + legacy path) | Implemented + tested |
| CausalStructure: time labels, spacelike/timelike edges | Implemented + tested |
| Generic causal-support validator (`validate_causal`) | Implemented + tested |
| 2D CDT admissibility policy (`is_cdt2d_admissible_triangle`) | Implemented + tested (separate from generic) |
| `causal_from_cdt2d` adapter | Implemented + tested |
| Dimension-aware `measure_complex_geometry` | Implemented + tested |
| Compatibility with v0.5 `measure_geometry` / manifests | Preserved + tested |
| Strict integer/bool typing in deserialization | Implemented + tested |
| Periodic-time label range validation | Implemented + tested |

Dedicated test module: `tests/test_causal_geometry.py` (dimensions 0, 1, 2, 3; causal failure modes; serialization contracts).

## Separation of concerns

```
Topology          SimplicialComplex / OrientedSimplex
                  (no coordinates, no time labels)

Causal metadata   CausalStructure
                  (time labels, edge kinds, generic support checks)

CDT policy        is_cdt2d_admissible_triangle (2D only)
                  CDT2DTriangulation validation (existing)

Embedding         not in this layer
```

### Generic vs CDT rules

- **`validate_causal` / `is_generic_causal_support`**
  Label completeness, edge gap limits, and a **heuristic** span check
  (`t_max - t_min ≤ dim` when non-periodic).
  This is **not** a physical CDT admissibility condition.

- **`is_cdt2d_admissible_triangle`**
  Explicit 2D CDT rule: triangles of type (2,1) or (1,2) on adjacent slices.
  A generically accepted 3-simplex is **never** claimed to be a valid 2+1D CDT tetrahedron.

## Serialization contracts

- Complexes emit and require `schema_version: "simplicial-complex/v1"` under strict load.
- Causal structures emit and require `schema_version: "causal-structure/v1"`.
- Strict mode rejects: missing schema, bool/float where ints are required, non-bool `periodic_time`,
  duplicate vertex IDs, top simplices whose dimension ≠ complex dimension, simplex vertices
  absent from the serialized vertex list, invalid orientations.
- Explicit `strict=False` legacy path omits the schema key requirement but still validates numeric bounds.

## Structural validation (what is and is not checked)

Implemented: connectivity components, ∂² = 0 on top simplices, dimension consistency of stored tops,
duplicate opposite-orientation rejection.

**Not** implemented: full manifold / link-condition certification, pseudo-manifold edge-sharing counts
beyond the existing 2D closed-surface heuristic.

## Remaining work for 2+1D CDT (not in v0.6)

- Causal 3-simplex constructors with types (1,3), (2,2), (3,1).
- Higher-dimensional Pachner / (2,3) moves and detailed-balance proposals.
- Manifold and link-condition validation.
- Continuum-limit or physical claims (explicitly out of scope).

## Non-claims

- Data structures alone do not establish continuum geometry or gravitational dynamics.
- Passing generic causal-support checks does not imply CDT physical validity in any dimension.
- Dimensions 0–3 combinatorial primitives are tested; 2+1D spacetime simulation is not.
