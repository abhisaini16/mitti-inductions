#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('code-of-conduct-2026').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run code-of-conduct-2026 — ${message}\n`);
  process.exit(1);
});
