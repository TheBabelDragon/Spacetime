"""Finite-sample MCMC diagnostics (stdlib only).

Methodology summary
-------------------
Integrated autocorrelation time (IACT)
    tau_int = 1 + 2 * sum_{t=1}^{T} rho(t), with summation truncated at the
    first lag where rho(t) <= 0 or lag exceeds n/4 (Geyer-style positive
    sequence safeguard for short series). For constant or length < 3 series,
    IACT is reported as unreliable (None) with an explicit reason.

Effective sample size
    ESS = n_retained / tau_int when tau_int is defined and finite; otherwise
    None. ESS is never inflated above n_retained.

Split-chain R-hat (Gelman–Rubin style)
    Requires >= 2 chains each with even length >= 4 after burn-in. Each chain
    is split in half; between/within variances follow the standard formula.
    When assumptions fail, status is "unavailable" rather than a false "ok".

Non-claims
----------
Passing thresholds does not prove equilibrium. Short runs, nonstationarity,
and mode-hopping can all produce misleading diagnostics.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class AcceptanceStats:
    attempted: int
    accepted: int
    rejected: int
    invalid: int = 0

    @property
    def acceptance_rate(self) -> Optional[float]:
        if self.attempted <= 0:
            return None
        return self.accepted / self.attempted

    def to_dict(self) -> Dict[str, Any]:
        return {
            "attempted": self.attempted,
            "accepted": self.accepted,
            "rejected": self.rejected,
            "invalid": self.invalid,
            "acceptance_rate": self.acceptance_rate,
        }


def acceptance_from_moves(
    attempted: int,
    accepted: int,
    rejected: int,
    invalid: int = 0,
) -> AcceptanceStats:
    if attempted < 0 or accepted < 0 or rejected < 0 or invalid < 0:
        raise ValueError("move counts must be non-negative")
    if accepted + rejected != attempted:
        raise ValueError(
            f"accepted ({accepted}) + rejected ({rejected}) != attempted ({attempted})"
        )
    return AcceptanceStats(
        attempted=attempted, accepted=accepted, rejected=rejected, invalid=invalid
    )


def apply_burn_in(
    series: Sequence[float],
    burn_in: int,
    thin: int = 1,
) -> List[float]:
    """Drop the first ``burn_in`` samples, then keep every ``thin``-th sample."""
    if burn_in < 0:
        raise ValueError("burn_in must be >= 0")
    if thin < 1:
        raise ValueError("thin must be >= 1")
    if burn_in >= len(series):
        return []
    retained = list(series[burn_in:])
    if thin == 1:
        return retained
    return retained[::thin]


@dataclass(frozen=True)
class AutocorrResult:
    tau_int: Optional[float]
    n: int
    max_lag_used: int
    reliable: bool
    reason: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tau_int": self.tau_int,
            "n": self.n,
            "max_lag_used": self.max_lag_used,
            "reliable": self.reliable,
            "reason": self.reason,
            "method": "truncated_positive_lag_sum",
        }


def _sample_mean_var(x: Sequence[float]) -> Tuple[float, float]:
    n = len(x)
    if n == 0:
        return float("nan"), float("nan")
    mu = sum(x) / n
    if n == 1:
        return mu, 0.0
    var = sum((v - mu) ** 2 for v in x) / (n - 1)
    return mu, var


def estimate_integrated_autocorr_time(series: Sequence[float]) -> AutocorrResult:
    """Estimate integrated autocorrelation time with short-series safeguards."""
    n = len(series)
    if n < 3:
        return AutocorrResult(
            tau_int=None, n=n, max_lag_used=0, reliable=False,
            reason="series_too_short",
        )
    mu, var = _sample_mean_var(series)
    if not math.isfinite(var) or var <= 0.0:
        return AutocorrResult(
            tau_int=None, n=n, max_lag_used=0, reliable=False,
            reason="constant_or_zero_variance",
        )
    # Centered series
    xc = [v - mu for v in series]
    max_lag = max(1, n // 4)
    lag_sum = 0.0
    used = 0
    for lag in range(1, max_lag + 1):
        num = sum(xc[i] * xc[i + lag] for i in range(n - lag))
        rho = num / ((n - lag) * var)
        if rho <= 0.0:
            break
        lag_sum += rho
        used = lag
    tau = 1.0 + 2.0 * lag_sum
    if not math.isfinite(tau) or tau < 1.0:
        return AutocorrResult(
            tau_int=None, n=n, max_lag_used=used, reliable=False,
            reason="degenerate_tau",
        )
    # Cap tau at n (cannot have IACT larger than sample size usefully)
    tau = min(tau, float(n))
    return AutocorrResult(
        tau_int=tau, n=n, max_lag_used=used, reliable=True,
        reason="ok",
    )


@dataclass(frozen=True)
class ESSResult:
    ess: Optional[float]
    n_retained: int
    tau_int: Optional[float]
    reliable: bool
    reason: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ess": self.ess,
            "n_retained": self.n_retained,
            "tau_int": self.tau_int,
            "reliable": self.reliable,
            "reason": self.reason,
        }


def estimate_ess(series: Sequence[float]) -> ESSResult:
    """ESS = n / tau_int when IACT is reliable; else None."""
    ac = estimate_integrated_autocorr_time(series)
    n = len(series)
    if not ac.reliable or ac.tau_int is None:
        return ESSResult(
            ess=None, n_retained=n, tau_int=ac.tau_int,
            reliable=False, reason=ac.reason,
        )
    ess = n / ac.tau_int
    ess = min(ess, float(n))
    return ESSResult(
        ess=ess, n_retained=n, tau_int=ac.tau_int,
        reliable=True, reason="ok",
    )


@dataclass(frozen=True)
class RHatResult:
    rhat: Optional[float]
    n_chains: int
    n_per_split: int
    reliable: bool
    reason: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rhat": self.rhat,
            "n_chains": self.n_chains,
            "n_per_split": self.n_per_split,
            "reliable": self.reliable,
            "reason": self.reason,
            "method": "split_rhat",
        }


def split_rhat(chains: Sequence[Sequence[float]]) -> RHatResult:
    """Split-chain R-hat. Requires >=2 chains, each even length >= 4."""
    if len(chains) < 2:
        return RHatResult(
            rhat=None, n_chains=len(chains), n_per_split=0,
            reliable=False, reason="need_at_least_two_chains",
        )
    # Truncate to common even length
    lengths = [len(c) for c in chains]
    m = min(lengths)
    if m < 4:
        return RHatResult(
            rhat=None, n_chains=len(chains), n_per_split=0,
            reliable=False, reason="series_too_short",
        )
    if m % 2 == 1:
        m -= 1
    half = m // 2
    splits: List[List[float]] = []
    for c in chains:
        seq = list(c[:m])
        splits.append(seq[:half])
        splits.append(seq[half:])
    # Means and vars of each split
    means = []
    vars_ = []
    for s in splits:
        mu, var = _sample_mean_var(s)
        means.append(mu)
        vars_.append(var)
    n = half
    m_splits = len(splits)
    grand = sum(means) / m_splits
    b = n * sum((mu - grand) ** 2 for mu in means) / (m_splits - 1)
    w = sum(vars_) / m_splits
    if w <= 0.0 and b <= 0.0:
        return RHatResult(
            rhat=1.0, n_chains=len(chains), n_per_split=half,
            reliable=True, reason="all_constant_identical",
        )
    if w <= 0.0:
        return RHatResult(
            rhat=None, n_chains=len(chains), n_per_split=half,
            reliable=False, reason="zero_within_variance_nonzero_between",
        )
    var_hat = ((n - 1) / n) * w + (1.0 / n) * b
    rhat = math.sqrt(var_hat / w)
    return RHatResult(
        rhat=rhat, n_chains=len(chains), n_per_split=half,
        reliable=True, reason="ok",
    )


def summarize_series(series: Sequence[float]) -> Dict[str, Any]:
    n = len(series)
    if n == 0:
        return {
            "n": 0, "mean": None, "variance": None, "std": None,
            "min": None, "max": None,
        }
    mu, var = _sample_mean_var(series)
    std = math.sqrt(var) if var >= 0.0 and math.isfinite(var) else None
    return {
        "n": n,
        "mean": mu,
        "variance": var if n > 1 else 0.0,
        "std": std,
        "min": min(series),
        "max": max(series),
    }


@dataclass
class ChainDiagnostics:
    chain_id: int
    seed: int
    n_raw: int
    n_retained: int
    burn_in: int
    thin: int
    acceptance: AcceptanceStats
    series_summary: Dict[str, Any]
    autocorr: AutocorrResult
    ess: ESSResult
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "chain_id": self.chain_id,
            "seed": self.seed,
            "n_raw": self.n_raw,
            "n_retained": self.n_retained,
            "burn_in": self.burn_in,
            "thin": self.thin,
            "acceptance": self.acceptance.to_dict(),
            "series_summary": self.series_summary,
            "autocorr": self.autocorr.to_dict(),
            "ess": self.ess.to_dict(),
            "warnings": list(self.warnings),
        }


def multi_chain_diagnostics(
    chains: Sequence[Sequence[float]],
    *,
    seeds: Sequence[int],
    acceptances: Sequence[AcceptanceStats],
    burn_in: int,
    thin: int = 1,
) -> Dict[str, Any]:
    """Per-chain and cross-chain diagnostics with explicit reliability flags."""
    if not (len(chains) == len(seeds) == len(acceptances)):
        raise ValueError("chains, seeds, and acceptances must have equal length")
    retained = [apply_burn_in(c, burn_in, thin) for c in chains]
    per_chain: List[ChainDiagnostics] = []
    for i, (raw, ret, seed, acc) in enumerate(
        zip(chains, retained, seeds, acceptances)
    ):
        ac = estimate_integrated_autocorr_time(ret)
        ess = estimate_ess(ret)
        warnings: List[str] = []
        if len(ret) < 4:
            warnings.append("retained_series_too_short_for_reliable_diagnostics")
        if not ac.reliable:
            warnings.append(f"autocorr_unreliable:{ac.reason}")
        if not ess.reliable:
            warnings.append(f"ess_unreliable:{ess.reason}")
        if acc.acceptance_rate is not None and acc.acceptance_rate == 0.0:
            warnings.append("zero_acceptance_rate")
        per_chain.append(
            ChainDiagnostics(
                chain_id=i,
                seed=seed,
                n_raw=len(raw),
                n_retained=len(ret),
                burn_in=burn_in,
                thin=thin,
                acceptance=acc,
                series_summary=summarize_series(ret),
                autocorr=ac,
                ess=ess,
                warnings=warnings,
            )
        )
    rhat = split_rhat(retained)
    cross_warnings: List[str] = []
    if not rhat.reliable:
        cross_warnings.append(f"rhat_unavailable:{rhat.reason}")
    elif rhat.rhat is not None and rhat.rhat > 1.1:
        cross_warnings.append("rhat_above_1.1_possible_nonconvergence")
    status = "ok"
    if any(not c.ess.reliable for c in per_chain) or not rhat.reliable:
        status = "unreliable"
    if rhat.reliable and rhat.rhat is not None and rhat.rhat > 1.1:
        status = "divergent"
    if all(c.n_retained < 4 for c in per_chain):
        status = "insufficient_data"
    return {
        "burn_in": burn_in,
        "thin": thin,
        "n_chains": len(chains),
        "per_chain": [c.to_dict() for c in per_chain],
        "rhat": rhat.to_dict(),
        "status": status,
        "warnings": cross_warnings,
        "notes": [
            "diagnostics_are_finite_run_heuristics",
            "no_equilibrium_claim",
            "no_statistical_independence_claim",
        ],
    }
