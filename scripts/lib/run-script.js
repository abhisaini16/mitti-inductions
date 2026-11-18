'use strict';

const { main } = require('../mitti-cli');

async function runScript(slug) {
  const code = await main(['run', slug, ...process.argv.slice(2)]);
  process.exit(code);
}

module.exports = { runScript };
