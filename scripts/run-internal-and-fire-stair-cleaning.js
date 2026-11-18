#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('internal-and-fire-stair-cleaning').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run internal-and-fire-stair-cleaning — ${message}\n`);
  process.exit(1);
});
