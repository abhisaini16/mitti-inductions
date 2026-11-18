#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('maintenance-reporting-practices').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run maintenance-reporting-practices — ${message}\n`);
  process.exit(1);
});
