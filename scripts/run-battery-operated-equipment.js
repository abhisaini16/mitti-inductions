#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('battery-operated-equipment').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run battery-operated-equipment — ${message}\n`);
  process.exit(1);
});
