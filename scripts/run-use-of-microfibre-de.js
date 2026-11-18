#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('use-of-microfibre-de').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run use-of-microfibre-de — ${message}\n`);
  process.exit(1);
});
