# Spacetime

**Quantum Geometry & Gravity Research Engine**

Part of the [Babel Dragon](https://github.com/TheBabelDragon) ecosystem.

Spacetime investigates how spacetime could emerge from quantum degrees of freedom.  
It is a research domain, not a feature of MetaField and not a quantum circuit simulator.

---

## Status

**v0.5 — Statistical validation layer**

- Finite-run MCMC diagnostics: burn-in/thin, acceptance accounting, integrated autocorrelation time, ESS, split-chain R-hat.
- Versioned geometry observables and multi-chain `statistical_geometry_ensemble` experiment class.
- Machine-readable JSON manifests distinguishing raw vs retained samples.
- Observatory panel for loading Python statistical manifests (display only).
- Methodology: [`docs/STATISTICAL_METHODOLOGY.md`](docs/STATISTICAL_METHODOLOGY.md).
- Preserves v0.3 fixed-geometry and v0.4 independent-geometry ensembles.

**Explicit non-claims:** diagnostics do not prove equilibrium, continuum limits, or statistical independence.

---

## Live Observatory (GitHub Pages)

**https://thebabeldragon.github.io/Spacetime/**

- Published source: `site/`
- Python (`spacetime.ensemble`, `spacetime.stats`) is authoritative for published claims.

---

## Quick start

```bash
pip install -e ".[dev]"
pytest
```

Statistical multi-chain experiment:

```python
from spacetime.ensemble import StatisticalEnsembleConfig, run_statistical_ensemble

cfg = StatisticalEnsembleConfig(
    n_spatial=4, n_time=3, n_chains=2, master_seed=0,
    n_steps=100, burn_in=20, thin=1,
)
result = run_statistical_ensemble(cfg)
print(result.diagnostics["status"], result.canonical_fingerprint())
```

---

## License

MIT
