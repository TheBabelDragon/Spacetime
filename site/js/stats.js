/**
 * Observatory statistical diagnostics display helpers (v0.5).
 * Display-only: does not replace the Python authoritative engine.
 * A stable trace is NOT proof of equilibrium or independence.
 */
(function (global) {
  "use strict";

  function formatRate(x) {
    if (x === null || x === undefined || !isFinite(x)) return "n/a";
    return (100 * x).toFixed(1) + "%";
  }

  function formatNum(x, digits) {
    if (x === null || x === undefined || !isFinite(x)) return "n/a";
    return Number(x).toFixed(digits === undefined ? 3 : digits);
  }

  /**
   * Render a compact diagnostics panel from a statistical-manifest JSON object.
   * @param {object} manifest
   * @param {HTMLElement} root
   */
  function renderStatisticalManifest(manifest, root) {
    if (!root) return;
    root.innerHTML = "";
    if (!manifest || manifest.experiment_class !== "statistical_geometry_ensemble") {
      root.textContent =
        "No statistical_geometry_ensemble manifest loaded. Diagnostics unavailable.";
      return;
    }
    var diag = manifest.diagnostics || {};
    var status = diag.status || "unknown";
    var warn = (diag.warnings || []).concat(
      status !== "ok"
        ? ["Convergence status: " + status + " (not a proof of equilibrium)."]
        : ["Status ok is a finite-run heuristic only."]
    );

    var h = document.createElement("div");
    h.className = "stats-panel";
    h.innerHTML =
      "<h3>Statistical diagnostics (Python authoritative)</h3>" +
      "<p><strong>Status:</strong> " +
      status +
      "</p>";

    var ul = document.createElement("ul");
    warn.forEach(function (w) {
      var li = document.createElement("li");
      li.textContent = w;
      ul.appendChild(li);
    });
    h.appendChild(ul);

    var rhat = (diag.rhat || {}).rhat;
    var p = document.createElement("p");
    p.textContent =
      "R-hat: " +
      formatNum(rhat) +
      " | chains: " +
      (diag.n_chains || 0) +
      " | burn-in: " +
      (diag.burn_in || 0);
    h.appendChild(p);

    var table = document.createElement("table");
    table.innerHTML =
      "<thead><tr><th>Chain</th><th>Seed</th><th>Accept</th><th>ESS</th><th>τ_int</th><th>Retained</th></tr></thead>";
    var tb = document.createElement("tbody");
    (diag.per_chain || []).forEach(function (c) {
      var tr = document.createElement("tr");
      var acc = (c.acceptance || {}).acceptance_rate;
      var ess = (c.ess || {}).ess;
      var tau = (c.autocorr || {}).tau_int;
      tr.innerHTML =
        "<td>" +
        c.chain_id +
        "</td><td>" +
        c.seed +
        "</td><td>" +
        formatRate(acc) +
        "</td><td>" +
        formatNum(ess, 1) +
        "</td><td>" +
        formatNum(tau, 2) +
        "</td><td>" +
        c.n_retained +
        "</td>";
      tb.appendChild(tr);
    });
    table.appendChild(tb);
    h.appendChild(table);

    var note = document.createElement("p");
    note.className = "stats-note";
    note.textContent =
      "Visual stability of a trace does not imply equilibrium or statistical independence.";
    h.appendChild(note);

    root.appendChild(h);
  }

  global.SpacetimeStats = {
    renderStatisticalManifest: renderStatisticalManifest,
    formatRate: formatRate,
    formatNum: formatNum,
  };
})(typeof window !== "undefined" ? window : global);
