#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('slip-trip-and-fall').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run slip-trip-and-fall — ${message}\n`);
  process.exit(1);
});
