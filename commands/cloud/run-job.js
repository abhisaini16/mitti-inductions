#!/usr/bin/env node
'use strict';

const { spawnSync } = require('child_process');
const fs = require('fs');
const path = require('path');

const repoRoot = path.join(__dirname, '..', '..');
const cliPath = path.join(repoRoot, 'scripts', 'mitti-cli.js');

function parseJobArgs(argv) {
  if (!argv.length) {
    return {
      error: 'Cloud Run Job needs a command or script. Example: list, audit --logins <file.json>, run <induction>, or scripts/run-<slug>.js',
    };
  }
  const [first, ...rest] = argv;
  if (first.endsWith('.js')) return { type: 'script', script: first, args: rest };
  if (first.startsWith('run-')) return { type: 'script', script: path.join('scripts', `${first}.js`), args: rest };
  return { type: 'cli', args: argv };
}

function resolveScript(spec) {
  const candidates = [
    path.resolve(process.cwd(), spec),
    path.resolve(repoRoot, spec),
    path.resolve(repoRoot, 'scripts', spec),
  ];
  return candidates.find((candidate) => fs.existsSync(candidate)) || null;
}

function run() {
  const parsed = parseJobArgs(process.argv.slice(2));
  if (parsed.error) {
    process.stdout.write(`❌ mitti job — ${parsed.error}\n`);
    process.exit(1);
  }
  if (parsed.type === 'cli') {
    const child = spawnSync(process.execPath, [cliPath, ...parsed.args], { stdio: 'inherit' });
    process.exit(child.status == null ? 1 : child.status);
  }
  const scriptPath = resolveScript(parsed.script);
  if (!scriptPath) {
    process.stdout.write(`❌ mitti job — script not found: ${parsed.script}\n`);
    process.exit(1);
  }
  const child = spawnSync(process.execPath, [scriptPath, ...parsed.args], { stdio: 'inherit' });
  process.exit(child.status == null ? 1 : child.status);
}

if (require.main === module) run();

module.exports = { parseJobArgs, resolveScript };
