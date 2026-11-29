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

test('audit pauses between logins with jitter, not before the first', async () => {
  const filePath = writeLogins([
    { name: 'ada', email: 'ada@example.com', password: FAKE_PASSWORD },
    { name: 'bea', email: 'bea@example.com', password: FAKE_PASSWORD },
    { name: 'cara', email: 'cara@example.com', password: FAKE_PASSWORD },
  ]);
  const pauses = [];
  await auditLogins(filePath, {
    listCourses: async () => [],
    telegramConfig: () => null,
    delayMs: 5000,
    jitterMs: 2000,
    random: () => 0.5,
    sleep: async (ms) => { pauses.push(ms); },
  });
  assert.deepStrictEqual(pauses, [6000, 6000]);
});

test('audit delay defaults to about 5 seconds and is configurable', () => {
  const { resolveDelay } = require('../scripts/lib/audit');
  assert.deepStrictEqual(resolveDelay({}, {}), { delayMs: 5000, jitterMs: 2000 });
  assert.deepStrictEqual(resolveDelay({}, { MITTI_AUDIT_DELAY: '8', MITTI_AUDIT_JITTER: '0' }), { delayMs: 8000, jitterMs: 0 });
  assert.deepStrictEqual(resolveDelay({ delay: '1.5', jitter: '1' }, { MITTI_AUDIT_DELAY: '8' }), { delayMs: 1500, jitterMs: 1000 });
  assert.deepStrictEqual(resolveDelay({ delay: 'x' }, {}), { delayMs: 5000, jitterMs: 2000 });
});

test('audit --login-name keeps only the named cleaners', async () => {
  const filePath = writeLogins([
    { name: 'ada', email: 'ada@example.com', password: FAKE_PASSWORD },
    { name: 'Bea Two', email: 'bea@example.com', password: FAKE_PASSWORD },
    { name: 'cara', email: 'cara@example.com', password: FAKE_PASSWORD },
  ]);
  const seen = [];
  await auditLogins(filePath, {
    only: 'bea two, cara',
    listCourses: async (credentials) => { seen.push(credentials.name); return []; },
    telegramConfig: () => null,
  });
  assert.deepStrictEqual(seen, ['Bea Two', 'cara']);
  await assert.rejects(auditLogins(filePath, { only: 'nobody', listCourses: async () => [], telegramConfig: () => null }), /No login named nobody/);
});

test('audit keeps Mitti due/completed dates and progress per course', () => {
  const r = cleanerResult({
    name: 'dee',
    email: 'dee@example.com',
    courses: [
      { slug: 'a', title: 'A', status: 'completed', client: 'JLL', completedDate: '2026-11-01T00:00:00Z', percentageCompleted: 100, certificateExpiresAt: '2027-11-01T00:00:00Z' },
      { slug: 'b', title: 'B', status: 'assigned', client: 'Dimeo', dueAt: '2026-12-01T00:00:00Z', percentageCompleted: 0, overdueFlag: true },
    ],
  });
  assert.deepStrictEqual(r.inductions[0], { slug: 'a', title: 'A', status: 'completed', client: 'JLL', completedAt: '2026-11-01T00:00:00Z', expiresAt: '2027-11-01T00:00:00Z', percent: 100 });
  assert.deepStrictEqual(r.inductions[1], { slug: 'b', title: 'B', status: 'assigned', client: 'Dimeo', dueAt: '2026-12-01T00:00:00Z', percent: 0, overdue: true });
});

test('audit with notify:false never calls Telegram even when configured', async () => {
  const filePath = writeLogins([{ name: 'ada', email: 'ada@example.com', password: FAKE_PASSWORD }]);
  let sent = 0;
  const report = await auditLogins(filePath, {
    notify: false,
    listCourses: async () => [],
    telegramConfig: () => ({ token: 't', chatId: 'c' }),
    sendTelegram: async () => { sent += 1; },
  });
  assert.strictEqual(sent, 0);
  assert.deepStrictEqual(report.telegram, { sent: false, skipped: true, disabled: true });
});

test('run-job skips Telegram with --no-notify or MITTI_NOTIFY=0', () => {
  const { telegramTarget } = require('../commands/cloud/run-job');
  const env = { TELEGRAM_BOT_TOKEN: 't', TELEGRAM_CHAT_ID: 'c' };
  assert.ok(telegramTarget(env, ['audit']));
  assert.strictEqual(telegramTarget(env, ['audit', '--no-notify']), null);
  assert.strictEqual(telegramTarget({ ...env, MITTI_NOTIFY: '0' }, ['audit']), null);
});

test('--push PUTs results to the portal with the bearer token and never leaks it', async () => {
  const { pushResults, parseArgs } = require('../scripts/mitti-cli');
  assert.strictEqual(parseArgs(['audit', '--no-notify', '--push']).options.notify, false);
  assert.strictEqual(parseArgs(['audit', '--push']).options.push, true);
  const calls = [];
  const env = { MITTI_PUSH_URL: 'https://portal.test/api/compliance/snapshot/mitti', MITTI_PUSH_TOKEN: 'push-secret-123' };
  const ok = await pushResults({ ok: true, summary: 's', results: [{ name: 'a' }] }, async (url, init) => { calls.push({ url, init }); return new Response('{}', { status: 200 }); }, env);
  assert.deepStrictEqual(ok, { ok: true, status: 200 });
  assert.strictEqual(calls[0].init.method, 'PUT');
  assert.strictEqual(calls[0].init.headers.authorization, 'Bearer push-secret-123');
  assert.strictEqual(JSON.parse(calls[0].init.body).results.length, 1);
  const bad = await pushResults({ ok: true, summary: 's', results: [] }, async () => new Response('token push-secret-123 rejected', { status: 401 }), env);
  assert.strictEqual(bad.ok, false);
  assert.ok(!bad.error.includes('push-secret-123'));
  assert.strictEqual((await pushResults({ results: [] }, async () => null, {})).ok, false);
});
