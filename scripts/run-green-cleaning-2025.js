#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('green-cleaning-2025').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run green-cleaning-2025 — ${message}\n`);
  process.exit(1);
});
