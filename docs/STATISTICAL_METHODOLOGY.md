# Statistical Methodology (v0.5)

Authoritative path: **Python** (`spacetime.stats`, `spacetime.ensemble.statistical`).

## Scope

Finite-run diagnostics for independent 2D CDT geometry Markov chains (band-flip Metropolis–Hastings). No 2+1D implementation is included.

## Estimators

### Burn-in and thinning

`apply_burn_in(series, burn_in, thin)` drops the first `burn_in` samples and retains every `thin`-th sample thereafter. Raw and retained series are stored separately in experiment results.

### Acceptance accounting

Attempted, accepted, rejected, and invalid move counts are required to satisfy `accepted + rejected == attempted`. Acceptance rate is `accepted / attempted` when attempted > 0.

### Integrated autocorrelation time (IACT)

```
tau_int = 1 + 2 * sum_{t=1..T} rho(t)
```

with truncation at the first non-positive lag or lag > n/4. Safeguards:

- length < 3 → unreliable (`series_too_short`)
- zero/constant variance → unreliable (`constant_or_zero_variance`)

### Effective sample size (ESS)

`ESS = n_retained / tau_int` when IACT is reliable; capped at `n_retained`. Otherwise `None` with an explicit reason.

### Split-chain R-hat

Requires ≥ 2 chains, each with even retained length ≥ 4. Each chain is split in half; between/within variances follow the standard Gelman–Rubin construction. Failure modes return `reliable=False` rather than a false “ok”.

## Experiment class

`statistical_geometry_ensemble` runs `n_chains` independent seeds, records versioned geometry observables at each step, applies burn-in/thin, and attaches diagnostics. JSON schema: `spacetime-statistical-manifest/v1`.

## Explicit distinctions

| Concept | Not the same as |
|---------|------------------|
| Sampling activity (acceptance > 0) | Statistical mixing |
| Finite IACT / ESS | Independence of retained samples |
| R-hat near 1 | Proof of equilibrium |
| Stable visual trace | Continuum limit |

## Non-claims

- No equilibrium claim without adequate diagnostics **and** scientific judgment.
- No continuum-limit claim.
- No claim that distinct iso-classes are independent draws.
- Browser Observatory displays diagnostics for exploration; Python is authoritative.
