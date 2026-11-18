'use strict';

const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const test = require('node:test');
const { loadCredentials, selectLogin } = require('../scripts/lib/credentials');

test('selects the only login in a file', () => {
  const entries = [{ name: 'ada', email: 'ada@example.com', password: 'secret-value' }];
  assert.strictEqual(selectLogin(entries, null).name, 'ada');
});

test('selects a named login and hides nothing in the thrown names', () => {
  const entries = [
    { name: 'ada', email: 'ada@example.com', password: 'one' },
    { name: 'bea', email: 'bea@example.com', password: 'two' },
  ];
  assert.strictEqual(selectLogin(entries, 'bea').email, 'bea@example.com');
  assert.throws(() => selectLogin(entries, null), /MITTI_LOGIN/);
});

test('loads a logins file without printing the password', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'mitti-logins-'));
  const filePath = path.join(dir, 'logins.json');
  fs.writeFileSync(filePath, JSON.stringify([
    { name: 'night', email: 'night@example.com', password: 'not-the-real-password' },
  ]));
  const previous = {
    email: process.env.MITTI_EMAIL,
    password: process.env.MITTI_PASSWORD,
    login: process.env.MITTI_LOGIN,
  };
  delete process.env.MITTI_EMAIL;
  delete process.env.MITTI_PASSWORD;
  delete process.env.MITTI_LOGIN;
  try {
    const loaded = loadCredentials({ loginsFile: filePath });
    assert.strictEqual(loaded.email, 'night@example.com');
    assert.strictEqual(loaded.source, 'file');
    assert.ok(!JSON.stringify({ name: loaded.name, email: loaded.email, source: loaded.source }).includes('not-the-real-password'));
  } finally {
    restoreEnv(previous);
  }
});

function restoreEnv(previous) {
  if (previous.email == null) delete process.env.MITTI_EMAIL;
  else process.env.MITTI_EMAIL = previous.email;
  if (previous.password == null) delete process.env.MITTI_PASSWORD;
  else process.env.MITTI_PASSWORD = previous.password;
  if (previous.login == null) delete process.env.MITTI_LOGIN;
  else process.env.MITTI_LOGIN = previous.login;
}

test('an explicit logins file overrides env credentials', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'mitti-logins-'));
  const filePath = path.join(dir, 'logins.json');
  fs.writeFileSync(filePath, JSON.stringify([
    { name: 'ada', email: 'ada@example.com', password: 'one' },
    { name: 'bea', email: 'bea@example.com', password: 'two' },
  ]));
  const previousEmail = process.env.MITTI_EMAIL;
  const previousPassword = process.env.MITTI_PASSWORD;
  process.env.MITTI_EMAIL = 'env@example.com';
  process.env.MITTI_PASSWORD = 'env-secret';
  try {
    assert.throws(() => loadCredentials({ loginsFile: '/does/not/matter.json' }), /not found/);
    const loaded = loadCredentials({ loginsFile: filePath, login: 'bea' });
    assert.strictEqual(loaded.source, 'file');
    assert.strictEqual(loaded.email, 'bea@example.com');
    assert.ok(!JSON.stringify({ name: loaded.name, email: loaded.email }).includes('two'));
  } finally {
    if (previousEmail == null) delete process.env.MITTI_EMAIL;
    else process.env.MITTI_EMAIL = previousEmail;
    if (previousPassword == null) delete process.env.MITTI_PASSWORD;
    else process.env.MITTI_PASSWORD = previousPassword;
  }
});
