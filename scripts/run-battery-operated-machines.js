#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('battery-operated-machines').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run battery-operated-machines — ${message}\n`);
  process.exit(1);
});
