'use strict';

const assert = require('assert');
const { spawnSync } = require('child_process');
const path = require('path');
const test = require('node:test');
const { main } = require('../scripts/mitti-cli');

const cli = path.join(__dirname, '..', 'scripts', 'mitti-cli.js');

function runCli(args, env = {}) {
  return spawnSync(process.execPath, [cli, ...args], {
    encoding: 'utf8',
    env: { ...process.env, MITTI_EMAIL: '', MITTI_PASSWORD: '', MITTI_LOGINS_FILE: '', MITTI_LOGIN: '', ...env },
  });
}

test('help exits 0 and names the commands', () => {
  const result = runCli(['--help']);
  assert.strictEqual(result.status, 0);
  assert.match(result.stdout, /mitti show/);
  assert.match(result.stdout, /mitti run/);
  assert.match(result.stdout, /mitti audit --logins/);
});

test('login without credentials exits 1 and does not print a password', async () => {
  const previous = {
    email: process.env.MITTI_EMAIL,
    password: process.env.MITTI_PASSWORD,
    file: process.env.MITTI_LOGINS_FILE,
  };
  delete process.env.MITTI_EMAIL;
  delete process.env.MITTI_PASSWORD;
  delete process.env.MITTI_LOGINS_FILE;
  try {
    const code = await main(['login']);
    assert.strictEqual(code, 1);
  } finally {
    if (previous.email == null) delete process.env.MITTI_EMAIL;
    else process.env.MITTI_EMAIL = previous.email;
    if (previous.password == null) delete process.env.MITTI_PASSWORD;
    else process.env.MITTI_PASSWORD = previous.password;
    if (previous.file == null) delete process.env.MITTI_LOGINS_FILE;
    else process.env.MITTI_LOGINS_FILE = previous.file;
  }
  const result = runCli(['login', '--json']);
  assert.strictEqual(result.status, 1);
  const body = JSON.parse(result.stdout);
  assert.strictEqual(body.ok, false);
  assert.match(body.summary, /^❌ mitti login/);
  assert.ok(!JSON.stringify(body).includes('replace-with-secret-manager-value'));
});

test('json list failure is a single document', () => {
  const result = runCli(['list', '--json']);
  assert.strictEqual(result.status, 1);
  const body = JSON.parse(result.stdout);
  assert.strictEqual(body.ok, false);
});
