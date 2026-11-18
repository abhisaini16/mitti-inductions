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
  const inductions = (courses || []).map((course) => ({
    slug: course.slug,
    title: course.title,
    status: course.status,
    client: course.client,
  }));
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

async function auditLogins(filePath, deps = {}) {
  const entries = readLoginFile(filePath);
  if (!entries.length) throw new Error(`Logins file ${filePath} has no cleaners.`);
  const listCourses = deps.listCourses;
  if (!listCourses) throw new Error('audit requires a course lister.');
  const results = [];
  for (const entry of entries) {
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
  auditLogins,
  auditSummary,
  cleanerResult,
  formatCleaner,
};
