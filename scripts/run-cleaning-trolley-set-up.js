#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('cleaning-trolley-set-up').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run cleaning-trolley-set-up — ${message}\n`);
  process.exit(1);
});
