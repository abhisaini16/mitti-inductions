#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('dimeo-induction-for-service-partners').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run dimeo-induction-for-service-partners — ${message}\n`);
  process.exit(1);
});
