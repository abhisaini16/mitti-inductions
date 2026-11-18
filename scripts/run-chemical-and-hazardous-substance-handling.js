#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('chemical-and-hazardous-substance-handling').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run chemical-and-hazardous-substance-handling — ${message}\n`);
  process.exit(1);
});
