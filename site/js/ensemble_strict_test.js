/** Node-runnable strict parse / validateConfig / lifecycle guard tests. */
"use strict";

global.SpacetimeCDT = {};
global.SpacetimeDiffusion = {};
require("./ensemble.js");

var E = global.SpacetimeEnsemble;
var failed = 0;

function assert(cond, msg) {
  if (!cond) {
    console.error("FAIL:", msg);
    failed++;
  }
}

function assertThrows(fn, msg) {
  try {
    fn();
    console.error("FAIL (no throw):", msg);
    failed++;
  } catch (e) {
    /* expected */
  }
}

// parseStrictInt
assert(E.parseStrictInt("x", "3") === 3, "parse 3");
assert(E.parseStrictInt("x", 4) === 4, "parse number 4");
assertThrows(function () {
  E.parseStrictInt("x", "3.5");
}, "reject fractional string");
assertThrows(function () {
  E.parseStrictInt("x", "3abc");
}, "reject trailing chars");
assertThrows(function () {
  E.parseStrictInt("x", "");
}, "reject empty");
assertThrows(function () {
  E.parseStrictInt("x", "NaN");
}, "reject NaN string");
assertThrows(function () {
  E.parseStrictInt("x", Infinity);
}, "reject Infinity");
assertThrows(function () {
  E.parseStrictInt("x", 3.2);
}, "reject float number");

// validateConfig boundaries
function baseCfg(over) {
  var c = {
    nSpatial: 4,
    nTime: 3,
    periodicTime: false,
    nGeometries: 2,
    masterSeed: 0,
    sigmaMax: 10,
    nStarts: 4,
  };
  for (var k in over) c[k] = over[k];
  return c;
}

assert(E.validateConfig(baseCfg({})).nSpatial === 4, "valid config");

// min/max accepted
assert(E.validateConfig(baseCfg({ nSpatial: 3 })).nSpatial === 3, "n_spatial min");
assert(E.validateConfig(baseCfg({ nSpatial: 64 })).nSpatial === 64, "n_spatial max");
assert(E.validateConfig(baseCfg({ nTime: 2 })).nTime === 2, "n_time min");
assert(E.validateConfig(baseCfg({ nTime: 64 })).nTime === 64, "n_time max");
assert(E.validateConfig(baseCfg({ nGeometries: 1 })).nGeometries === 1, "n_geometries min");
assert(E.validateConfig(baseCfg({ nGeometries: 500 })).nGeometries === 500, "n_geometries max");
assert(E.validateConfig(baseCfg({ sigmaMax: 2 })).sigmaMax === 2, "sigma_max min");
assert(E.validateConfig(baseCfg({ sigmaMax: 500 })).sigmaMax === 500, "sigma_max max");
assert(E.validateConfig(baseCfg({ nStarts: 1 })).nStarts === 1, "n_starts min");
assert(E.validateConfig(baseCfg({ nStarts: 256 })).nStarts === 256, "n_starts max");
assert(E.validateConfig(baseCfg({ masterSeed: 0 })).masterSeed === 0, "seed min");
assert(
  E.validateConfig(baseCfg({ masterSeed: 4294967295 })).masterSeed === 4294967295,
  "seed max"
);

// just outside rejected
assertThrows(function () {
  E.validateConfig(baseCfg({ nSpatial: 2 }));
}, "n_spatial below");
assertThrows(function () {
  E.validateConfig(baseCfg({ nSpatial: 65 }));
}, "n_spatial above");
assertThrows(function () {
  E.validateConfig(baseCfg({ nTime: 1 }));
}, "n_time below");
assertThrows(function () {
  E.validateConfig(baseCfg({ nGeometries: 0 }));
}, "n_geometries below");
assertThrows(function () {
  E.validateConfig(baseCfg({ nGeometries: 501 }));
}, "n_geometries above");
assertThrows(function () {
  E.validateConfig(baseCfg({ sigmaMax: 1 }));
}, "sigma_max below");
assertThrows(function () {
  E.validateConfig(baseCfg({ nStarts: 0 }));
}, "n_starts below");
assertThrows(function () {
  E.validateConfig(baseCfg({ masterSeed: -1 }));
}, "seed below");

assertThrows(function () {
  E.validateConfig(baseCfg({ nSpatial: "4.5" }));
}, "reject fractional n_spatial");
assertThrows(function () {
  E.validateConfig(baseCfg({ periodicTime: "false" }));
}, "reject string periodic_time");

// RNG vectors
var v0 = E.mulberry32Vector(0, 5);
assert(
  JSON.stringify(v0) === JSON.stringify(E.KNOWN_VECTORS.seed0),
  "mulberry32 seed0 vector"
);
var v42 = E.mulberry32Vector(42, 5);
assert(
  JSON.stringify(v42) === JSON.stringify(E.KNOWN_VECTORS.seed42),
  "mulberry32 seed42 vector"
);
assert(E.geometrySeed(0, 0) === 10007, "geometry seed 0,0");

// CSV empty guard
assertThrows(function () {
  E.csvP(null);
}, "csvP null");
assertThrows(function () {
  E.csvDs({});
}, "csvDs incomplete");

// Lifecycle: stale-run guard (mirrors app.js message filter)
function makeRunGate() {
  var activeRunId = null;
  var applied = [];
  return {
    start: function (id) {
      activeRunId = id;
    },
    cancel: function () {
      activeRunId = null; // hard terminate clears id
    },
    onMessage: function (msg) {
      if (msg.runId !== activeRunId) return false;
      applied.push(msg);
      return true;
    },
    applied: applied,
  };
}
var gate = makeRunGate();
gate.start("run-1");
assert(gate.onMessage({ runId: "run-1", type: "progress" }) === true, "accept active");
gate.cancel();
assert(gate.onMessage({ runId: "run-1", type: "result", data: "stale" }) === false, "reject after cancel");
gate.start("run-2");
assert(gate.onMessage({ runId: "run-1", type: "result" }) === false, "reject old run");
assert(gate.onMessage({ runId: "run-2", type: "result" }) === true, "accept new run");
assert(gate.applied.length === 2, "only non-stale applied");

if (failed) {
  console.error(failed + " failure(s)");
  process.exit(1);
}
console.log("ensemble_strict_test: ok");
