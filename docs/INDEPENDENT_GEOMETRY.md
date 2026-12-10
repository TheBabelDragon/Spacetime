# Independent CDT Geometry Ensembles (v0.4)

Authoritative path: **Python** (`spacetime.ensemble.independent`, `spacetime.samplers.geometry_moves`).

Browser Observatory may display results derived from the Python engine or
mirror algorithms for interactive previews; do not mix sources in a
published claim.

## Experiment classes

| Class | Geometry | Variability |
|-------|----------|-------------|
| `fixed_geometry_sampling_ensemble` (v0.3) | Identical flat cylinder/torus | Diffusion start-vertex sampling only |
| `independent_geometry_ensemble` (v0.4) | Markov-evolved triangulations | Connectivity may differ across geometries |

## Markov moves

Two validity-preserving moves are defined:

1. **Spatial shear** — cyclically offset the spatial labels of one time
   slice and rebuild incident triangles. Changes global connectivity
   relative to the flat cylinder while preserving foliation and S¹
   spatial topology.

2. **Band-local (2,2) flip** — rewire the two triangles of a space-time
   plaquette between the flat and crossed diagonal pairings when both
   pairings are valid CDT triangles of type (1,2) or (2,1).

Invalid proposals (failing `validate_cdt2d`) are rejected and counted
separately.

### Detailed-balance assumptions

- The proposal kernel is designed to be symmetric on the discrete space of
  fixed-(N, T, periodic) configurations reachable by these moves:
  P(g → g') = P(g' → g).
- Acceptance uses Metropolis–Hastings with the 2D Regge action:
  accept with probability min(1, e^{-ΔS}).
- **No claim** is made that a finite number of sweeps has equilibrated the
  chain, nor that successive samples are statistically independent without
  autocorrelation or effective-sample-size diagnostics.

Move statistics record `attempted`, `accepted`, `rejected`, and `invalid`.

## Observables

- Spectral dimension D_s(σ) from primal-graph random-walk return
  probabilities, identical estimator to v0.3.
- Per-geometry measurements and ensemble aggregates (mean, variance,
  stderr, CI95 under normal approximation when n_valid ≥ 2).
- Geometry fingerprints: SHA-256 of canonical triangulation JSON.
- Distinction between geometry-to-geometry variation and diffusion-start
  variation is explicit in the experiment class and notes.

## Reproducibility

- Deterministic seeded execution (`master_seed` → per-geometry seeds via
  the same Mulberry32 derivation as v0.3).
- Canonical payload + SHA-256 fingerprint for the full ensemble result.
- Geometry-level fingerprints for individual triangulations.
- JSON export via `IndependentEnsembleResult.to_dict()`.

## Configuration limits

Shared numeric bounds with the fixed-geometry ensemble for
`n_spatial`, `n_time`, `n_geometries`, `master_seed`, `sigma_max`,
`n_starts`. Additional:

| Parameter | Range |
|-----------|-------|
| `n_sweeps` | 0 … 10 000 |
| `shear_probability` | [0, 1] |

## Non-claims

- No continuum-limit statement.
- No claim that independent samples are statistically independent without
  diagnostics.
- No replacement of the Python engine by browser-only calculations for
  published results.
- No quantum-circuit implementation in this milestone.
