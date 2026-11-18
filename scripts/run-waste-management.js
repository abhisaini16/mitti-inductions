#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('waste-management').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run waste-management — ${message}\n`);
  process.exit(1);
});
