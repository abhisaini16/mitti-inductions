#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('office-and-tenant').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run office-and-tenant — ${message}\n`);
  process.exit(1);
});
