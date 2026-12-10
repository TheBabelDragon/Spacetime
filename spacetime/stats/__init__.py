"""Statistical diagnostics for Markov-chain geometry experiments (v0.5).

These estimators support finite-run assessment. They do not by themselves
establish equilibrium, continuum limits, or statistical independence of samples.
"""

from spacetime.stats.diagnostics import (
    AcceptanceStats,
    AutocorrResult,
    ChainDiagnostics,
    ESSResult,
    RHatResult,
    acceptance_from_moves,
    apply_burn_in,
    estimate_integrated_autocorr_time,
    estimate_ess,
    multi_chain_diagnostics,
    split_rhat,
    summarize_series,
)

__all__ = [
    "AcceptanceStats",
    "AutocorrResult",
    "ChainDiagnostics",
    "ESSResult",
    "RHatResult",
    "acceptance_from_moves",
    "apply_burn_in",
    "estimate_integrated_autocorr_time",
    "estimate_ess",
    "multi_chain_diagnostics",
    "split_rhat",
    "summarize_series",
]
