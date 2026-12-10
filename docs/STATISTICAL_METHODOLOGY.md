# Statistical Methodology (v0.5)

Authoritative path: **Python** (`spacetime.stats`, `spacetime.ensemble.statistical`).

## Scope

Finite-run diagnostics for independent 2D CDT geometry Markov chains (band-flip Metropolis–Hastings). No 2+1D implementation is included.

## Primary observable

Default `primary_observable` is **`crossed_plaquette_fraction`**, derived from band plaquette codes (fraction of plaquettes in the crossed diagonal state). Under the implemented (2,2) flips this quantity can change; `triangle_count`, `vertex_count`, and extents are **invariant** under those flips and are unsuitable for IACT/ESS mixing diagnostics.

A changing combinatorial observable is **not** proof of physical convergence or continuum behaviour.

## Estimators

### Burn-in and thinning

`apply_burn_in(series, burn_in, thin)` drops the first `burn_in` samples and retains every `thin`-th sample. Raw and retained series are stored separately.

### Acceptance accounting

`accepted + rejected == attempted`. **Invalid proposals are a subset of rejected**, not an extra count beyond that identity.

### Integrated autocorrelation time

Biased autocovariance with consistent `1/n` normalization for every lag:

```
γ̂(t) = (1/n) Σ_{i=0}^{n-t-1} (x_i − μ̂)(x_{i+t} − μ̂)
ρ̂(t) = γ̂(t) / γ̂(0)
τ_int = 1 + 2 Σ_{t=1}^{T} ρ̂(t)
```

Truncation is **initial-positive**: stop at the first non-positive lag or lag > ⌊n/4⌋. This is **not** the full Geyer initial convex sequence estimator.

Reliability requires `n ≥ 8`, positive γ̂(0), and finite τ_int ≥ 1. A finite number alone is not marked reliable.

### ESS

`ESS = n_retained / τ_int` when IACT is reliable; capped at `n_retained`.

### Split-chain R-hat

**Classical** split R-hat (not rank-normalized). Stuck identical constant chains return `reliable=False` with reason `all_chains_constant_identical` — R-hat is **not** reported as 1.0 as evidence of convergence.

## Experiment accounting

Each chain records `n_steps` **states** (1 initial geometry + `n_steps − 1` MH updates). Manifest fields:

| Field | Meaning |
|-------|---------|
| `n_recorded_states` | Length of the raw primary series |
| `n_attempted_updates` | MH proposals after the initial state |
| `attempted` / `accepted` / `rejected` / `invalid` | Move counters (`invalid ⊆ rejected`) |

## Explicit distinctions

| Concept | Not the same as |
|---------|------------------|
| Sampling activity | Statistical mixing |
| Finite IACT / ESS | Independence of retained samples |
| R-hat near 1 | Proof of equilibrium |
| Stable visual trace | Continuum limit |
| Changing crossed-plaquette fraction | Physical convergence |

## Non-claims

- No equilibrium claim without adequate diagnostics **and** scientific judgment.
- No continuum-limit claim.
- No claim that distinct iso-classes are independent draws.
- Browser Observatory is display-only; Python is authoritative.
