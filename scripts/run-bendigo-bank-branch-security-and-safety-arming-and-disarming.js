#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('bendigo-bank-branch-security-and-safety-arming-and-disarming').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run bendigo-bank-branch-security-and-safety-arming-and-disarming — ${message}\n`);
  process.exit(1);
});
