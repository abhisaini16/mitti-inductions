#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('dental-syringe-disposal').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run dental-syringe-disposal — ${message}\n`);
  process.exit(1);
});
