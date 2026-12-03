'use strict';

const test = require('node:test');
const assert = require('node:assert');
const { buildAndPushPlan, okNames, isApiUnavailable, planArgs, planUrl } = require('../scripts/lib/runplan');

const TOKEN = 'push-token-fake-123';
const env = { MITTI_PUSH_URL: 'https://portal.example/api/compliance/snapshot/mitti', MITTI_PUSH_TOKEN: TOKEN };
const report = { results: [
  { name: 'Ok One', email: 'a@x', outcome: 'needs' },
  { name: 'Bad Two', email: 'b@x', outcome: 'login-failed' },
  { name: 'Ok Three', email: 'c@x', outcome: 'all-complete' },
] };
const plan = { source: 'mitti-plan', cleaners: [{ name: 'Ok One', ok: true }, { name: 'Ok Three', ok: true }], flows: {} };

test('run plan reads only logins that worked, spaced, as a simulation with no live mode', () => {
  assert.deepStrictEqual(okNames(report), ['Ok One', 'Ok Three']);
  const args = planArgs('/secrets/mitti-logins', okNames(report), {});
  assert.deepStrictEqual(args.slice(args.indexOf('run')), ['run', '--all', '--format', 'portal', '--only', 'Ok One,Ok Three', '--space', '3']);
  for (const a of args) assert.doesNotMatch(a, /submit|live|answer|complete/i);
});

test('plan url targets the mitti-plan snapshot', () => {
  assert.strictEqual(planUrl(env), 'https://portal.example/api/compliance/snapshot/mitti-plan');
});

test('plan is PUT with the push token, which never appears in results', async () => {
  const calls = [];
  const fetchImpl = async (url, init) => { calls.push({ url, init }); return { ok: false, status: 500, text: async () => `boom ${TOKEN}` }; };
  const run = async (args) => ({ code: 0, out: JSON.stringify(plan), err: '' });
  const r = await buildAndPushPlan(report, '/secrets/mitti-logins', { fetchImpl, env, run });
  assert.strictEqual(calls.length, 1);
  assert.strictEqual(calls[0].init.method, 'PUT');
  assert.strictEqual(calls[0].url, 'https://portal.example/api/compliance/snapshot/mitti-plan');
  assert.strictEqual(r.ok, false);
  assert.ok(!JSON.stringify(r).includes(TOKEN));
});

test('plan can be disabled and bad output is reported, not thrown', async () => {
  assert.deepStrictEqual(await buildAndPushPlan(report, 'f', { env: { ...env, MITTI_RUNPLAN: '0' } }), { ok: true, skipped: true });
  const r = await buildAndPushPlan(report, 'f', { env, run: async () => ({ code: 0, out: 'nope', err: '' }), fetchImpl: async () => { throw new Error('should not push'); } });
  assert.strictEqual(r.ok, false);
  const r2 = await buildAndPushPlan(report, 'f', { env, run: async () => ({ code: 2, out: '', err: 'Traceback\nAuthError: x' }) });
  assert.match(r2.error, /exited 2/);
});

test('a one-account re-check marks the plan partial so the portal merges it', async () => {
  let body = null;
  const fetchImpl = async (url, init) => { body = JSON.parse(init.body); return { ok: true, status: 200, text: async () => '{}' }; };
  const run = async () => ({ code: 0, out: JSON.stringify(plan), err: '' });
  const r = await buildAndPushPlan({ results: [{ name: 'Ok One', outcome: 'needs' }] }, 'f', { fetchImpl, env, run, partial: true });
  assert.strictEqual(r.ok, true);
  assert.strictEqual(body.partial, true);
});

test('a plan with no courses for a login the audit saw courses on is flagged (API opened another organisation)', async () => {
  let body = null;
  const fetchImpl = async (url, init) => { body = JSON.parse(init.body); return { ok: true, status: 200, text: async () => '{}' }; };
  const rep = { results: [{ name: 'B', email: 'b@x', outcome: 'needs', inductions: [{ title: 'Dimeo Induction' }, { title: 'Staff Attendance' }] }] };
  const run = async () => ({ code: 0, out: JSON.stringify({ source: 'mitti-plan', cleaners: [{ name: 'B', email: 'b@x', ok: true, courses: [] }], flows: {} }), err: '' });
  const r = await buildAndPushPlan(rep, 'f', { fetchImpl, env, run });
  assert.strictEqual(r.otherOrg, 1);
  assert.strictEqual(body.cleaners[0].apiOrgMismatch, true);
});

test('a SafetyCulture eligible-subscription error is not a login failure; portal uses the audit courses', async () => {
  assert.strictEqual(isApiUnavailable('Login failed for Gloria Gallard: Access to the SafetyCulture API requires an eligible subscription'), true);
  assert.strictEqual(isApiUnavailable('Username and password did not authenticate.'), false);
  let body = null;
  const fetchImpl = async (url, init) => { body = JSON.parse(init.body); return { ok: true, status: 200, text: async () => '{}' }; };
  const rep = { results: [{ name: 'Gloria', email: 'g@x', outcome: 'needs', inductions: [{ title: 'Dimeo Induction for Service Partners' }] }] };
  const run = async () => ({ code: 0, out: JSON.stringify({ source: 'mitti-plan', cleaners: [{ name: 'Gloria', email: 'g@x', ok: false, error: 'Login failed for Gloria: Access to the SafetyCulture API requires an eligible subscription' }], flows: {} }), err: '' });
  const r = await buildAndPushPlan(rep, 'f', { fetchImpl, env, run });
  assert.strictEqual(r.ok, true);
  assert.strictEqual(body.cleaners[0].ok, true);
  assert.strictEqual(body.cleaners[0].apiUnavailable, true);
  assert.strictEqual(body.cleaners[0].error, null);
  assert.strictEqual(body.cleaners[0].apiOrgMismatch, true);
});
