// Node smoke + renderer tests for SpacetimeStats (no real browser required).
// Uses a minimal DOM stub so renderStatisticalManifest can be exercised.
import { readFileSync } from "fs";
import vm from "vm";

const src = readFileSync("site/js/stats.js", "utf8");

function makeDomStub() {
  function Node() {
    this.childNodes = [];
    this.textContent = "";
    this.className = "";
    this.width = 0;
    this.height = 0;
  }
  Node.prototype.appendChild = function (c) {
    this.childNodes.push(c);
    return c;
  };
  Node.prototype.removeChild = function (c) {
    const i = this.childNodes.indexOf(c);
    if (i >= 0) this.childNodes.splice(i, 1);
    return c;
  };
  Object.defineProperty(Node.prototype, "firstChild", {
    get() {
      return this.childNodes[0] || null;
    },
  });
  Node.prototype.getContext = function () {
    return {
      clearRect() {},
      beginPath() {},
      moveTo() {},
      lineTo() {},
      stroke() {},
      fillText() {},
      strokeStyle: "",
      lineWidth: 1,
      fillStyle: "",
      font: "",
    };
  };

  function createElement(tag) {
    const n = new Node();
    n.tagName = String(tag).toUpperCase();
    return n;
  }

  return {
    createElement,
    createTextNode(t) {
      const n = new Node();
      n.textContent = String(t);
      return n;
    },
  };
}

const documentStub = makeDomStub();
const sandbox = {
  window: {},
  global: {},
  console,
  document: documentStub,
};
sandbox.window.document = documentStub;
sandbox.global.document = documentStub;
vm.createContext(sandbox);
vm.runInContext(src, sandbox);
const S = sandbox.window.SpacetimeStats || sandbox.global.SpacetimeStats;
if (!S || !S.validateManifest || !S.renderStatisticalManifest) {
  console.error("SpacetimeStats missing validateManifest/renderStatisticalManifest");
  process.exit(1);
}
if (typeof S.drawOverlay !== "function") {
  console.error("SpacetimeStats.drawOverlay missing");
  process.exit(1);
}

function collectText(node, acc) {
  if (!node) return;
  if (node.textContent) acc.push(String(node.textContent));
  (node.childNodes || []).forEach((c) => collectText(c, acc));
}

const bad = S.validateManifest(null);
if (bad.ok) {
  console.error("null should fail");
  process.exit(1);
}

const wrong = S.validateManifest({
  format: "nope",
  experiment_class: "statistical_geometry_ensemble",
  diagnostics: {},
  chains: [],
});
if (wrong.ok) {
  console.error("wrong format should fail");
  process.exit(1);
}

const missingDiag = S.validateManifest({
  format: "spacetime-statistical-manifest/v1",
  experiment_class: "statistical_geometry_ensemble",
  chains: [],
});
if (missingDiag.ok) {
  console.error("missing diagnostics should fail");
  process.exit(1);
}

const hostileStatus = "<script>alert(1)</script>";
const hostileWarn = "<img onerror=alert(1)>";
const hostile = {
  format: "spacetime-statistical-manifest/v1",
  experiment_class: "statistical_geometry_ensemble",
  diagnostics: {
    status: hostileStatus,
    warnings: [hostileWarn, "ok-warning"],
    n_chains: 2,
    burn_in: 5,
    thin: 1,
    rhat: { rhat: 1.02, reliable: true, reason: "ok", bounded_at_one: false },
    per_chain: [
      {
        chain_id: 0,
        seed: 1,
        n_raw: 20,
        n_retained: 15,
        acceptance: {
          acceptance_rate: 0.4,
          attempted: 10,
          accepted: 4,
          rejected: 6,
          invalid: 1,
        },
        ess: { ess: 8.5, reliable: true },
        autocorr: {
          tau_int: 1.7,
          n_over_tau: 8.8,
          reliable: true,
          computable: true,
        },
      },
      {
        chain_id: 1,
        seed: 2,
        n_raw: 18,
        n_retained: 12,
        acceptance: {
          acceptance_rate: 0.5,
          attempted: 10,
          accepted: 5,
          rejected: 5,
          invalid: 0,
        },
        ess: { ess: null, reliable: false, reason: "low_information_relative_to_iact" },
        autocorr: {
          tau_int: 12.0,
          n_over_tau: 1.2,
          reliable: false,
          computable: true,
          reason: "low_information_relative_to_iact",
        },
      },
    ],
  },
  config: {
    primary_observable: "crossed_plaquette_fraction",
    master_seed: 0,
  },
  chains: [
    {
      chain_id: 0,
      seed: 1,
      retained_primary: [0.1, 0.2, 0.15, 0.3],
      raw_primary: [0.0, 0.1, 0.2, 0.15, 0.3],
    },
    {
      chain_id: 1,
      seed: 2,
      retained_primary: [0.4, 0.35, 0.5],
      raw_primary: [0.5, 0.4, 0.35, 0.5],
    },
  ],
};

if (!S.validateManifest(hostile).ok) {
  console.error("valid structure should pass validate");
  process.exit(1);
}

const root = documentStub.createElement("div");
try {
  S.renderStatisticalManifest(hostile, root);
} catch (e) {
  console.error("render threw on hostile manifest:", e);
  process.exit(1);
}
if (!root.childNodes.length) {
  console.error("render produced empty root");
  process.exit(1);
}
const texts = [];
collectText(root, texts);
const joined = texts.join(" ");
if (!joined.includes(hostileStatus)) {
  console.error("hostile status string should appear as textContent");
  process.exit(1);
}
if (!joined.includes(hostileWarn)) {
  console.error("hostile warning string should appear as textContent");
  process.exit(1);
}

const badRoot = documentStub.createElement("div");
S.renderStatisticalManifest({ format: "nope" }, badRoot);
const errTexts = [];
collectText(badRoot, errTexts);
if (!errTexts.join(" ").toLowerCase().includes("cannot render")) {
  console.error("malformed manifest should produce readable error");
  process.exit(1);
}

const messy = {
  format: "spacetime-statistical-manifest/v1",
  experiment_class: "statistical_geometry_ensemble",
  diagnostics: {
    status: "unreliable",
    warnings: null,
    per_chain: [null, "bad", { chain_id: 0, seed: 1 }],
    rhat: null,
  },
  chains: [null, { chain_id: 0, seed: 1, retained_primary: "not-array" }, {}],
};
const messyRoot = documentStub.createElement("div");
try {
  S.renderStatisticalManifest(messy, messyRoot);
} catch (e) {
  console.error("render threw on malformed per_chain/chains:", e);
  process.exit(1);
}

const sparse = {
  format: "spacetime-statistical-manifest/v1",
  experiment_class: "statistical_geometry_ensemble",
  diagnostics: {},
  chains: [],
};
const sparseRoot = documentStub.createElement("div");
try {
  S.renderStatisticalManifest(sparse, sparseRoot);
} catch (e) {
  console.error("render threw on sparse diagnostics:", e);
  process.exit(1);
}

const unequal = {
  format: "spacetime-statistical-manifest/v1",
  experiment_class: "statistical_geometry_ensemble",
  diagnostics: {
    status: "ok",
    warnings: [],
    n_chains: 2,
    burn_in: 0,
    thin: 1,
    rhat: { rhat: 0.99, reliable: true, bounded_at_one: false, reason: "ok" },
    per_chain: [],
  },
  config: { primary_observable: "crossed_plaquette_fraction", master_seed: 3 },
  chains: [
    { chain_id: 0, seed: 10, retained_primary: [0.1, 0.2], raw_primary: [0.0, 0.1, 0.2] },
    { chain_id: 1, seed: 11, retained_primary: [0.3, 0.25, 0.4, 0.35], raw_primary: [0.3] },
  ],
};
const uneqRoot = documentStub.createElement("div");
try {
  S.renderStatisticalManifest(unequal, uneqRoot);
} catch (e) {
  console.error("render threw on unequal chain lengths:", e);
  process.exit(1);
}
const uneqText = [];
collectText(uneqRoot, uneqText);
if (!uneqText.join(" ").includes("seed=10") || !uneqText.join(" ").includes("seed=11")) {
  console.error("overlay labels should identify chain seeds");
  process.exit(1);
}

console.log("stats_js_validate_ok");
