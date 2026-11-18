#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('spill-response').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run spill-response — ${message}\n`);
  process.exit(1);
});
