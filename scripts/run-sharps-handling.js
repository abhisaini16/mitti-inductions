#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('sharps-handling').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run sharps-handling — ${message}\n`);
  process.exit(1);
});
