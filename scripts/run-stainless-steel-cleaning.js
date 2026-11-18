#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('stainless-steel-cleaning').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run stainless-steel-cleaning — ${message}\n`);
  process.exit(1);
});
