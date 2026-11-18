#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('external-areas-with-air-blower-manual-equipment').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run external-areas-with-air-blower-manual-equipment — ${message}\n`);
  process.exit(1);
});
