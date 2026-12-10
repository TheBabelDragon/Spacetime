/**
 * Observatory statistical diagnostics display helpers (v0.5).
 * Display-only: does not replace the Python authoritative engine.
 * A stable trace is NOT proof of equilibrium or independence.
 *
 * Security: never interpolate manifest strings into innerHTML.
 * All dynamic text uses textContent / DOM APIs only.
 */
(function (global) {
  "use strict";

  var EXPECTED_FORMAT = "spacetime-statistical-manifest/v1";
  var EXPECTED_CLASS = "statistical_geometry_ensemble";

  function formatRate(x) {
    if (x === null || x === undefined || !isFinite(x)) return "n/a";
    return (100 * x).toFixed(1) + "%";
  }

  function formatNum(x, digits) {
    if (x === null || x === undefined || !isFinite(x)) return "n/a";
    return Number(x).toFixed(digits === undefined ? 3 : digits);
  }

  /**
   * Validate a statistical manifest structure (no DOM).
   * Returns { ok: boolean, reason?: string, schema_version?: string }.
   */
  function validateManifest(manifest) {
    if (manifest === null || manifest === undefined) {
      return { ok: false, reason: "null_or_undefined" };
    }
    if (typeof manifest !== "object" || Array.isArray(manifest)) {
      return { ok: false, reason: "not_object" };
    }
    if (manifest.format !== EXPECTED_FORMAT) {
      return { ok: false, reason: "unexpected_format" };
    }
    if (manifest.experiment_class !== EXPECTED_CLASS) {
      return { ok: false, reason: "unexpected_experiment_class" };
    }
    if (!manifest.diagnostics || typeof manifest.diagnostics !== "object") {
      return { ok: false, reason: "missing_diagnostics" };
    }
    if (!Array.isArray(manifest.chains)) {
      return { ok: false, reason: "missing_chains_array" };
    }
    var cfg = manifest.config || {};
    return {
      ok: true,
      schema_version: cfg.schema_version || manifest.observable_schema_version || "unknown",
      format: manifest.format,
      experiment_class: manifest.experiment_class,
    };
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function appendRow(tbody, cells) {
    var tr = document.createElement("tr");
    cells.forEach(function (c) {
      var td = document.createElement("td");
      td.textContent = c === null || c === undefined ? "n/a" : String(c);
      tr.appendChild(td);
    });
    tbody.appendChild(tr);
  }

  /**
   * Draw a simple polyline time-series on a canvas (display only).
   */
  function drawTrace(canvas, series, color) {
    if (!canvas || !canvas.getContext || !series || series.length < 2) return;
    var ctx = canvas.getContext("2d");
    var w = canvas.width;
    var h = canvas.height;
    ctx.clearRect(0, 0, w, h);
    var nums = [];
    for (var i = 0; i < series.length; i++) {
      var v = Number(series[i]);
      if (isFinite(v)) nums.push(v);
    }
    if (nums.length < 2) {
      ctx.fillStyle = "#888";
      ctx.fillText("insufficient points", 8, h / 2);
      return;
    }
    var min = nums[0];
    var max = nums[0];
    for (var j = 1; j < nums.length; j++) {
      if (nums[j] < min) min = nums[j];
      if (nums[j] > max) max = nums[j];
    }
    if (min === max) {
      min -= 0.5;
      max += 0.5;
    }
    ctx.strokeStyle = color || "#3b82f6";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    for (var k = 0; k < nums.length; k++) {
      var x = (k / (nums.length - 1)) * (w - 4) + 2;
      var y = h - 2 - ((nums[k] - min) / (max - min)) * (h - 4);
      if (k === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  }

  /**
   * Render a full diagnostics panel from a statistical-manifest JSON object.
   * Uses DOM creation + textContent only. Malformed fields are tolerated.
   * @param {object} manifest
   * @param {HTMLElement} root
   */
  function renderStatisticalManifest(manifest, root) {
    if (!root) return;
    // Clear safely
    while (root.firstChild) root.removeChild(root.firstChild);

    var validation = validateManifest(manifest);
    if (!validation.ok) {
      root.appendChild(
        el(
          "p",
          "stats-error",
          "No valid statistical_geometry_ensemble manifest loaded (" +
            (validation.reason || "unknown") +
            "). Diagnostics unavailable."
        )
      );
      return;
    }

    var diag = manifest.diagnostics || {};
    var status = String(diag.status || "unknown");
    var cfg = manifest.config || {};
    var panel = el("div", "stats-panel");

    // Header
    panel.appendChild(el("h3", null, "Statistical diagnostics (Python authoritative)"));

    var statusP = el("p", null, null);
    statusP.appendChild(el("strong", null, "Status: "));
    statusP.appendChild(document.createTextNode(status));
    panel.appendChild(statusP);

    // Warnings
    var warnList = Array.isArray(diag.warnings) ? diag.warnings.slice() : [];
    if (status !== "ok") {
      warnList.push(
        "Convergence status: " + status + " (not a proof of equilibrium)."
      );
    } else {
      warnList.push("Status ok is a finite-run heuristic only.");
    }
    var ul = el("ul", "stats-warnings");
    warnList.forEach(function (w) {
      ul.appendChild(el("li", null, String(w)));
    });
    panel.appendChild(ul);

    // Config summary
    var cfgP = el("p", "stats-config");
    cfgP.textContent =
      "Config: n_chains=" +
      (cfg.n_chains != null ? cfg.n_chains : diag.n_chains || "?") +
      " | n_steps=" +
      (cfg.n_steps != null ? cfg.n_steps : "?") +
      " | burn_in=" +
      (cfg.burn_in != null ? cfg.burn_in : diag.burn_in || 0) +
      " | thin=" +
      (cfg.thin != null ? cfg.thin : diag.thin || 1) +
      " | primary=" +
      (cfg.primary_observable || "crossed_plaquette_fraction") +
      " | seed=" +
      (cfg.master_seed != null ? cfg.master_seed : "?") +
      " | schema=" +
      (validation.schema_version || "?");
    panel.appendChild(cfgP);

    // R-hat
    var rhatObj = diag.rhat || {};
    var rhatP = el("p", null, null);
    rhatP.textContent =
      "R-hat (classical split): " +
      formatNum(rhatObj.rhat) +
      " | reliable: " +
      String(rhatObj.reliable === true) +
      " | reason: " +
      String(rhatObj.reason || "n/a") +
      " | chains: " +
      (diag.n_chains || 0);
    panel.appendChild(rhatP);

    // Per-chain table
    var table = document.createElement("table");
    table.className = "stats-table";
    var thead = document.createElement("thead");
    var hr = document.createElement("tr");
    [
      "Chain",
      "Seed",
      "Accept",
      "Attempted",
      "Accepted",
      "Rejected",
      "Invalid",
      "ESS",
      "τ_int",
      "ESS ok",
      "IACT ok",
      "Raw",
      "Retained",
    ].forEach(function (label) {
      hr.appendChild(el("th", null, label));
    });
    thead.appendChild(hr);
    table.appendChild(thead);
    var tbody = document.createElement("tbody");
    (diag.per_chain || []).forEach(function (c) {
      var acc = c.acceptance || {};
      var ess = c.ess || {};
      var ac = c.autocorr || {};
      appendRow(tbody, [
        c.chain_id,
        c.seed,
        formatRate(acc.acceptance_rate),
        acc.attempted,
        acc.accepted,
        acc.rejected,
        acc.invalid,
        formatNum(ess.ess, 1),
        formatNum(ac.tau_int, 2),
        ess.reliable === true ? "yes" : "no",
        ac.reliable === true ? "yes" : "no",
        c.n_raw,
        c.n_retained,
      ]);
    });
    table.appendChild(tbody);
    panel.appendChild(table);

    // Cross-chain comparison note
    var cross = el(
      "p",
      "stats-cross",
      "Cross-chain: R-hat reliability and per-chain ESS/IACT flags above. One unreliable chain keeps overall status from being 'ok'."
    );
    panel.appendChild(cross);

    // Primary observable traces
    var chains = Array.isArray(manifest.chains) ? manifest.chains : [];
    if (chains.length > 0) {
      panel.appendChild(el("h4", null, "Primary observable traces (retained)"));
      var tracesDiv = el("div", "stats-traces");
      chains.forEach(function (ch, idx) {
        var series =
          (ch && ch.retained_primary) ||
          (ch && ch.raw_primary) ||
          [];
        var wrap = el("div", "stats-trace-wrap");
        wrap.appendChild(
          el(
            "div",
            "stats-trace-label",
            "Chain " +
              (ch.chain_id != null ? ch.chain_id : idx) +
              " (n=" +
              series.length +
              ")"
          )
        );
        var canvas = document.createElement("canvas");
        canvas.width = 320;
        canvas.height = 80;
        canvas.className = "stats-trace-canvas";
        wrap.appendChild(canvas);
        tracesDiv.appendChild(wrap);
        // Defer draw so layout is ready
        try {
          drawTrace(canvas, series, ["#3b82f6", "#10b981", "#f59e0b", "#ef4444"][idx % 4]);
        } catch (e) {
          /* ignore canvas failures in headless */
        }
      });
      panel.appendChild(tracesDiv);
    }

    var note = el(
      "p",
      "stats-note",
      "Visual stability of a trace does not imply equilibrium or statistical independence. Python is authoritative; this panel is display-only."
    );
    panel.appendChild(note);

    root.appendChild(panel);
  }

  global.SpacetimeStats = {
    renderStatisticalManifest: renderStatisticalManifest,
    validateManifest: validateManifest,
    formatRate: formatRate,
    formatNum: formatNum,
  };
})(typeof window !== "undefined" ? window : global);
