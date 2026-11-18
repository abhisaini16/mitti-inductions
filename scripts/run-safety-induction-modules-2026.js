#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('safety-induction-modules-2026').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run safety-induction-modules-2026 — ${message}\n`);
  process.exit(1);
});
