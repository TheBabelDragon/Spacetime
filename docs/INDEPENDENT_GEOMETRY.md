# Independent CDT Geometry Ensembles (v0.4)

Authoritative path: **Python** (`spacetime.ensemble.independent`, `spacetime.samplers.geometry_moves`).

## Experiment classes

| Class | Geometry | Variability |
|-------|----------|-------------|
| `fixed_geometry_sampling_ensemble` (v0.3) | Identical flat cylinder/torus | Diffusion start-vertex sampling only |
| `independent_geometry_ensemble` (v0.4) | Band-flip Markov evolution | Connectivity by **isomorphism class** under the group below |

## Geometry-generating move

Only the **band-local (2,2) edge flip** is used. Spatial shear is diagnostic only.

## Proposal probabilities and Metropolis–Hastings

Let L(g) be the set of legal flip addresses at g. Pick a ∈ L(g) uniformly.

q(g→g') = 1/|L(g)|,  α = min(1, exp(-(S(g')-S(g))) · |L(g)|/|L(g')|).

Action: `regge_action_2d`, S = κ₀ χ + κ₂ N₂ (default κ₀=0, κ₂=1). Flips preserve N₂, so ΔS=0 by default.

## Allowed isomorphisms and `iso_signature`

Explicit group used for canonicalization:

1. Preserve causal foliation (time index of every vertex fixed).
2. Apply the **same** cyclic spatial shift to every time slice.
3. Optionally apply a global spatial reflection to every slice.
4. If `periodic_time`, cyclic permutation of the band sequence (time rotation of the torus).

**Not** isomorphisms: independent (slice-dependent) spatial shifts — these change inter-slice incidence.

Algorithm: form coordinate band plaquette codes; minimize lexicographically over all global shifts and the reflection of those shifts (and time rotations when periodic). Relative inter-band alignment is preserved because every band receives the same spatial shift.

This is a verified canonical form for this restricted CDT representation under the group above — not a general abstract simplicial-complex isomorphism test.

## Diversity metrics

| Metric | Meaning |
|--------|---------|
| `distinct_fingerprints` | Label-dependent serialization hashes |
| `distinct_iso_classes` | Distinct `iso_signature` values under the allowed group |

## Non-claims

- No continuum limit; no equilibrium; no statistical independence without diagnostics.
- Label diversity is not combinatorial diversity.
- Python is the authoritative engine for published claims.
