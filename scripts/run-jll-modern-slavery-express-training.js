#!/usr/bin/env node
'use strict';

const { runScript } = require('./lib/run-script');

runScript('jll-modern-slavery-express-training').catch((error) => {
  const message = error && error.message ? error.message : String(error);
  process.stdout.write(`❌ mitti run jll-modern-slavery-express-training — ${message}\n`);
  process.exit(1);
});
