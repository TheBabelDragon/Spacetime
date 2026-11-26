(function () {
  "use strict";
  const state = {
    geom: null,
    diffusion: null,
    manifest: null,
    ensemble: null,
    worker: null,
    activeRunId: null,
    runSeq: 0,
  };
  const $ = (id) => document.getElementById(id);

  (function setBuildId() {
    var el = $("buildId");
    if (!el) return;
    var b = window.__SPACETIME_BUILD__ || {};
    var eng = (window.SpacetimeEnsemble && SpacetimeEnsemble.ENGINE_VERSION) || "n/a";
    var schema =
      (window.SpacetimeEnsemble && SpacetimeEnsemble.SCHEMA_VERSION) || b.schema || "n/a";
    // Only report git SHA when the build injects it — never invent one
    var sha = b.git_sha ? " · " + b.git_sha : "";
    el.textContent =
      "UI " + (b.ui || "0.3.0") + " · py 0.3.0 · " + eng + " · " + schema + sha;
  })();

  function setEnsembleControlsEnabled(enabled) {
    ["btnEnsemble", "ensNGeom", "ensSeed", "ensSigma", "ensStarts"].forEach(function (id) {
      var el = $(id);
      if (el) el.disabled = !enabled;
    });
    var cancel = $("btnCancelEns");
    if (cancel) cancel.disabled = enabled;
  }

  function terminateWorker() {
    if (state.worker) {
      try {
        state.worker.terminate();
      } catch (e) {}
      state.worker = null;
    }
    state.activeRunId = null;
    setEnsembleControlsEnabled(true);
  }

  function readParams() {
    return {
      nSpatial: Math.max(3, parseInt($("nSpatial").value, 10) || 6),
      nTime: Math.max(2, parseInt($("nTime").value, 10) || 4),
      periodicTime: $("periodicTime").checked,
    };
  }

  function buildGeometry() {
    const p = readParams();
    try {
      state.geom = SpacetimeCDT.buildFlatCDT(p.nSpatial, p.nTime, p.periodicTime);
      state.manifest = SpacetimeCDT.toManifest(state.geom, {
        note: "Browser-side flat CDT construction",
      });
      renderGeometry();
      renderManifest();
      updateGeomMeta();
      runValidationTable();
    } catch (err) {
      $("geomMeta").textContent = "Error: " + err.message;
    }
  }

  function vizOpts() {
    return {
      showSpacelike: $("showSpacelike").checked,
      showTimelike: $("showTimelike").checked,
      showTriangles: $("showTriangles").checked,
      showLabels: $("showLabels").checked,
    };
  }

  function renderGeometry() {
    SpacetimeCDT.drawGeometry($("cdtCanvas"), state.geom, vizOpts());
  }

  function updateGeomMeta() {
    if (!state.geom) {
      $("geomMeta").textContent = "No geometry.";
      return;
    }
    const g = state.geom;
    $("geomMeta").textContent = [
      "source: " + g.source + " (browser)",
      "topology: " + g.topology,
      "N=" + g.config.n_spatial + " T=" + g.config.n_time + " periodic=" + g.config.periodic_time,
      "N0=" + g.n0 + " N2=" + g.n2,
    ].join("\n");
  }

  function runDiffusion() {
    if (!state.geom) buildGeometry();
    if (!state.geom) return;
    const sigmaMax = Math.max(2, parseInt($("sigmaMax").value, 10) || 40);
    const nStarts = Math.max(1, parseInt($("nStarts").value, 10) || 32);
    const seed = parseInt($("diffSeed").value, 10) || 0;
    const adj = SpacetimeCDT.primalGraph(state.geom);
    state.diffusion = SpacetimeDiffusion.randomWalkReturnProbabilities(
      adj,
      sigmaMax,
      nStarts,
      seed
    );
    SpacetimeDiffusion.drawSpectral($("spectralCanvas"), state.diffusion);
    $("spectralMeta").textContent = "source: browser · primal · σ_max=" + sigmaMax;
  }

  function renderManifest() {
    if (!state.manifest) {
      $("manifestView").textContent = "No experiment loaded.";
      return;
    }
    $("manifestView").textContent = JSON.stringify(state.manifest, null, 2);
  }

  function downloadJSON(obj, filename) {
    const blob = new Blob([JSON.stringify(obj, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    setTimeout(function () {
      URL.revokeObjectURL(url);
    }, 0);
  }

  function importJSON(file) {
    const reader = new FileReader();
    reader.onload = function () {
      try {
        const data = JSON.parse(reader.result);
        if (data.source === "browser") {
          $("manifestView").textContent =
            JSON.stringify(data, null, 2) +
            "\n\n/* WARNING: browser preview — not authoritative Python */";
        }
        if (data.config && data.config.n_spatial) {
          $("nSpatial").value = data.config.n_spatial;
          $("nTime").value = data.config.n_time;
          $("periodicTime").checked = !!data.config.periodic_time;
          state.geom = SpacetimeCDT.buildFlatCDT(
            data.config.n_spatial,
            data.config.n_time,
            !!data.config.periodic_time
          );
          state.manifest = data;
          if (data.experiment_class) state.ensemble = data;
          renderGeometry();
          updateGeomMeta();
          renderManifest();
          runValidationTable();
        } else {
          state.manifest = data;
          renderManifest();
        }
      } catch (e) {
        $("manifestView").textContent = "Import error: " + e.message;
      }
    };
    reader.readAsText(file);
  }

  function runValidationTable() {
    const tbody = $("vectorTable").querySelector("tbody");
    tbody.innerHTML = "";
    const vectors = [
      {
        name: "Cylinder N=4,T=3",
        expected: 16,
        actual: function () {
          return SpacetimeCDT.buildFlatCDT(4, 3, false).n2;
        },
      },
      {
        name: "Torus N=4,T=3",
        expected: 24,
        actual: function () {
          return SpacetimeCDT.buildFlatCDT(4, 3, true).n2;
        },
      },
      {
        name: "Cylinder N=3,T=2",
        expected: 6,
        actual: function () {
          return SpacetimeCDT.buildFlatCDT(3, 2, false).n2;
        },
      },
    ];
    vectors.forEach(function (v) {
      var actual = v.actual();
      var match = actual === v.expected;
      var tr = document.createElement("tr");
      tr.innerHTML =
        "<td>" +
        v.name +
        "</td><td>" +
        v.expected +
        "</td><td>" +
        actual +
        '</td><td class="' +
        (match ? "match-ok" : "match-fail") +
        '">' +
        (match ? "yes" : "no") +
        "</td>";
      tbody.appendChild(tr);
    });
    $("validationReport").textContent = "Shared N2 test vectors";
  }

  function drawEnsemble(result) {
    var canvas = $("ensembleCanvas");
    if (!canvas || !result) return;
    var ctx = canvas.getContext("2d");
    var w = canvas.width,
      h = canvas.height;
    ctx.clearRect(0, 0, w, h);
    var dsSigma = result.geometries[0] ? result.geometries[0].Ds_sigma : [];
    var mean = result.Ds_ensemble.mean;
    var lo = result.Ds_ensemble.ci95_low;
    var hi = result.Ds_ensemble.ci95_high;
    if (!dsSigma.length) return;
    var pad = { l: 48, r: 16, t: 20, b: 36 };
    var maxS = Math.max.apply(null, dsSigma);
    var vals = mean.concat(lo).concat(hi).filter(function (x) {
      return x !== null && isFinite(x);
    });
    var ymin = Math.min.apply(null, vals.concat([0]));
    var ymax = Math.max.apply(null, vals.concat([2]));
    function xMap(s) {
      return pad.l + ((w - pad.l - pad.r) * Math.log(s)) / Math.log(maxS);
    }
    function yMap(v) {
      return pad.t + (h - pad.t - pad.b) * (1 - (v - ymin) / (ymax - ymin || 1));
    }
    ctx.strokeStyle = "#1e2d45";
    ctx.beginPath();
    ctx.moveTo(pad.l, pad.t);
    ctx.lineTo(pad.l, h - pad.b);
    ctx.lineTo(w - pad.r, h - pad.b);
    ctx.stroke();
    ctx.fillStyle = "rgba(167,139,250,0.15)";
    ctx.beginPath();
    var started = false;
    for (var i = 0; i < dsSigma.length; i++) {
      if (hi[i] == null || !isFinite(hi[i])) continue;
      var x = xMap(dsSigma[i]),
        y = yMap(hi[i]);
      if (!started) {
        ctx.moveTo(x, y);
        started = true;
      } else ctx.lineTo(x, y);
    }
    for (var j = dsSigma.length - 1; j >= 0; j--) {
      if (lo[j] == null || !isFinite(lo[j])) continue;
      ctx.lineTo(xMap(dsSigma[j]), yMap(lo[j]));
    }
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = "#a78bfa";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    started = false;
    for (var k = 0; k < dsSigma.length; k++) {
      if (mean[k] == null || !isFinite(mean[k])) continue;
      var xx = xMap(dsSigma[k]),
        yy = yMap(mean[k]);
      if (!started) {
        ctx.moveTo(xx, yy);
        started = true;
      } else ctx.lineTo(xx, yy);
    }
    ctx.stroke();
  }

  function readEnsembleConfig() {
    // Strict integer parse — validateConfig enforces bounds
    var nSpatial = parseInt($("nSpatial").value, 10);
    var nTime = parseInt($("nTime").value, 10);
    var nGeometries = parseInt($("ensNGeom").value, 10);
    var masterSeed = parseInt($("ensSeed").value, 10);
    var sigmaMax = parseInt($("ensSigma").value, 10);
    var nStarts = parseInt($("ensStarts").value, 10);
    return SpacetimeEnsemble.validateConfig({
      nSpatial: nSpatial,
      nTime: nTime,
      periodicTime: $("periodicTime").checked,
      nGeometries: nGeometries,
      masterSeed: isNaN(masterSeed) ? 0 : masterSeed,
      sigmaMax: sigmaMax,
      nStarts: nStarts,
    });
  }

  function runEnsembleUI() {
    var cfg;
    try {
      cfg = readEnsembleConfig();
    } catch (e) {
      $("ensMeta").textContent = "Config error: " + e.message;
      return;
    }

    // Terminate any previous worker so stale results cannot apply
    terminateWorker();
    state.runSeq += 1;
    var runId = "run-" + state.runSeq;
    state.activeRunId = runId;

    $("ensMeta").textContent = "Starting worker…";
    setEnsembleControlsEnabled(false);

    try {
      state.worker = new Worker("js/ensemble_worker.js");
    } catch (err) {
      $("ensMeta").textContent =
        "Worker creation failed: " + (err && err.message ? err.message : err);
      setEnsembleControlsEnabled(true);
      state.activeRunId = null;
      return;
    }

    state.worker.onmessage = function (ev) {
      var msg = ev.data || {};
      // Ignore stale responses from a superseded run
      if (msg.runId !== state.activeRunId) return;

      if (msg.type === "progress") {
        $("ensMeta").textContent =
          "Progress " + msg.current + " / " + msg.total + " (worker)";
        return;
      }
      if (msg.type === "result") {
        state.ensemble = msg.result;
        state.manifest = msg.result;
        drawEnsemble(msg.result);
        renderManifest();
        $("ensMeta").textContent = [
          "source: browser (preview — not Python)",
          "class: fixed_geometry_sampling_ensemble",
          "runs=" +
            msg.result.n_geometries +
            " (same flat geometry; start-sampling only)",
          "seed=" + cfg.masterSeed,
          "algorithm=" + msg.result.config.algorithm_version,
          "ci95=" + (msg.result.Ds_ensemble.ci95_method || "normal_approx_1.96_stderr"),
        ].join("\n");
        terminateWorker();
        return;
      }
      if (msg.type === "cancelled") {
        $("ensMeta").textContent = "Cancelled.";
        terminateWorker();
        return;
      }
      if (msg.type === "error") {
        $("ensMeta").textContent = "Error: " + msg.message;
        terminateWorker();
      }
    };

    state.worker.onerror = function (err) {
      if (state.activeRunId !== runId) return;
      $("ensMeta").textContent =
        "Worker error: " + (err && err.message ? err.message : "unknown");
      terminateWorker();
    };

    state.worker.postMessage({ type: "run", runId: runId, config: cfg });
  }

  function cancelEnsemble() {
    if (!state.worker || !state.activeRunId) return;
    try {
      state.worker.postMessage({ type: "cancel", runId: state.activeRunId });
    } catch (e) {}
    // Hard stop after cooperative cancel request
    setTimeout(function () {
      if (state.worker) terminateWorker();
    }, 50);
    $("ensMeta").textContent = "Cancelling…";
  }

  $("btnBuild").addEventListener("click", buildGeometry);
  $("btnDiffuse").addEventListener("click", runDiffusion);
  $("btnExport").addEventListener("click", function () {
    if (!state.geom) buildGeometry();
    downloadJSON(state.manifest || SpacetimeCDT.toManifest(state.geom), "cdt-geometry.json");
  });
  $("btnManifestExport").addEventListener("click", function () {
    if (!state.manifest) buildGeometry();
    downloadJSON(state.manifest, "spacetime-manifest.json");
  });
  $("btnImport").addEventListener("click", function () {
    $("fileImport").click();
  });
  $("fileImport").addEventListener("change", function (e) {
    if (e.target.files && e.target.files[0]) importJSON(e.target.files[0]);
  });
  $("btnLoadSample").addEventListener("click", function () {
    $("nSpatial").value = 5;
    $("nTime").value = 3;
    buildGeometry();
  });
  ["showSpacelike", "showTimelike", "showTriangles", "showLabels"].forEach(function (id) {
    if ($(id)) $(id).addEventListener("change", renderGeometry);
  });
  if ($("btnEnsemble")) $("btnEnsemble").addEventListener("click", runEnsembleUI);
  if ($("btnCancelEns")) $("btnCancelEns").addEventListener("click", cancelEnsemble);
  if ($("btnExportEnsJson"))
    $("btnExportEnsJson").addEventListener("click", function () {
      if (!state.ensemble) {
        $("ensMeta").textContent = "No ensemble result to export — run first.";
        return;
      }
      downloadJSON(state.ensemble, "ensemble-manifest.json");
    });
  if ($("btnExportEnsCsv"))
    $("btnExportEnsCsv").addEventListener("click", function () {
      if (!state.ensemble) {
        $("ensMeta").textContent = "No ensemble result to export — run first.";
        return;
      }
      try {
        var blob = new Blob(
          [SpacetimeEnsemble.csvP(state.ensemble) + "\n\n" + SpacetimeEnsemble.csvDs(state.ensemble)],
          { type: "text/csv" }
        );
        var url = URL.createObjectURL(blob);
        var a = document.createElement("a");
        a.href = url;
        a.download = "ensemble-curves.csv";
        a.click();
        setTimeout(function () {
          URL.revokeObjectURL(url);
        }, 0);
      } catch (e) {
        $("ensMeta").textContent = "CSV export error: " + e.message;
      }
    });

  setEnsembleControlsEnabled(true);
  buildGeometry();
  runValidationTable();
})();
