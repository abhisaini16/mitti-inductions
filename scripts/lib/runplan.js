'use strict';

// After the audit: build the "what's left" run plan per cleaner with the Python harness
// (`mitti run --format portal`, a GET-only simulation — nothing is started, answered or
// completed) and PUT it to the Master Portal as the `mitti-plan` snapshot.
// Only logins that worked in this audit are read, one at a time, spaced out.

const { spawn } = require('child_process');
const path = require('path');

const HARNESS = path.join(__dirname, '..', '..', 'agent-harness');

function planArgs(loginsFile, names, env = process.env) {
  return [
    '-m', 'cli_anything.mitti', '--logins', loginsFile, '--json',
    'run', '--all', '--format', 'portal',
    '--only', names.join(','),
    '--space', String(env.MITTI_RUNPLAN_SPACE || '3'),
  ];
}

function okNames(report) {
  return (report.results || []).filter((r) => r.outcome !== 'login-failed').map((r) => r.name);
}

function isApiUnavailable(error) {
  const t = String(error || '').toLowerCase();
  return t.includes('eligible subscription') || t.includes('requires an eligible subscription')
    || /\bapi\b.*\b(not (?:available|enabled|eligible)|no access|access (?:is )?denied)/.test(t);
}

/** Do not record a SafetyCulture "no API subscription" error as a login failure. */
function recoverApiUnavailable(plan) {
  if (!plan || !Array.isArray(plan.cleaners)) return plan;
  for (const c of plan.cleaners) {
    if (!c.ok && isApiUnavailable(c.error)) {
      c.ok = true;
      c.apiUnavailable = true;
      c.error = null;
      if (!Array.isArray(c.courses)) c.courses = [];
    }
  }
  return plan;
}

function runPython(args, env = process.env, timeoutMs = 25 * 60 * 1000) {
  return new Promise((resolve) => {
    const python = env.MITTI_PYTHON || 'python3';
    const child = spawn(python, args, {
      env: { ...env, PYTHONPATH: [HARNESS, env.PYTHONPATH].filter(Boolean).join(path.delimiter), MITTI_PUSH_TOKEN: '' },
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    let out = '';
    let err = '';
    const timer = setTimeout(() => child.kill('SIGTERM'), timeoutMs);
    child.stdout.on('data', (d) => { out += d; });
    child.stderr.on('data', (d) => { err += d; });
    child.on('error', (e) => { clearTimeout(timer); resolve({ code: -1, out, err: String(e.message || e) }); });
    child.on('close', (code) => { clearTimeout(timer); resolve({ code, out, err }); });
  });
}

function planUrl(env = process.env) {
  if (env.MITTI_PLAN_PUSH_URL) return env.MITTI_PLAN_PUSH_URL;
  const base = env.MITTI_PUSH_URL || '';
  return base ? base.replace(/\/snapshot\/mitti\/?$/, '/snapshot/mitti-plan') : '';
}

async function pushPlan(plan, fetchImpl, env = process.env) {
  const url = planUrl(env);
  const token = env.MITTI_PUSH_TOKEN;
  if (!url || !token) return { ok: false, error: 'MITTI_PUSH_URL and MITTI_PUSH_TOKEN must be set' };
  const hide = (s) => String(s).split(token).join('***');
  try {
    const res = await fetchImpl(url, {
      method: 'PUT',
      headers: { authorization: `Bearer ${token}`, 'content-type': 'application/json', 'user-agent': 'mitti-audit-job' },
      body: JSON.stringify(plan),
    });
    const text = await res.text();
    if (!res.ok) return { ok: false, status: res.status, error: hide(`HTTP ${res.status}: ${text.slice(0, 200)}`) };
    return { ok: true, status: res.status };
  } catch (error) {
    return { ok: false, error: hide(error && error.message ? error.message : error) };
  }
}

// Returns { ok, cleaners, push?, error? }. Never throws; never echoes the token.
async function buildAndPushPlan(report, loginsFile, { fetchImpl = globalThis.fetch, env = process.env, run = runPython, partial = false } = {}) {
  if (env.MITTI_RUNPLAN === '0') return { ok: true, skipped: true };
  const names = okNames(report);
  if (!names.length) return { ok: true, skipped: true, cleaners: 0 };
  const res = await run(planArgs(loginsFile, names, env), env);
  if (res.code !== 0) return { ok: false, error: `run plan exited ${res.code}: ${(res.err || '').trim().split('\n').slice(-1)[0] || ''}`.slice(0, 300) };
  let plan;
  try {
    plan = JSON.parse(res.out);
  } catch {
    return { ok: false, error: 'run plan output was not JSON' };
  }
  if (!plan || plan.source !== 'mitti-plan' || !Array.isArray(plan.cleaners)) return { ok: false, error: 'run plan had an unexpected shape' };
  recoverApiUnavailable(plan);
  if (partial) plan.partial = true;
  // A login can belong to several Mitti organisations; the API token opens its default one (e.g. "<name>'s Team"),
  // which can have no courses even though the browser audit (Mitti's Learn page) lists them. Flag these so the portal
  // takes course status from the audit instead of reporting "all done".
  const auditCourses = new Map((report.results || []).map((r) => [String(r.email || '').toLowerCase(), (r.inductions || r.courses || []).length]));
  const otherOrg = [];
  for (const c of plan.cleaners) {
    if (c.ok && !(c.courses || []).length && (auditCourses.get(String(c.email || '').toLowerCase()) || 0) > 0) {
      c.apiOrgMismatch = true;
      otherOrg.push(c.name);
    }
  }
  const push = await pushPlan(plan, fetchImpl, env);
  return { ok: push.ok, cleaners: plan.cleaners.length, read: plan.cleaners.filter((c) => c.ok).length, otherOrg: otherOrg.length, push };
}

module.exports = { buildAndPushPlan, okNames, isApiUnavailable, recoverApiUnavailable, planArgs, planUrl, pushPlan };
