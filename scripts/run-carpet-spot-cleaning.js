#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('carpet-spot-cleaning').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run carpet-spot-cleaning — ${message}\n`);
  process.exit(1);
});
