// Node smoke test for SpacetimeStats.validateManifest (no DOM required for validate)
import { readFileSync } from "fs";
import vm from "vm";

const src = readFileSync("site/js/stats.js", "utf8");
const sandbox = { window: {}, console };
vm.createContext(sandbox);
vm.runInContext(src, sandbox);
const S = sandbox.window.SpacetimeStats;
if (!S || !S.validateManifest) {
  console.error("SpacetimeStats missing");
  process.exit(1);
}
const bad = S.validateManifest(null);
if (bad.ok) {
  console.error("null should fail");
  process.exit(1);
}
const hostile = S.validateManifest({
  format: "spacetime-statistical-manifest/v1",
  experiment_class: "statistical_geometry_ensemble",
  diagnostics: { status: "<script>alert(1)</script>", warnings: ["x"] },
  chains: [],
});
if (!hostile.ok) {
  console.error("valid structure should pass validate");
  process.exit(1);
}
const wrong = S.validateManifest({ format: "nope", experiment_class: "statistical_geometry_ensemble", diagnostics: {}, chains: [] });
if (wrong.ok) {
  console.error("wrong format should fail");
  process.exit(1);
}
console.log("stats_js_validate_ok");
