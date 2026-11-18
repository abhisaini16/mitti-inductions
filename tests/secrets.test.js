'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const test = require('node:test');

const ROOT = path.join(__dirname, '..');
const SKIP = new Set(['node_modules', '.git', 'test-results', 'playwright-report']);

function filesUnder(dir, found = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (SKIP.has(entry.name)) continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) filesUnder(full, found);
    else if (entry.isFile()) found.push(full);
  }
  return found;
}

test('the repo has no real password assignment or unexpected password field', () => {
  const offenders = [];
  for (const file of filesUnder(ROOT)) {
    const text = fs.readFileSync(file, 'utf8');
    const assignments = text.match(/(^|\n)\s*(export\s+)?MITTI_PASSWORD\s*=\s*\S+/g) || [];
    for (const match of assignments) {
      if (!/example|secret-manager|replace-with|process\.env/i.test(match)) {
        offenders.push(`${file} assigns MITTI_PASSWORD`);
      }
    }
    const passwords = text.match(/"password"\s*:\s*"([^"]*)"/g) || [];
    for (const match of passwords) {
      if (!match.includes('replace-with-secret-manager-value')) offenders.push(`${file} has ${match}`);
    }
  }
  assert.deepStrictEqual(offenders, []);
});

test('example logins are fake', () => {
  const example = JSON.parse(fs.readFileSync(path.join(ROOT, 'tests', 'data', 'mitti-logins.example.json'), 'utf8'));
  assert.strictEqual(example[0].email, 'cleaner@example.com');
  assert.strictEqual(example[0].password, 'replace-with-secret-manager-value');
});
