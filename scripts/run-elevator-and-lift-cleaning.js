#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('elevator-and-lift-cleaning').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run elevator-and-lift-cleaning — ${message}\n`);
  process.exit(1);
});
