"""Finite-sample MCMC diagnostics (stdlib only).

See docs/STATISTICAL_METHODOLOGY.md for full methodology.
IACT: biased 1/n autocovariance + initial-positive truncation.
Reliability requires n>=MIN_RELIABLE_N and n/tau_int>=MIN_N_OVER_TAU.
R-hat: classical split raw estimator (not bounded at 1).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

MIN_RELIABLE_N = 8
MIN_N_OVER_TAU = 4.0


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
            "note": "invalid is a subset of rejected; accepted + rejected == attempted",
        }


def acceptance_from_moves(
    attempted: int, accepted: int, rejected: int, invalid: int = 0
) -> AcceptanceStats:
    if attempted < 0 or accepted < 0 or rejected < 0 or invalid < 0:
        raise ValueError("move counts must be non-negative")
    if accepted + rejected != attempted:
        raise ValueError(
            f"accepted ({accepted}) + rejected ({rejected}) != attempted ({attempted})"
        )
    if invalid > rejected:
        raise ValueError("invalid must be a subset of rejected (invalid <= rejected)")
    return AcceptanceStats(
        attempted=attempted, accepted=accepted, rejected=rejected, invalid=invalid
    )


def apply_burn_in(series: Sequence[float], burn_in: int, thin: int = 1) -> List[float]:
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
    n_over_tau: Optional[float] = None
    computable: bool = False
    method: str = "biased_acov_1_over_n_initial_positive_truncation"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tau_int": self.tau_int,
            "n": self.n,
            "max_lag_used": self.max_lag_used,
            "n_over_tau": self.n_over_tau,
            "computable": self.computable,
            "reliable": self.reliable,
            "reason": self.reason,
            "method": self.method,
            "note": (
                "computable means a finite tau_int was obtained; "
                "reliable additionally requires n>=MIN_RELIABLE_N and "
                "n/tau_int>=MIN_N_OVER_TAU"
            ),
        }


def _require_finite_series(series: Sequence[float]) -> List[float]:
    out: List[float] = []
    for i, v in enumerate(series):
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            raise ValueError(f"non-numeric value at index {i}")
        fv = float(v)
        if not math.isfinite(fv):
            raise ValueError(f"non-finite value at index {i}")
        out.append(fv)
    return out


def _sample_mean(x: Sequence[float]) -> float:
    return sum(x) / len(x)


def _autocovariance(x: Sequence[float], lag: int) -> float:
    """Biased autocovariance gamma-hat(lag) with consistent 1/n normalization."""
    n = len(x)
    mu = _sample_mean(x)
    s = 0.0
    for i in range(n - lag):
        s += (x[i] - mu) * (x[i + lag] - mu)
    return s / n


def estimate_integrated_autocorr_time(series: Sequence[float]) -> AutocorrResult:
    """IACT with explicit computable vs reliable distinction."""
    x = _require_finite_series(series)
    n = len(x)
    if n < 3:
        return AutocorrResult(
            tau_int=None, n=n, max_lag_used=0, reliable=False,
            reason="series_too_short", n_over_tau=None, computable=False,
        )
    gamma0 = _autocovariance(x, 0)
    if gamma0 <= 0.0 or not math.isfinite(gamma0):
        return AutocorrResult(
            tau_int=None, n=n, max_lag_used=0, reliable=False,
            reason="constant_or_zero_variance", n_over_tau=None, computable=False,
        )
    max_lag = max(1, n // 4)
    lag_sum = 0.0
    used = 0
    for lag in range(1, max_lag + 1):
        g = _autocovariance(x, lag)
        rho = g / gamma0
        if not math.isfinite(rho) or rho <= 0.0:
            break
        lag_sum += rho
        used = lag
    tau = 1.0 + 2.0 * lag_sum
    if not math.isfinite(tau) or tau < 1.0:
        return AutocorrResult(
            tau_int=None, n=n, max_lag_used=used, reliable=False,
            reason="degenerate_tau", n_over_tau=None, computable=False,
        )
    tau = min(tau, float(n))
    n_over_tau = float(n) / tau if tau > 0.0 else None

    if n < MIN_RELIABLE_N:
        return AutocorrResult(
            tau_int=tau, n=n, max_lag_used=used, reliable=False,
            reason="below_minimum_reliable_n", n_over_tau=n_over_tau, computable=True,
        )
    if n_over_tau is None or n_over_tau < MIN_N_OVER_TAU:
        return AutocorrResult(
            tau_int=tau, n=n, max_lag_used=used, reliable=False,
            reason="low_information_relative_to_iact",
            n_over_tau=n_over_tau, computable=True,
        )
    return AutocorrResult(
        tau_int=tau, n=n, max_lag_used=used, reliable=True, reason="ok",
        n_over_tau=n_over_tau, computable=True,
    )


@dataclass(frozen=True)
class ESSResult:
    ess: Optional[float]
    n_retained: int
    tau_int: Optional[float]
    reliable: bool
    reason: str
    n_over_tau: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ess": self.ess,
            "n_retained": self.n_retained,
            "tau_int": self.tau_int,
            "n_over_tau": self.n_over_tau,
            "reliable": self.reliable,
            "reason": self.reason,
        }


def estimate_ess(series: Sequence[float]) -> ESSResult:
    ac = estimate_integrated_autocorr_time(series)
    n = len(series)
    if not ac.reliable or ac.tau_int is None:
        return ESSResult(
            ess=None, n_retained=n, tau_int=ac.tau_int, reliable=False,
            reason=ac.reason, n_over_tau=ac.n_over_tau,
        )
    ess = min(n / ac.tau_int, float(n))
    return ESSResult(
        ess=ess, n_retained=n, tau_int=ac.tau_int, reliable=True,
        reason="ok", n_over_tau=ac.n_over_tau,
    )


@dataclass(frozen=True)
class RHatResult:
    rhat: Optional[float]
    n_chains: int
    n_per_split: int
    reliable: bool
    reason: str
    method: str = "classical_split_rhat"
    bounded_at_one: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rhat": self.rhat,
            "n_chains": self.n_chains,
            "n_per_split": self.n_per_split,
            "reliable": self.reliable,
            "reason": self.reason,
            "method": self.method,
            "bounded_at_one": self.bounded_at_one,
            "note": (
                "classical split R-hat (raw estimator), not rank-normalized; "
                "not floored at 1.0 — values slightly below 1 can occur from "
                "finite-sample noise"
            ),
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


def split_rhat(chains: Sequence[Sequence[float]]) -> RHatResult:
    """Classical split R-hat (raw estimator, not bounded at 1)."""
    if len(chains) < 2:
        return RHatResult(
            rhat=None, n_chains=len(chains), n_per_split=0,
            reliable=False, reason="need_at_least_two_chains",
        )
    try:
        cleaned = [_require_finite_series(c) for c in chains]
    except ValueError:
        return RHatResult(
            rhat=None, n_chains=len(chains), n_per_split=0,
            reliable=False, reason="non_finite_values",
        )
    lengths = [len(c) for c in cleaned]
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
    for c in cleaned:
        seq = list(c[:m])
        splits.append(seq[:half])
        splits.append(seq[half:])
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
            rhat=None, n_chains=len(chains), n_per_split=half,
            reliable=False, reason="all_chains_constant_identical",
        )
    if w <= 0.0:
        return RHatResult(
            rhat=None, n_chains=len(chains), n_per_split=half,
            reliable=False, reason="zero_within_variance_nonzero_between",
        )
    var_hat = ((n - 1) / n) * w + (1.0 / n) * b
    rhat = math.sqrt(var_hat / w)
    if not math.isfinite(rhat):
        return RHatResult(
            rhat=None, n_chains=len(chains), n_per_split=half,
            reliable=False, reason="non_finite_rhat",
        )
    return RHatResult(
        rhat=rhat, n_chains=len(chains), n_per_split=half,
        reliable=True, reason="ok", bounded_at_one=False,
    )


def summarize_series(series: Sequence[float]) -> Dict[str, Any]:
    try:
        x = _require_finite_series(series)
    except ValueError as e:
        return {"n": len(series), "mean": None, "variance": None, "std": None, "error": str(e)}
    n = len(x)
    if n == 0:
        return {"n": 0, "mean": None, "variance": None, "std": None, "min": None, "max": None}
    mu, var = _sample_mean_var(x)
    std = math.sqrt(var) if var >= 0.0 and math.isfinite(var) else None
    return {
        "n": n, "mean": mu, "variance": var if n > 1 else 0.0, "std": std,
        "min": min(x), "max": max(x), "constant": var == 0.0 if n > 1 else True,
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
            "chain_id": self.chain_id, "seed": self.seed,
            "n_raw": self.n_raw, "n_retained": self.n_retained,
            "burn_in": self.burn_in, "thin": self.thin,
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
    if not (len(chains) == len(seeds) == len(acceptances)):
        raise ValueError("chains, seeds, and acceptances must have equal length")
    retained = [apply_burn_in(c, burn_in, thin) for c in chains]
    per_chain: List[ChainDiagnostics] = []
    for i, (raw, ret, seed, acc) in enumerate(zip(chains, retained, seeds, acceptances)):
        ac = estimate_integrated_autocorr_time(ret)
        ess = estimate_ess(ret)
        summary = summarize_series(ret)
        warnings: List[str] = []
        if len(ret) < MIN_RELIABLE_N:
            warnings.append("retained_series_below_minimum_reliable_n")
        if summary.get("constant"):
            warnings.append("constant_series_unsuitable_for_iact_ess")
        if not ac.reliable:
            warnings.append(f"autocorr_unreliable:{ac.reason}")
        if ac.computable and ac.reason == "low_information_relative_to_iact":
            warnings.append("low_information_relative_to_iact")
        if not ess.reliable:
            warnings.append(f"ess_unreliable:{ess.reason}")
        if acc.acceptance_rate is not None and acc.acceptance_rate == 0.0:
            warnings.append("zero_acceptance_rate")
        per_chain.append(
            ChainDiagnostics(
                chain_id=i, seed=seed, n_raw=len(raw), n_retained=len(ret),
                burn_in=burn_in, thin=thin, acceptance=acc,
                series_summary=summary, autocorr=ac, ess=ess, warnings=warnings,
            )
        )
    rhat = split_rhat(retained)
    cross_warnings: List[str] = []
    if not rhat.reliable:
        cross_warnings.append(f"rhat_unavailable:{rhat.reason}")
    elif rhat.rhat is not None and rhat.rhat > 1.1:
        cross_warnings.append("rhat_above_1.1_possible_nonconvergence")

    any_unreliable = any(not c.ess.reliable for c in per_chain)
    all_short = all(c.n_retained < MIN_RELIABLE_N for c in per_chain)
    status = "ok"
    if all_short:
        status = "insufficient_data"
    elif not rhat.reliable or any_unreliable:
        status = "unreliable"
    if rhat.reliable and rhat.rhat is not None and rhat.rhat > 1.1:
        status = "divergent"
    if any_unreliable and status == "ok":
        status = "unreliable"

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
            "classical_split_rhat_raw_estimator_not_bounded_at_one",
            "iact_uses_biased_acov_1_over_n_initial_positive_truncation",
            "computable_tau_does_not_imply_reliable",
            "low_n_over_tau_triggers_low_information_warning",
        ],
    }
