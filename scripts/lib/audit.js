'use strict';

const { readLoginFile } = require('./credentials');
const { redact } = require('./session');
const { sendTelegram, telegramConfig } = require('./telegram');
const { summaryLine } = require('./summary');

function cleanerResult({ name, email, courses, error }) {
  if (error) {
    return {
      name,
      email,
      outcome: 'login-failed',
      needs: 0,
      error,
      inductions: [],
    };
  }
  const inductions = (courses || []).map((course) => {
    const item = { slug: course.slug, title: course.title, status: course.status, client: course.client };
    // dates and progress straight from Mitti's own course/progress feeds (read-only)
    if (course.dueAt) item.dueAt = course.dueAt;
    if (course.completedDate) item.completedAt = course.completedDate;
    if (course.certificateExpiresAt) item.expiresAt = course.certificateExpiresAt;
    if (course.percentageCompleted != null && course.percentageCompleted !== '') item.percent = Number(course.percentageCompleted) || 0;
    if (course.overdueFlag) item.overdue = true;
    return item;
  });
  const outstanding = inductions.filter((course) => course.status !== 'completed');
  const counts = inductions.reduce((acc, course) => {
    acc[course.status] = (acc[course.status] || 0) + 1;
    return acc;
  }, {});
  return {
    name,
    email,
    outcome: outstanding.length ? 'needs' : 'all-complete',
    needs: outstanding.length,
    counts,
    inductions,
  };
}

function formatCleaner(result) {
  if (result.outcome === 'login-failed') {
    return `${result.name}: login failed — ${result.error}\n`;
  }
  const lines = [`${result.name} (${result.email})`];
  if (!result.inductions.length) lines.push('  no inductions assigned');
  for (const course of result.inductions) {
    lines.push(`  ${course.status} | ${course.slug} | ${course.title}`);
  }
  if (result.outcome === 'all-complete') {
    lines.push(`${result.name}: all complete (${result.inductions.length})`);
  } else {
    const detail = Object.entries(result.counts)
      .filter(([status]) => status !== 'completed')
      .map(([status, count]) => `${count} ${status}`)
      .join(', ');
    lines.push(`${result.name}: needs ${result.needs}${detail ? ` (${detail})` : ''}`);
  }
  return `${lines.join('\n')}\n`;
}

function auditSummary(results) {
  const failed = results.filter((item) => item.outcome === 'login-failed').length;
  const needs = results.filter((item) => item.outcome === 'needs').length;
  const complete = results.filter((item) => item.outcome === 'all-complete').length;
  const ok = results.length > 0 && failed === 0;
  const parts = [];
  if (complete) parts.push(`${complete} all complete`);
  if (needs) parts.push(`${needs} need work`);
  if (failed) parts.push(`${failed} login failed`);
  if (!results.length) parts.push('no cleaners');
  return { ok, summary: `mitti audit — ${parts.join(', ')}` };
}

const DEFAULT_DELAY_MS = 5000;
const DEFAULT_JITTER_MS = 2000;

// Pause between cleaner logins so Auth0 doesn't throttle a long audit. Seconds from
// --delay or MITTI_AUDIT_DELAY (default 5), plus 0..MITTI_AUDIT_JITTER seconds (default 2).
function resolveDelay(options = {}, env = process.env) {
  const seconds = (value, fallback) => {
    if (value == null || value === '') return fallback;
    const n = Number(value);
    return Number.isFinite(n) && n >= 0 ? Math.round(n * 1000) : fallback;
  };
  return {
    delayMs: seconds(options.delay != null ? options.delay : env.MITTI_AUDIT_DELAY, DEFAULT_DELAY_MS),
    jitterMs: seconds(options.jitter != null ? options.jitter : env.MITTI_AUDIT_JITTER, DEFAULT_JITTER_MS),
  };
}

// Keep only the entries named in `only` (comma-separated names or emails), in file order.
function filterEntries(entries, only) {
  if (!only) return entries;
  const wanted = String(only).split(',').map((item) => item.trim().toLowerCase()).filter(Boolean);
  const picked = entries.filter((entry) => wanted.includes(entry.name.toLowerCase()) || wanted.includes(entry.email.toLowerCase()));
  const missing = wanted.filter((item) => !picked.some((entry) => entry.name.toLowerCase() === item || entry.email.toLowerCase() === item));
  if (missing.length) throw new Error(`No login named ${missing.join(', ')} in the logins file.`);
  return picked;
}

const defaultSleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function auditLogins(filePath, deps = {}) {
  const entries = filterEntries(readLoginFile(filePath), deps.only);
  if (!entries.length) throw new Error(`Logins file ${filePath} has no cleaners.`);
  const listCourses = deps.listCourses;
  if (!listCourses) throw new Error('audit requires a course lister.');
  const delayMs = deps.delayMs || 0;
  const jitterMs = deps.jitterMs || 0;
  const sleep = deps.sleep || defaultSleep;
  const random = deps.random || Math.random;
  const results = [];
  for (const [index, entry] of entries.entries()) {
    if (index > 0 && (delayMs || jitterMs)) await sleep(delayMs + Math.round(random() * jitterMs));
    try {
      const courses = await listCourses({
        name: entry.name,
        email: entry.email,
        password: entry.password,
        source: 'file',
      });
      results.push(cleanerResult({ name: entry.name, email: entry.email, courses }));
    } catch (error) {
      const message = redact(error && error.message ? error.message : String(error), entry.password);
      results.push(cleanerResult({ name: entry.name, email: entry.email, error: message }));
    }
  }
  const verdict = auditSummary(results);
  const text = `${results.map(formatCleaner).join('\n')}`;
  let telegram = { sent: false, skipped: true };
  // notify === false (--no-notify / MITTI_NOTIFY=0): scheduled portal sync, never message anyone
  if (deps.notify === false) return { ...verdict, text, results, telegram: { sent: false, skipped: true, disabled: true } };
  const config = deps.telegramConfig ? deps.telegramConfig() : telegramConfig();
  if (config) {
    try {
      const notify = deps.sendTelegram || sendTelegram;
      await notify(`${text}${summaryLine(verdict.ok, verdict.summary)}`, { config });
      telegram = { sent: true, skipped: false };
    } catch (error) {
      return {
        ok: false,
        summary: `${verdict.summary}; Telegram send failed`,
        text,
        results,
        telegram: { sent: false, skipped: false, error: 'Telegram send failed' },
      };
    }
  }
  return { ...verdict, text, results, telegram };
}

module.exports = {
  DEFAULT_DELAY_MS,
  DEFAULT_JITTER_MS,
  auditLogins,
  filterEntries,
  resolveDelay,
  auditSummary,
  cleanerResult,
  formatCleaner,
};
