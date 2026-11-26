# CDT Ensemble Engine (v0.3)

Authoritative path: **Python** (`spacetime.ensemble`).
Browser Observatory may mirror algorithms for interactive previews; do not mix sources in a published claim.

## Experiment class

**`fixed_geometry_sampling_ensemble`**

Each run uses the **same** flat 2D CDT cylinder/torus for fixed `(N, T, periodic_time)`.
Independent Mulberry32 streams control **diffusion start-vertex sampling only**.

This is **not** an ensemble of independent triangulations.

| Concept | This release |
|---------|--------------|
| Diffusion-start sampling variability | Yes |
| Geometry-to-geometry variability | **No** |

## Configuration limits (Python and browser)

| Parameter | Min | Max |
|-----------|-----|-----|
| `n_spatial` | 3 | 64 |
| `n_time` | 2 | 64 |
| `n_geometries` | 1 | 500 |
| `master_seed` | 0 | 2³²−1 |
| `sigma_max` | 2 | 500 |
| `n_starts` | 1 | 256 |

Integer fields must be finite integers. Invalid values are rejected with an actionable error — no silent coercion.

## Browser execution

Ensemble runs execute in a **Web Worker** (`site/js/ensemble_worker.js`):

- Progress messages update the UI without blocking the main thread.
- Cancellation sends a cooperative cancel message, then terminates the worker.
- Stale worker responses from a superseded run are ignored.
- Worker creation/runtime errors are shown in the UI.
- Controls are disabled while a run is active and restored on completion/cancel/error.

Browser results are always labeled `source=browser` and must not be treated as Python-authoritative.

## RNG

- Mulberry32 (32-bit)
- `geometry_seed(master, index) = (master + 10007 * (index + 1)) mod 2^32`
- Python and JavaScript share known test vectors

## Statistics

| n_valid | mean | variance / stderr / CI95 |
|---------|------|---------------------------|
| 0 | null | null |
| 1 | yes | **null** (never zero uncertainty) |
| ≥2 | yes | calculated |

CI95 method: `normal_approx_1.96_stderr` — a normal approximation (1.96 × standard error), **not** an exact finite-sample interval or Student-t interval.

## Reproducibility

- `canonical_payload()`: sorted-key JSON, non-finite → null
- `canonical_fingerprint()`: SHA-256 hex of UTF-8 payload

Cross-platform float identity is **not** claimed unless verified.

## Non-claims

No continuum limit; no independent triangulation ensemble; no dual-graph mixing;
no distributed execution; no formal scientific validation of continuum physics.
