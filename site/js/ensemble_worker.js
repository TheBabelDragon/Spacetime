/**
 * Ensemble Web Worker — isolated from DOM.
 * Loads classic IIFE modules via importScripts (same origin as Observatory).
 */
/* global importScripts, SpacetimeCDT, SpacetimeDiffusion, SpacetimeEnsemble */
"use strict";

importScripts("cdt.js", "diffusion.js", "ensemble.js");

var activeRunId = null;
var cancelRequested = false;

self.onmessage = function (ev) {
  var msg = ev.data || {};
  if (msg.type === "cancel") {
    if (activeRunId === msg.runId) cancelRequested = true;
    return;
  }
  if (msg.type !== "run") return;

  var runId = msg.runId;
  activeRunId = runId;
  cancelRequested = false;

  try {
    var cfg = msg.config;
    var result = SpacetimeEnsemble.runEnsemble(
      cfg,
      function (i, n) {
        self.postMessage({ type: "progress", runId: runId, current: i, total: n });
      },
      function () {
        return cancelRequested;
      }
    );
    if (cancelRequested) {
      self.postMessage({ type: "cancelled", runId: runId });
    } else {
      self.postMessage({ type: "result", runId: runId, result: result });
    }
  } catch (e) {
    var message = e && e.message ? e.message : String(e);
    if (message === "cancelled" || cancelRequested) {
      self.postMessage({ type: "cancelled", runId: runId });
    } else {
      self.postMessage({ type: "error", runId: runId, message: message });
    }
  } finally {
    if (activeRunId === runId) {
      activeRunId = null;
      cancelRequested = false;
    }
  }
};
