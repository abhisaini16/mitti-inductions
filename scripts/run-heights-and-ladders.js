#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('heights-and-ladders').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run heights-and-ladders — ${message}\n`);
  process.exit(1);
});
