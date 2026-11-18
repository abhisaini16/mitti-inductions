#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('bathroom-and-shower-cleaning').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run bathroom-and-shower-cleaning — ${message}\n`);
  process.exit(1);
});
