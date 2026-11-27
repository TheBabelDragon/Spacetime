/** Node-runnable strict parse / validateConfig tests (no DOM). */
"use strict";

// Load ensemble module in isolation (no CDT needed for validateConfig)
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

// validateConfig
var ok = E.validateConfig({
  nSpatial: 4,
  nTime: 3,
  periodicTime: false,
  nGeometries: 2,
  masterSeed: 0,
  sigmaMax: 10,
  nStarts: 4,
});
assert(ok.nSpatial === 4, "valid config");

assertThrows(function () {
  E.validateConfig({
    nSpatial: "4.5",
    nTime: 3,
    periodicTime: false,
    nGeometries: 1,
    masterSeed: 0,
    sigmaMax: 10,
    nStarts: 1,
  });
}, "reject fractional n_spatial");

assertThrows(function () {
  E.validateConfig({
    nSpatial: 4,
    nTime: 3,
    periodicTime: "false",
    nGeometries: 1,
    masterSeed: 0,
    sigmaMax: 10,
    nStarts: 1,
  });
}, "reject string periodic_time");

assertThrows(function () {
  E.validateConfig({
    nSpatial: 100,
    nTime: 3,
    periodicTime: false,
    nGeometries: 1,
    masterSeed: 0,
    sigmaMax: 10,
    nStarts: 1,
  });
}, "reject out of range n_spatial");

// CSV empty guard
assertThrows(function () {
  E.csvP(null);
}, "csvP null");
assertThrows(function () {
  E.csvDs({});
}, "csvDs incomplete");

if (failed) {
  console.error(failed + " failure(s)");
  process.exit(1);
}
console.log("ensemble_strict_test: ok");
