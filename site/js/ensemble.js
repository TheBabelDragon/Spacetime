/**
 * Browser-side fixed-geometry sampling ensemble preview (NOT Python authoritative).
 * experiment_class: fixed_geometry_sampling_ensemble
 */
(function (global) {
  "use strict";

  var SCHEMA_VERSION = "ensemble/v1";
  var ALGORITHM_VERSION = "cdt2d-flat+rw-primal/0.3.0";
  var ENGINE_VERSION = "0.3.0-browser";

  /** Shared limits with Python spacetime.ensemble.config.LIMITS */
  var CONFIG_LIMITS = {
    n_spatial: { min: 3, max: 64 },
    n_time: { min: 2, max: 64 },
    n_geometries: { min: 1, max: 500 },
    master_seed: { min: 0, max: 4294967295 },
    sigma_max: { min: 2, max: 500 },
    n_starts: { min: 1, max: 256 },
  };

  function geometrySeed(master, index) {
    return (master + 10007 * (index + 1)) >>> 0;
  }

  function Mulberry32(seed) {
    this.state = seed >>> 0;
  }
  Mulberry32.prototype.nextU32 = function () {
    this.state = (this.state + 0x6d2b79f5) >>> 0;
    var t = this.state;
    t = Math.imul(t ^ (t >>> 15), 1 | t);
    t ^= t + Math.imul(t ^ (t >>> 7), 61 | t);
    return (t ^ (t >>> 14)) >>> 0;
  };
  Mulberry32.prototype.nextFloat = function () {
    return this.nextU32() / 4294967296;
  };
  Mulberry32.prototype.randrange = function (n) {
    return (this.nextFloat() * n) | 0;
  };

  /**
   * Strict integer parse: rejects empty, fractional, trailing chars, NaN, Infinity.
   * Does not coerce via parseInt ("3.5" / "3abc" are invalid).
   */
  function parseStrictInt(name, raw) {
    if (typeof raw === "number") {
      if (!isFinite(raw) || Math.floor(raw) !== raw) {
        throw new Error(name + " must be a finite integer");
      }
      return raw;
    }
    if (typeof raw !== "string") {
      throw new Error(name + " must be a finite integer");
    }
    var s = raw.trim();
    if (s === "" || !/^[+-]?\d+$/.test(s)) {
      throw new Error(name + " must be a finite integer (got " + JSON.stringify(raw) + ")");
    }
    var n = Number(s);
    if (!isFinite(n) || Math.floor(n) !== n) {
      throw new Error(name + " must be a finite integer");
    }
    return n;
  }

  function requireIntInRange(name, raw, lo, hi) {
    var v = parseStrictInt(name, raw);
    if (v < lo || v > hi) {
      throw new Error(name + " must be in [" + lo + ", " + hi + "], got " + v);
    }
    return v;
  }

  function requireBool(name, raw) {
    if (typeof raw === "boolean") return raw;
    throw new Error(name + " must be a boolean");
  }

  function validateConfig(cfg) {
    if (!cfg || typeof cfg !== "object") throw new Error("config must be an object");
    var L = CONFIG_LIMITS;
    return {
      nSpatial: requireIntInRange("n_spatial", cfg.nSpatial, L.n_spatial.min, L.n_spatial.max),
      nTime: requireIntInRange("n_time", cfg.nTime, L.n_time.min, L.n_time.max),
      periodicTime: requireBool("periodic_time", cfg.periodicTime),
      nGeometries: requireIntInRange(
        "n_geometries",
        cfg.nGeometries,
        L.n_geometries.min,
        L.n_geometries.max
      ),
      masterSeed: requireIntInRange(
        "master_seed",
        cfg.masterSeed,
        L.master_seed.min,
        L.master_seed.max
      ),
      sigmaMax: requireIntInRange("sigma_max", cfg.sigmaMax, L.sigma_max.min, L.sigma_max.max),
      nStarts: requireIntInRange("n_starts", cfg.nStarts, L.n_starts.min, L.n_starts.max),
    };
  }

  function mean(xs) {
    if (!xs.length) return null;
    var s = 0;
    for (var i = 0; i < xs.length; i++) s += xs[i];
    return s / xs.length;
  }

  function sampleVar(xs) {
    if (xs.length < 2) return null;
    var m = mean(xs);
    var s = 0;
    for (var i = 0; i < xs.length; i++) s += (xs[i] - m) * (xs[i] - m);
    return s / (xs.length - 1);
  }

  function aggregate(seriesList) {
    var nSteps = seriesList[0] ? seriesList[0].length : 0;
    var out = {
      mean: [],
      variance: [],
      std: [],
      stderr: [],
      ci95_low: [],
      ci95_high: [],
      n_valid: [],
    };
    for (var t = 0; t < nSteps; t++) {
      var vals = [];
      for (var g = 0; g < seriesList.length; g++) {
        var v = seriesList[g][t];
        if (v !== null && v !== undefined && isFinite(v)) vals.push(v);
      }
      out.n_valid.push(vals.length);
      if (!vals.length) {
        out.mean.push(null);
        out.variance.push(null);
        out.std.push(null);
        out.stderr.push(null);
        out.ci95_low.push(null);
        out.ci95_high.push(null);
        continue;
      }
      var m = mean(vals);
      out.mean.push(m);
      if (vals.length < 2) {
        out.variance.push(null);
        out.std.push(null);
        out.stderr.push(null);
        out.ci95_low.push(null);
        out.ci95_high.push(null);
        continue;
      }
      var varr = sampleVar(vals);
      var sd = Math.sqrt(varr);
      var se = sd / Math.sqrt(vals.length);
      out.variance.push(varr);
      out.std.push(sd);
      out.stderr.push(se);
      out.ci95_low.push(m - 1.96 * se);
      out.ci95_high.push(m + 1.96 * se);
    }
    out.ci95_method = "normal_approx_1.96_stderr";
    return out;
  }

  function runEnsemble(cfg, onProgress, shouldCancel) {
    cfg = validateConfig(cfg);
    var geos = [];
    var pSeries = [];
    var dsSeries = [];
    var sigma = null;
    for (var i = 0; i < cfg.nGeometries; i++) {
      if (shouldCancel && shouldCancel()) throw new Error("cancelled");
      var seed = geometrySeed(cfg.masterSeed, i);
      var geom = SpacetimeCDT.buildFlatCDT(cfg.nSpatial, cfg.nTime, cfg.periodicTime);
      var adj = SpacetimeCDT.primalGraph(geom);
      var diff = SpacetimeDiffusion.randomWalkReturnProbabilities(
        adj,
        cfg.sigmaMax,
        cfg.nStarts,
        seed
      );
      var ds = SpacetimeDiffusion.spectralDimension(diff.sigma, diff.P);
      var dsVals = ds.Ds.map(function (x) {
        return isFinite(x) ? x : null;
      });
      geos.push({
        geometry_index: i,
        run_index: i,
        seed: seed,
        n0: geom.n0,
        n2: geom.n2,
        sigma: diff.sigma,
        P: diff.P,
        Ds_sigma: ds.sigma,
        Ds: dsVals,
        n_starts_used: diff.n_starts,
      });
      pSeries.push(diff.P);
      dsSeries.push(dsVals);
      if (!sigma) sigma = diff.sigma;
      if (onProgress) onProgress(i + 1, cfg.nGeometries);
    }
    return {
      format: "spacetime-ensemble-manifest/v1",
      source: "browser",
      experiment_class: "fixed_geometry_sampling_ensemble",
      config: {
        n_spatial: cfg.nSpatial,
        n_time: cfg.nTime,
        periodic_time: !!cfg.periodicTime,
        n_geometries: cfg.nGeometries,
        master_seed: cfg.masterSeed,
        sigma_max: cfg.sigmaMax,
        n_starts: cfg.nStarts,
        start_policy: "uniform_seeded",
        schema_version: SCHEMA_VERSION,
        algorithm_version: ALGORITHM_VERSION,
        engine_version: ENGINE_VERSION,
      },
      notes: [
        "source=browser preview — Python is authoritative for published claims",
        "experiment_class=fixed_geometry_sampling_ensemble",
        "variability=diffusion_start_sampling_across_runs — NOT independent triangulations",
        "ci95=normal_approx_1.96_stderr (null when n_valid < 2)",
      ],
      sigma: sigma,
      P_ensemble: aggregate(pSeries),
      Ds_ensemble: aggregate(dsSeries),
      geometries: geos,
      runs: geos,
      n_geometries: geos.length,
      n_runs: geos.length,
    };
  }

  function csvCell(v) {
    if (v === null || v === undefined || (typeof v === "number" && !isFinite(v))) return "";
    return String(v);
  }

  function csvP(result) {
    if (!result || !result.sigma || !result.P_ensemble) {
      throw new Error("cannot export CSV: empty or incomplete ensemble result");
    }
    var lines = ["sigma,P_mean,P_std,P_stderr,P_ci95_low,P_ci95_high,n_valid"];
    var a = result.P_ensemble;
    for (var i = 0; i < result.sigma.length; i++) {
      lines.push(
        [
          csvCell(result.sigma[i]),
          csvCell(a.mean[i]),
          csvCell(a.std[i]),
          csvCell(a.stderr[i]),
          csvCell(a.ci95_low[i]),
          csvCell(a.ci95_high[i]),
          csvCell(a.n_valid[i]),
        ].join(",")
      );
    }
    return lines.join("\n");
  }

  function csvDs(result) {
    if (!result || !result.Ds_ensemble || !result.geometries || !result.geometries.length) {
      throw new Error("cannot export CSV: empty or incomplete ensemble result");
    }
    var lines = ["sigma,Ds_mean,Ds_std,Ds_stderr,Ds_ci95_low,Ds_ci95_high,n_valid"];
    var a = result.Ds_ensemble;
    var dsSigma = result.geometries[0].Ds_sigma || [];
    for (var i = 0; i < dsSigma.length; i++) {
      lines.push(
        [
          csvCell(dsSigma[i]),
          csvCell(a.mean[i]),
          csvCell(a.std[i]),
          csvCell(a.stderr[i]),
          csvCell(a.ci95_low[i]),
          csvCell(a.ci95_high[i]),
          csvCell(a.n_valid[i]),
        ].join(",")
      );
    }
    return lines.join("\n");
  }

  var KNOWN_VECTORS = {
    seed0: [1144304738, 1416247, 958946056, 627933444, 2007157716],
    seed42: [2581720956, 1925393290, 3661312704, 2876485805, 750819978],
  };

  function mulberry32Vector(seed, n) {
    var r = new Mulberry32(seed);
    var out = [];
    for (var i = 0; i < n; i++) out.push(r.nextU32());
    return out;
  }

  global.SpacetimeEnsemble = {
    SCHEMA_VERSION: SCHEMA_VERSION,
    ALGORITHM_VERSION: ALGORITHM_VERSION,
    ENGINE_VERSION: ENGINE_VERSION,
    CONFIG_LIMITS: CONFIG_LIMITS,
    KNOWN_VECTORS: KNOWN_VECTORS,
    parseStrictInt: parseStrictInt,
    mulberry32Vector: mulberry32Vector,
    geometrySeed: geometrySeed,
    runEnsemble: runEnsemble,
    csvP: csvP,
    csvDs: csvDs,
    validateConfig: validateConfig,
  };
})(typeof window !== "undefined" ? window : globalThis);
