'use strict';

const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const test = require('node:test');
const { auditLogins, cleanerResult } = require('../scripts/lib/audit');
const { parseJobArgs } = require('../commands/cloud/run-job');
const { main } = require('../scripts/mitti-cli');

const FAKE_PASSWORD = 'audit-fake-secret';

function writeLogins(entries) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'mitti-audit-'));
  const filePath = path.join(dir, 'logins.json');
  fs.writeFileSync(filePath, JSON.stringify(entries));
  return filePath;
}

test('cleaner summaries distinguish complete, outstanding, and login failure', () => {
  const complete = cleanerResult({
    name: 'ada',
    email: 'ada@example.com',
    courses: [{ slug: 'one', title: 'One', status: 'completed', client: 'Dimeo' }],
  });
  assert.strictEqual(complete.outcome, 'all-complete');
  const needs = cleanerResult({
    name: 'bea',
    email: 'bea@example.com',
    courses: [
      { slug: 'one', title: 'One', status: 'completed', client: 'Dimeo' },
      { slug: 'two', title: 'Two', status: 'in-progress', client: 'JLL' },
      { slug: 'three', title: 'Three', status: 'assigned', client: 'JLL' },
    ],
  });
  assert.strictEqual(needs.outcome, 'needs');
  assert.strictEqual(needs.needs, 2);
  const failed = cleanerResult({ name: 'cara', email: 'cara@example.com', error: 'bad credentials' });
  assert.strictEqual(failed.outcome, 'login-failed');
  assert.deepStrictEqual(failed.inductions, []);
});

test('audit logs each cleaner with a fresh lister call and hides passwords', async () => {
  const filePath = writeLogins([
    { name: 'ada', email: 'ada@example.com', password: FAKE_PASSWORD },
    { name: 'bea', email: 'bea@example.com', password: `${FAKE_PASSWORD}-2` },
  ]);
  const seen = [];
  const report = await auditLogins(filePath, {
    listCourses: async (credentials) => {
      seen.push(credentials.email);
      if (credentials.email.startsWith('bea')) {
        throw new Error(`rejected ${credentials.password}`);
      }
      return [{ slug: 'jll-induction', title: 'JLL INDUCTION', status: 'completed', client: 'JLL' }];
    },
    telegramConfig: () => null,
  });
  assert.deepStrictEqual(seen, ['ada@example.com', 'bea@example.com']);
  assert.strictEqual(report.ok, false);
  assert.match(report.summary, /1 all complete/);
  assert.match(report.summary, /1 login failed/);
  assert.match(report.text, /ada: all complete \(1\)/);
  assert.match(report.text, /bea: login failed/);
  assert.ok(!report.text.includes(FAKE_PASSWORD));
  assert.ok(!JSON.stringify(report.results).includes(FAKE_PASSWORD));
  assert.strictEqual(report.telegram.skipped, true);
});

test('audit stays successful when every login works and someone still needs an induction', async () => {
  const filePath = writeLogins([
    { name: 'ada', email: 'ada@example.com', password: FAKE_PASSWORD },
  ]);
  const report = await auditLogins(filePath, {
    listCourses: async () => [
      { slug: 'open', title: 'Open', status: 'available', client: 'Dimeo' },
    ],
    telegramConfig: () => null,
  });
  assert.strictEqual(report.ok, true);
  assert.match(report.text, /ada: needs 1 \(1 available\)/);
  assert.match(report.summary, /1 need work/);
});

test('telegram receives the summary only when both env values are present', async () => {
  const filePath = writeLogins([
    { name: 'ada', email: 'ada@example.com', password: FAKE_PASSWORD },
  ]);
  let posted = null;
  const report = await auditLogins(filePath, {
    listCourses: async () => [],
    telegramConfig: () => ({ token: 'bot-token-not-real', chatId: '100' }),
    sendTelegram: async (text, options) => {
      posted = { text, chatId: options.config.chatId };
      return { sent: true, skipped: false };
    },
  });
  assert.strictEqual(report.telegram.sent, true);
  assert.match(posted.text, /✅ mitti audit — 1 all complete/);
  assert.ok(!posted.text.includes(FAKE_PASSWORD));
  assert.ok(!posted.text.includes('bot-token-not-real'));
});

test('a telegram send failure fails the audit without echoing the bot token', async () => {
  const filePath = writeLogins([
    { name: 'ada', email: 'ada@example.com', password: FAKE_PASSWORD },
  ]);
  const report = await auditLogins(filePath, {
    listCourses: async () => [],
    telegramConfig: () => ({ token: 'bot-token-not-real', chatId: '100' }),
    sendTelegram: async () => {
      throw new Error('Telegram send failed with HTTP 401 for bot-token-not-real');
    },
  });
  assert.strictEqual(report.ok, false);
  assert.match(report.summary, /Telegram send failed/);
  assert.ok(!report.summary.includes('bot-token-not-real'));
  assert.ok(!JSON.stringify(report.telegram).includes('bot-token-not-real'));
});

test('audit without --logins exits 1', async () => {
  const code = await main(['audit', '--json']);
  assert.strictEqual(code, 1);
});

test('cloud run job accepts audit as a cli command', () => {
  const parsed = parseJobArgs(['audit', '--logins', 'tests/data/mitti-logins.example.json']);
  assert.strictEqual(parsed.type, 'cli');
  assert.deepStrictEqual(parsed.args, ['audit', '--logins', 'tests/data/mitti-logins.example.json']);
});
