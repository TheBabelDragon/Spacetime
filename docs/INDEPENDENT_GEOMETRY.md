# Independent CDT Geometry Ensembles (v0.4)

Authoritative path: **Python** (`spacetime.ensemble.independent`, `spacetime.samplers.geometry_moves`).

## Experiment classes

| Class | Geometry | Variability |
|-------|----------|-------------|
| `fixed_geometry_sampling_ensemble` (v0.3) | Identical flat cylinder/torus | Diffusion start-vertex sampling only |
| `independent_geometry_ensemble` (v0.4) | Band-flip Markov evolution | Connectivity may differ by **isomorphism class** |

## Geometry-generating move

Only the **band-local (2,2) edge flip** is used to generate geometry:

- Within a time-gap, rewire a spatial plaquette between flat and crossed diagonal pairings when both remain valid CDT triangles of type (1,2)/(2,1).
- Preserves causal foliation, spatial S¹ topology, triangle count N₂, and CDT validation.

### Spatial shear is not a geometry-generating move

Cyclically relabeling vertices within a single time slice is retained only as a diagnostic. It is **not** proposed by `IndependentGeometrySampler`. Diversity claims use isomorphism classes from the band-flip orbit, not label fingerprints.

## Proposal probabilities and Metropolis–Hastings

Let L(g) be the set of legal flip addresses at configuration g.

1. If L(g) is empty, the proposal is invalid (counted, rejected).
2. Otherwise pick a ∈ L(g) uniformly and set g' = flip(g, a).

Then q(g→g') = 1/|L(g)|. The reverse uses the same address (involution), so q(g'→g) = 1/|L(g')|.

Acceptance:

α = min(1, exp(-(S(g')-S(g))) · |L(g)| / |L(g')|).

### Action

Implemented action is `regge_action_2d`:

S = κ₀ χ + κ₂ N₂

with default ActionParameters (κ₀=0, κ₂=1). Band flips preserve N₂ and topology, so ΔS=0 by default and α = min(1, |L(g)|/|L(g')|).

## Isomorphism signature scope

`iso_signature` canonicalizes each time-gap band by cyclic spatial rotation of its flat/crossed plaquette code, and (if periodic in time) the sequence of bands. It is the correct diversity measure for geometries in the **band-flip orbit** of the flat cylinder/torus.

## Diversity metrics

| Metric | Meaning |
|--------|---------|
| `distinct_fingerprints` | Label-dependent serialization hashes (may count gauge copies) |
| `distinct_iso_classes` | Distinct `iso_signature` values (combinatorial / connectivity) |

Claims about “distinct geometries” refer to **isomorphism classes**, not raw fingerprints.

## Reproducibility

- Deterministic seeds (`master_seed` → per-geometry Mulberry32 streams, same derivation as v0.3).
- Canonical ensemble payload + SHA-256 fingerprint.
- Per-geometry label fingerprint and iso-signature.

## Non-claims

- No continuum-limit statement.
- No equilibrium claim; no statistical independence without autocorrelation / ESS diagnostics.
- Label diversity is not combinatorial diversity.
- Python remains the authoritative engine for published claims.
