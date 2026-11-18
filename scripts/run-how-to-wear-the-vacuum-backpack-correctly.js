#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('how-to-wear-the-vacuum-backpack-correctly').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run how-to-wear-the-vacuum-backpack-correctly — ${message}\n`);
  process.exit(1);
});
