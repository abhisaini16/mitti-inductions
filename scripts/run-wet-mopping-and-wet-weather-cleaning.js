#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('wet-mopping-and-wet-weather-cleaning').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run wet-mopping-and-wet-weather-cleaning — ${message}\n`);
  process.exit(1);
});
