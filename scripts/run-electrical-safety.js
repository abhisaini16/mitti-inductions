#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('electrical-safety').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run electrical-safety — ${message}\n`);
  process.exit(1);
});
