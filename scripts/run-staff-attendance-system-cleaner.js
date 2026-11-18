#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('staff-attendance-system-cleaner').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run staff-attendance-system-cleaner — ${message}\n`);
  process.exit(1);
});
