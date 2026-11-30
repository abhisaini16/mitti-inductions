#!/usr/bin/env node
'use strict';

const { auditLogins, resolveDelay } = require('./lib/audit');
const { loadCatalog } = require('./lib/catalog');
const { loadCredentials, publicIdentity } = require('./lib/credentials');
const { formatCertificates, formatCourse, formatList, formatPlan, formatProfile } = require('./lib/format');
const { buildRunPlan } = require('./lib/plan');
const { fetchAssignedCourses, fetchLessonStructure, findCourse, whoAmI, withSession } = require('./lib/session');
const { writeResult } = require('./lib/summary');
const { buildAndPushPlan } = require('./lib/runplan');

const HELP = `mitti — read-only CLI for the Mitti induction portal

Usage:
  mitti login
  mitti list [completed|assigned|in-progress|available]
  mitti show <induction>
  mitti run <induction>
  mitti profile
  mitti certificates
  mitti audit --logins <file.json>

Options:
  --json              Print one JSON document for agents
  --login <name>      Which entry to use from the logins file
  --login-name <name> Same as --login, used with --logins (audit: comma-separated names)
  --delay <seconds>   audit: pause between logins (default 5, or MITTI_AUDIT_DELAY)
  --jitter <seconds>  audit: extra random pause up to this (default 2, or MITTI_AUDIT_JITTER)
  --logins <path>     JSON list of {name, email, password}
  --logins-file <path>  Same as --logins
  --no-notify         audit: never send Telegram (also MITTI_NOTIFY=0)
  --push              audit: PUT the results to MITTI_PUSH_URL with bearer MITTI_PUSH_TOKEN
                      (the Master Portal's /api/compliance/snapshot/mitti)
  --headed            Show the browser window
  --help              Show this help

Credentials come from MITTI_EMAIL and MITTI_PASSWORD, or from the
mitti-logins JSON file (MITTI_LOGINS_FILE). The password is never printed.

Phase 1 run maps a course and stops before any answer, upload, or completion.
`;

function parseArgs(argv) {
  const options = {
    json: false,
    help: false,
    login: null,
    loginsFile: null,
    headless: process.env.MITTI_HEADLESS !== '0',
    notify: process.env.MITTI_NOTIFY !== '0',
    push: process.env.MITTI_PUSH === '1',
  };
  const rest = [];
  for (let index = 0; index < argv.length; index += 1) {
    const arg = argv[index];
    if (arg === '--json') options.json = true;
    else if (arg === '--help' || arg === '-h') options.help = true;
    else if (arg === '--headed') options.headless = false;
    else if (arg === '--no-notify') options.notify = false;
    else if (arg === '--push') options.push = true;
    else if (arg === '--login' || arg === '--login-name') options.login = argv[++index];
    else if (arg === '--delay') options.delay = argv[++index];
    else if (arg === '--jitter') options.jitter = argv[++index];
    else if (arg === '--logins' || arg === '--logins-file') options.loginsFile = argv[++index];
    else if (arg === '--status') rest.push(argv[++index]);
    else rest.push(arg);
  }
  return { options, command: rest[0] || null, args: rest.slice(1) };
}

// PUT the audit to the Master Portal. The token is never printed.
async function pushResults(report, fetchImpl, env = process.env, partial = false) {
  const url = env.MITTI_PUSH_URL;
  const token = env.MITTI_PUSH_TOKEN;
  if (!url || !token) return { ok: false, error: 'MITTI_PUSH_URL and MITTI_PUSH_TOKEN must be set for --push' };
  // partial = a one-account re-check: the portal merges these cleaners into the last full snapshot
  const body = { source: 'mitti', syncedAt: new Date().toISOString(), ok: report.ok, summary: report.summary, results: report.results, ...(partial ? { partial: true } : {}) };
  try {
    const res = await fetchImpl(url, {
      method: 'PUT',
      headers: { authorization: `Bearer ${token}`, 'content-type': 'application/json', 'user-agent': 'mitti-audit-job' },
      body: JSON.stringify(body),
    });
    const text = await res.text();
    if (!res.ok) return { ok: false, status: res.status, error: `HTTP ${res.status}: ${text.slice(0, 200).split(token).join('***')}` };
    return { ok: true, status: res.status };
  } catch (error) {
    return { ok: false, error: String(error && error.message ? error.message : error).split(token).join('***') };
  }
}

function requireQuery(args, command) {
  const query = args[0];
  if (!query) throw new Error(`${command} needs an induction slug or title.`);
  return query;
}

async function enrich(page, origin, course) {
  const lessons = [];
  for (const lesson of course.lessons) {
    const structure = await fetchLessonStructure(page, origin, lesson.id);
    lessons.push({ ...lesson, ...structure, title: lesson.title || structure.title });
  }
  return { ...course, lessons };
}

async function dispatch(command, args, options) {
  if (command === 'login') {
    const credentials = loadCredentials(options);
    const identity = await withSession(credentials, options, async (page, session) => {
      const profile = await whoAmI(page, session.origin);
      return { ...publicIdentity(credentials), ...profile, origin: session.origin };
    });
    return {
      summary: `mitti login — ${identity.firstName} ${identity.lastName} at ${identity.origin}`.trim(),
      payload: { identity },
      text: `Logged in as ${identity.firstName} ${identity.lastName} (${identity.email})\norigin: ${identity.origin}\n`,
    };
  }

  if (command === 'list') {
    const filter = args[0] || null;
    const credentials = loadCredentials(options);
    const courses = await withSession(credentials, options, (page, session) => fetchAssignedCourses(page, session.origin));
    const shown = filter ? courses.filter((course) => course.status === filter) : courses;
    const counts = courses.reduce((acc, course) => {
      acc[course.status] = (acc[course.status] || 0) + 1;
      return acc;
    }, {});
    const countText = Object.entries(counts).map(([key, value]) => `${value} ${key}`).join(', ') || '0';
    return {
      summary: `mitti list — ${shown.length} inductions (${countText})`,
      payload: { filter, counts, inductions: shown },
      text: formatList(shown),
    };
  }

  if (command === 'show' || command === 'run') {
    const query = requireQuery(args, command);
    const credentials = loadCredentials(options);
    const result = await withSession(credentials, options, async (page, session) => {
      const courses = await fetchAssignedCourses(page, session.origin);
      const course = findCourse(courses, query);
      if (!course) {
        const known = courses.map((item) => item.slug).join(', ');
        throw new Error(`No assigned induction matches ${query}. Assigned: ${known || 'none'}`);
      }
      const detailed = await enrich(page, session.origin, course);
      if (command === 'show') return { kind: 'show', course: detailed };
      return { kind: 'run', course: detailed, plan: buildRunPlan(detailed) };
    });
    if (result.kind === 'show') {
      return {
        summary: `mitti show ${result.course.slug} — ${result.course.status}, ${result.course.lessons.length} lessons`,
        payload: { induction: result.course },
        text: formatCourse(result.course, result.course.lessons),
      };
    }
    const lessonWord = result.plan.lessonCount === 1 ? 'lesson' : 'lessons';
    const slideWord = result.plan.slideCount === 1 ? 'slide' : 'slides';
    return {
      summary: `mitti run ${result.plan.slug} — read-only, ${result.plan.lessonCount} ${lessonWord}, ${result.plan.slideCount} ${slideWord}, not submitted`,
      payload: { plan: result.plan, induction: result.course },
      text: formatPlan(result.plan),
    };
  }

  if (command === 'profile') {
    const credentials = loadCredentials(options);
    const catalog = loadCatalog();
    const profile = await withSession(credentials, options, (page, session) => whoAmI(page, session.origin));
    return {
      summary: `mitti profile — ${profile.firstName} ${profile.lastName}, ${catalog.account.organisation}`.trim(),
      payload: { profile, account: catalog.account },
      text: formatProfile(profile, catalog.account),
    };
  }

  if (command === 'audit') {
    if (!options.loginsFile) throw new Error('audit needs --logins <file.json>.');
    const { delayMs, jitterMs } = resolveDelay(options);
    const report = await auditLogins(options.loginsFile, {
      only: options.login,
      delayMs,
      jitterMs,
      notify: options.notify,
      listCourses: (credentials) => withSession(
        credentials,
        options,
        (page, session) => fetchAssignedCourses(page, session.origin),
      ),
    });
    let push = null;
    let plan = null;
    if (options.push) {
      push = await pushResults(report, options.fetch || globalThis.fetch, process.env, !!options.login);
      // "what's left" run plan (read-only simulation) — a failure here is logged, not a job failure
      plan = await (options.buildPlan || buildAndPushPlan)(report, options.loginsFile, { fetchImpl: options.fetch || globalThis.fetch, partial: !!options.login });
    }
    const planText = plan && !plan.skipped ? `run plan: ${plan.ok ? `pushed (${plan.read}/${plan.cleaners} cleaners read)` : `failed (${plan.error || (plan.push && plan.push.error)})`}\n` : '';
    return {
      // a failed login is reported in the data, not a job failure; a failed push is
      ok: push ? push.ok : report.ok,
      summary: push ? `${report.summary}; portal push ${push.ok ? 'ok' : 'FAILED'}${plan && !plan.skipped ? `; run plan ${plan.ok ? 'ok' : 'FAILED'}` : ''}` : report.summary,
      payload: { cleaners: report.results, telegram: report.telegram, push, plan },
      text: `${report.text}${push ? `portal push: ${push.ok ? 'ok' : `failed (${push.error})`}\n` : ''}${planText}`,
    };
  }

  if (command === 'certificates') {
    const credentials = loadCredentials(options);
    const courses = await withSession(credentials, options, (page, session) => fetchAssignedCourses(page, session.origin));
    const withCertificate = courses.filter((course) => course.certificate);
    return {
      summary: `mitti certificates — ${withCertificate.length} of ${courses.length}`,
      payload: { certificates: courses.map((course) => ({
        slug: course.slug,
        title: course.title,
        certificate: course.certificate,
        certificateExpiresAt: course.certificateExpiresAt,
        status: course.status,
      })) },
      text: formatCertificates(courses),
    };
  }

  throw new Error(`Unknown command ${command}. Run mitti --help.`);
}

async function main(argv) {
  const { options, command, args } = parseArgs(argv);
  if (options.help || !command || command === 'help') {
    if (options.json) {
      process.stdout.write(`${JSON.stringify({ ok: true, summary: 'mitti help', commands: ['login', 'list', 'show', 'run', 'profile', 'certificates', 'audit'] }, null, 2)}\n`);
    } else {
      process.stdout.write(HELP);
    }
    return 0;
  }
  try {
    const result = await dispatch(command, args, options);
    return writeResult(options, result.ok !== false, result.summary, { ...result.payload, text: options.json ? undefined : result.text });
  } catch (error) {
    const message = error && error.message ? error.message : String(error);
    return writeResult(options, false, `mitti ${command} — ${message}`, { error: message, text: options.json ? undefined : `${message}\n` });
  }
}

if (require.main === module) {
  main(process.argv.slice(2)).then((code) => process.exit(code));
}

module.exports = { HELP, main, parseArgs, pushResults };
