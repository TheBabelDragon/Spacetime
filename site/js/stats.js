/**
 * Observatory statistical diagnostics display helpers (v0.5).
 * Display-only: does not replace the Python authoritative engine.
 * Visual stability or overlap of traces does NOT prove equilibrium or independence.
 *
 * Security: all user/manifest-controlled strings go through textContent only.
 * No innerHTML interpolation of manifest data.
 */
(function (global) {
  "use strict";

  var EXPECTED_FORMAT = "spacetime-statistical-manifest/v1";
  var EXPECTED_CLASS = "statistical_geometry_ensemble";
  var COLORS = ["#3b82f6", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#ec4899"];

  function formatRate(x) {
    if (x === null || x === undefined || !isFinite(x)) return "n/a";
    return (100 * x).toFixed(1) + "%";
  }

  function formatNum(x, digits) {
    if (x === null || x === undefined || !isFinite(x)) return "n/a";
    return Number(x).toFixed(digits === undefined ? 3 : digits);
  }

  function isPlainObject(v) {
    return v !== null && typeof v === "object" && !Array.isArray(v);
  }

  function asArray(v) {
    return Array.isArray(v) ? v : [];
  }

  function validateManifest(manifest) {
    if (manifest === null || manifest === undefined) {
      return { ok: false, error: "manifest is null or undefined", reason: "null_or_undefined" };
    }
    if (!isPlainObject(manifest)) {
      return { ok: false, error: "manifest is not an object", reason: "not_object" };
    }
    if (manifest.format !== EXPECTED_FORMAT) {
      return {
        ok: false,
        error: "unexpected format (expected " + EXPECTED_FORMAT + ", got " + String(manifest.format) + ")",
        reason: "unexpected_format",
      };
    }
    if (manifest.experiment_class !== EXPECTED_CLASS) {
      return {
        ok: false,
        error: "unexpected experiment_class (expected " + EXPECTED_CLASS + ", got " + String(manifest.experiment_class) + ")",
        reason: "unexpected_experiment_class",
      };
    }
    if (!isPlainObject(manifest.diagnostics)) {
      return { ok: false, error: "missing or invalid diagnostics object", reason: "missing_diagnostics" };
    }
    if (!Array.isArray(manifest.chains)) {
      return { ok: false, error: "chains must be an array", reason: "missing_chains_array" };
    }
    return { ok: true };
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function appendRow(tbody, cells) {
    var tr = document.createElement("tr");
    asArray(cells).forEach(function (c) {
      var td = document.createElement("td");
      td.textContent = c === null || c === undefined ? "" : String(c);
      tr.appendChild(td);
    });
    tbody.appendChild(tr);
  }

  function numericSeries(series) {
    var out = [];
    if (!Array.isArray(series)) return out;
    for (var i = 0; i < series.length; i++) {
      var v = Number(series[i]);
      out.push(isFinite(v) ? v : null);
    }
    return out;
  }

  function drawTrace(canvas, series, color) {
    if (!canvas || typeof canvas.getContext !== "function") return;
    var ctx = canvas.getContext("2d");
    if (!ctx) return;
    var w = canvas.width || 320;
    var h = canvas.height || 80;
    ctx.clearRect(0, 0, w, h);
    var nums = numericSeries(series).filter(function (v) { return v !== null; });
    if (nums.length === 0) return;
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
    var all = numericSeries(series);
    ctx.strokeStyle = color || COLORS[0];
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    var started = false;
    var n = all.length;
    for (var k = 0; k < n; k++) {
      if (all[k] === null) {
        started = false;
        continue;
      }
      var x = (k / Math.max(n - 1, 1)) * (w - 4) + 2;
      var y = h - 2 - ((all[k] - min) / (max - min)) * (h - 4);
      if (!started) {
        ctx.moveTo(x, y);
        started = true;
      } else {
        ctx.lineTo(x, y);
      }
    }
    ctx.stroke();
  }

  function drawOverlay(canvas, seriesList, colors, labels) {
    if (!canvas || typeof canvas.getContext !== "function") return;
    var ctx = canvas.getContext("2d");
    if (!ctx) return;
    var w = canvas.width || 640;
    var h = canvas.height || 160;
    ctx.clearRect(0, 0, w, h);

    var list = asArray(seriesList);
    var all = [];
    var maxLen = 0;
    list.forEach(function (s) {
      var nums = numericSeries(s);
      maxLen = Math.max(maxLen, nums.length);
      nums.forEach(function (v) {
        if (v !== null) all.push(v);
      });
    });
    if (all.length === 0 || maxLen === 0) {
      ctx.fillStyle = "#64748b";
      ctx.font = "12px sans-serif";
      ctx.fillText("No numeric series to overlay", 8, 20);
      return;
    }
    var min = all[0];
    var max = all[0];
    for (var j = 1; j < all.length; j++) {
      if (all[j] < min) min = all[j];
      if (all[j] > max) max = all[j];
    }
    if (min === max) {
      min -= 0.5;
      max += 0.5;
    }

    ctx.strokeStyle = "#e2e8f0";
    ctx.lineWidth = 1;
    for (var g = 0; g < 4; g++) {
      var gy = 2 + ((h - 4) * g) / 3;
      ctx.beginPath();
      ctx.moveTo(2, gy);
      ctx.lineTo(w - 2, gy);
      ctx.stroke();
    }

    list.forEach(function (series, idx) {
      var nums = numericSeries(series);
      if (!nums.length) return;
      ctx.strokeStyle = (colors && colors[idx]) || COLORS[idx % COLORS.length];
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      var started = false;
      for (var k = 0; k < nums.length; k++) {
        if (nums[k] === null) {
          started = false;
          continue;
        }
        var x = (k / Math.max(maxLen - 1, 1)) * (w - 4) + 2;
        var y = h - 2 - ((nums[k] - min) / (max - min)) * (h - 4);
        if (!started) {
          ctx.moveTo(x, y);
          started = true;
        } else {
          ctx.lineTo(x, y);
        }
      }
      ctx.stroke();
    });

    var labs = asArray(labels);
    if (labs.length) {
      ctx.font = "11px sans-serif";
      labs.forEach(function (lab, idx) {
        ctx.fillStyle = (colors && colors[idx]) || COLORS[idx % COLORS.length];
        ctx.fillText(String(lab), 8, 14 + idx * 14);
      });
    }
  }

  function safeChainSeries(ch, key) {
    if (!isPlainObject(ch)) return [];
    return Array.isArray(ch[key]) ? ch[key] : [];
  }

  function chainLabel(ch, idx, kind, n) {
    var id = isPlainObject(ch) && ch.chain_id != null ? ch.chain_id : idx;
    var seed = isPlainObject(ch) && ch.seed != null ? ch.seed : "?";
    return "chain " + id + " seed=" + seed + " " + kind + " (n=" + n + ")";
  }

  function renderStatisticalManifest(manifest, root) {
    if (!root) return;
    while (root.firstChild) root.removeChild(root.firstChild);

    var check = validateManifest(manifest);
    if (!check.ok) {
      root.appendChild(
        el("div", "stats-error", "Cannot render statistical manifest: " + (check.error || check.reason || "invalid"))
      );
      return;
    }

    var diag = isPlainObject(manifest.diagnostics) ? manifest.diagnostics : {};
    var status = diag.status != null ? String(diag.status) : "unknown";
    var warn = [];
    asArray(diag.warnings).forEach(function (w) {
      warn.push(String(w));
    });
    if (status !== "ok") {
      warn.push("Convergence status: " + status + " (not a proof of equilibrium).");
    } else {
      warn.push("Status ok is a finite-run heuristic only.");
    }

    var panel = el("div", "stats-panel");
    panel.appendChild(el("h3", null, "Statistical diagnostics (Python authoritative)"));

    var statusP = el("p", null, null);
    statusP.appendChild(el("strong", null, "Status: "));
    statusP.appendChild(document.createTextNode(status));
    panel.appendChild(statusP);

    var ul = document.createElement("ul");
    warn.forEach(function (w) {
      ul.appendChild(el("li", null, w));
    });
    panel.appendChild(ul);

    var cfg = isPlainObject(manifest.config) ? manifest.config : {};
    panel.appendChild(
      el(
        "p",
        "stats-config",
        "primary=" +
          String(cfg.primary_observable != null ? cfg.primary_observable : "?") +
          " | chains=" +
          String(diag.n_chains != null ? diag.n_chains : 0) +
          " | burn-in=" +
          String(diag.burn_in != null ? diag.burn_in : "?") +
          " | thin=" +
          String(diag.thin != null ? diag.thin : "?") +
          " | master_seed=" +
          String(cfg.master_seed != null ? cfg.master_seed : "?") +
          " | schema=" +
          String(manifest.format || "?")
      )
    );

    var rhatObj = isPlainObject(diag.rhat) ? diag.rhat : {};
    panel.appendChild(
      el(
        "p",
        null,
        "R-hat: " +
          formatNum(rhatObj.rhat) +
          " (raw classical split; bounded_at_one=" +
          String(rhatObj.bounded_at_one === true) +
          "; reliable=" +
          String(rhatObj.reliable === true) +
          (rhatObj.reason ? "; reason=" + String(rhatObj.reason) : "") +
          ")"
      )
    );

    var table = document.createElement("table");
    var thead = document.createElement("thead");
    var hr = document.createElement("tr");
    [
      "Chain", "Seed", "Accept", "Att", "Acc", "Rej", "Inv",
      "ESS", "τ_int", "n/τ", "ESS ok", "IACT ok", "Raw", "Retained",
    ].forEach(function (h) {
      hr.appendChild(el("th", null, h));
    });
    thead.appendChild(hr);
    table.appendChild(thead);
    var tbody = document.createElement("tbody");
    asArray(diag.per_chain).forEach(function (c) {
      if (!isPlainObject(c)) return;
      var acc = isPlainObject(c.acceptance) ? c.acceptance : {};
      var ess = isPlainObject(c.ess) ? c.ess : {};
      var ac = isPlainObject(c.autocorr) ? c.autocorr : {};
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
        formatNum(ac.n_over_tau, 2),
        ess.reliable === true ? "yes" : "no",
        ac.reliable === true ? "yes" : "no",
        c.n_raw,
        c.n_retained,
      ]);
    });
    table.appendChild(tbody);
    panel.appendChild(table);

    panel.appendChild(
      el(
        "p",
        "stats-cross",
        "Cross-chain: R-hat reliability and per-chain ESS/IACT flags above. One unreliable chain keeps overall status from being 'ok'. Computable τ_int does not imply reliable."
      )
    );

    var chains = asArray(manifest.chains);

    if (chains.length > 0) {
      panel.appendChild(el("h4", null, "Cross-chain overlay (retained primary, shared scale)"));
      panel.appendChild(
        el(
          "p",
          "stats-overlay-note",
          "Same axes and sample index. Unequal lengths are handled per series. Visual overlap does not prove convergence or equilibrium."
        )
      );
      var overlayWrap = el("div", "stats-overlay-wrap");
      var overlayCanvas = document.createElement("canvas");
      overlayCanvas.width = 640;
      overlayCanvas.height = 160;
      overlayCanvas.className = "stats-overlay-canvas";
      overlayWrap.appendChild(overlayCanvas);
      panel.appendChild(overlayWrap);

      var retainedList = [];
      var retainedLabels = [];
      chains.forEach(function (ch, idx) {
        var series = safeChainSeries(ch, "retained_primary");
        retainedList.push(series);
        retainedLabels.push(chainLabel(ch, idx, "retained", series.length));
      });
      try {
        drawOverlay(overlayCanvas, retainedList, COLORS, retainedLabels);
      } catch (e) {}

      var hasRaw = chains.some(function (ch) {
        return safeChainSeries(ch, "raw_primary").length > 0;
      });
      if (hasRaw) {
        panel.appendChild(el("h4", null, "Cross-chain overlay (raw primary, shared scale)"));
        var rawWrap = el("div", "stats-overlay-wrap");
        var rawCanvas = document.createElement("canvas");
        rawCanvas.width = 640;
        rawCanvas.height = 160;
        rawCanvas.className = "stats-overlay-canvas";
        rawWrap.appendChild(rawCanvas);
        panel.appendChild(rawWrap);
        var rawList = [];
        var rawLabels = [];
        chains.forEach(function (ch, idx) {
          var series = safeChainSeries(ch, "raw_primary");
          rawList.push(series);
          rawLabels.push(chainLabel(ch, idx, "raw", series.length));
        });
        try {
          drawOverlay(rawCanvas, rawList, COLORS, rawLabels);
        } catch (e) {}
      }

      panel.appendChild(el("h4", null, "Per-chain traces (retained)"));
      var tracesDiv = el("div", "stats-traces");
      chains.forEach(function (ch, idx) {
        if (!isPlainObject(ch)) return;
        var series = safeChainSeries(ch, "retained_primary");
        if (!series.length) series = safeChainSeries(ch, "raw_primary");
        var wrap = el("div", "stats-trace-wrap");
        wrap.appendChild(
          el("div", "stats-trace-label", chainLabel(ch, idx, "retained", series.length))
        );
        var canvas = document.createElement("canvas");
        canvas.width = 320;
        canvas.height = 80;
        canvas.className = "stats-trace-canvas";
        wrap.appendChild(canvas);
        tracesDiv.appendChild(wrap);
        try {
          drawTrace(canvas, series, COLORS[idx % COLORS.length]);
        } catch (e) {}
      });
      panel.appendChild(tracesDiv);
    }

    panel.appendChild(
      el(
        "p",
        "stats-note",
        "Visual stability or overlap of traces does not imply equilibrium or statistical independence. Python is authoritative; this panel is display-only."
      )
    );

    root.appendChild(panel);
  }

  global.SpacetimeStats = {
    renderStatisticalManifest: renderStatisticalManifest,
    validateManifest: validateManifest,
    formatRate: formatRate,
    formatNum: formatNum,
    drawOverlay: drawOverlay,
    drawTrace: drawTrace,
  };
})(typeof window !== "undefined" ? window : global);
