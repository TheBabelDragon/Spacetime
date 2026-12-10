# Independent CDT Geometry Ensembles (v0.4)

Authoritative path: **Python** (`spacetime.ensemble.independent`, `spacetime.samplers.geometry_moves`).

## Experiment classes

| Class | Geometry | Variability |
|-------|----------|-------------|
| `fixed_geometry_sampling_ensemble` (v0.3) | Identical flat cylinder/torus | Diffusion start-vertex sampling only |
| `independent_geometry_ensemble` (v0.4) | Band-flip Markov evolution | Connectivity classes under the band-code symmetry group below |

## Geometry-generating move

Only the **band-local (2,2) edge flip** is used. Spatial shear is diagnostic only.

## Proposal probabilities and Metropolis–Hastings

Let L(g) be the set of legal flip addresses at g. Pick a ∈ L(g) uniformly.

q(g→g') = 1/|L(g)|,  α = min(1, exp(-(S(g')-S(g))) · |L(g)|/|L(g')|).

Action: `regge_action_2d`, S = κ₀ χ + κ₂ N₂ (default κ₀=0, κ₂=1). Flips preserve N₂, so ΔS=0 by default.

## Allowed isomorphisms and `iso_signature`

Explicit **orientation-preserving** band-code symmetry group:

1. Preserve causal foliation (time index of every vertex fixed).
2. Apply the **same** cyclic spatial shift to every time slice.
3. If `periodic_time`, cyclic permutation of the band sequence (time rotation).

**Not** included:

- Independent (slice-dependent) spatial shifts.
- Global spatial reflection / orientation reversal — oriented geometries that differ by a mirror remain distinct.

`iso_signature` is the SHA-256 of the lexicographically minimal band-code representative under that group. `distinct_iso_classes` counts equivalence classes under this **explicitly defined band-code symmetry group**, not unrestricted simplicial-complex isomorphism classes.

Tests compare `iso_signature` equality against an **independent triangulation-level oracle** that enumerates allowed vertex bijections and compares actual triangle sets (no band-code transforms). Band codes reconstruct the triangle set on the flip orbit of the flat cylinder (tested).

## Diversity metrics

| Metric | Meaning |
|--------|---------|
| `distinct_fingerprints` | Label-dependent serialization hashes |
| `distinct_iso_classes` | Distinct `iso_signature` values under the band-code symmetry group |

## Non-claims

- No continuum limit; no equilibrium; no statistical independence without diagnostics.
- Label diversity is not combinatorial diversity.
- Python is the authoritative engine for published claims.
