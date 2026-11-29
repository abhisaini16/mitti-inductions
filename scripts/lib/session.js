'use strict';

const { slugify } = require('./slug');
const { statusOf, summarizeSlides } = require('./plan');
const { blockersFor, clientFor, loadCatalog } = require('./catalog');

const LOGIN_URL = 'https://app.mitti.com/';

function redact(message, secret) {
  const text = String(message || '');
  if (!secret) return text;
  return text.split(secret).join('[redacted]');
}

function loadPlaywright() {
  try {
    return require('playwright');
  } catch (error) {
    throw new Error('Playwright is not installed. Run npm install in the repo root.');
  }
}

async function apiGet(page, url) {
  return page.evaluate(async (target) => {
    const response = await fetch(target, {
      credentials: 'include',
      headers: { accept: 'application/json' },
    });
    const text = await response.text();
    let body = null;
    try {
      body = JSON.parse(text);
    } catch (error) {
      body = { raw: text.slice(0, 400) };
    }
    return { status: response.status, body };
  }, url);
}

async function pageText(page) {
  try {
    return await page.locator('body').innerText({ timeout: 5000 });
  } catch (error) {
    return '';
  }
}

// app.mitti.com, app.au.mitti.com, app.safetyculture.com, app.au.safetyculture.com, and other short regional prefixes.
const APP_HOST_RE = /^app(?:\.[a-z]{2,3})?\.(?:mitti|safetyculture)\.com$/i;
const LOGIN_PATH_RE = /(?:^|\/)(?:u\/)?login(?:\/|$)/i;

function isSuccessfulLoginUrl(url) {
  try {
    const parsed = url instanceof URL ? url : new URL(String(url || ''));
    if (parsed.protocol !== 'https:' && parsed.protocol !== 'http:') return false;
    if (!APP_HOST_RE.test(parsed.hostname)) return false;
    if (LOGIN_PATH_RE.test(parsed.pathname)) return false;
    return true;
  } catch (error) {
    return false;
  }
}

function classifyLoginText(text) {
  const value = text.toLowerCase();
  if (value.includes('captcha') || value.includes('recaptcha') || value.includes("i'm not a robot") || value.includes('verify you are')) {
    return 'captcha';
  }
  if (value.includes('two-factor') || value.includes('verification code') || value.includes('authenticator') || value.includes('one-time')) {
    return '2fa';
  }
  if (value.includes('incorrect') || value.includes('wrong password') || value.includes('doesn\'t match') || value.includes('try again')) {
    return 'bad_credentials';
  }
  if (value.includes('access denied') || value.includes('blocked') || value.includes('forbidden')) {
    return 'blocked';
  }
  return null;
}

async function login(page, credentials) {
  await page.goto(LOGIN_URL, { waitUntil: 'domcontentloaded', timeout: 60000 });
  const email = page.locator('input[type=email], input#email').first();
  try {
    await email.waitFor({ state: 'visible', timeout: 20000 });
  } catch (error) {
    const text = await pageText(page);
    const blocker = classifyLoginText(text) || 'no_email_field';
    throw new Error(`Login did not show an email field (${blocker}). URL: ${page.url()}`);
  }
  await email.fill(credentials.email);
  await page.getByRole('button', { name: /continue/i }).first().click();
  const password = page.locator('input[type=password]:visible').first();
  try {
    await password.waitFor({ state: 'visible', timeout: 20000 });
  } catch (error) {
    const text = await pageText(page);
    const blocker = classifyLoginText(text) || 'no_password_field';
    throw new Error(`Login did not show a password field (${blocker}). URL: ${page.url()}`);
  }
  try {
    await password.fill(credentials.password);
  } catch (error) {
    throw new Error(`Could not fill the password field. ${redact(error.message, credentials.password)}`);
  }
  const buttons = page.getByRole('button', { name: /continue|log in|sign in/i });
  const count = await buttons.count();
  let clicked = false;
  for (let index = 0; index < count; index += 1) {
    const button = buttons.nth(index);
    if (await button.isVisible()) {
      await button.click();
      clicked = true;
      break;
    }
  }
  if (!clicked) await password.press('Enter');
  try {
    await page.waitForURL(isSuccessfulLoginUrl, { timeout: 45000 });
  } catch (error) {
    const text = await pageText(page);
    const blocker = classifyLoginText(text) || 'still_on_login';
    throw new Error(`Login did not leave the Auth0 page (${blocker}). URL: ${page.url()}`);
  }
  await page.waitForTimeout(1500);
  const text = await pageText(page);
  const blocker = classifyLoginText(text);
  if (!isSuccessfulLoginUrl(page.url()) || blocker === 'captcha' || blocker === '2fa' || blocker === 'bad_credentials') {
    throw new Error(`Login failed (${blocker || 'still_on_login'}). URL: ${page.url()}`);
  }
  return { url: page.url(), origin: new URL(page.url()).origin };
}

async function installReadOnlyGuard(context) {
  await context.route('**/*', async (route) => {
    const request = route.request();
    const method = request.method();
    const url = request.url();
    const writesTraining = method !== 'GET' && method !== 'HEAD' && /\/api\/v3\/training\//.test(url);
    if (writesTraining) {
      await route.abort('blockedbyclient');
      return;
    }
    await route.continue();
  });
}

async function withSession(credentials, options, fn) {
  const { chromium } = loadPlaywright();
  const browser = await chromium.launch({
    headless: options.headless !== false,
    channel: process.env.MITTI_BROWSER_CHANNEL || undefined,
    args: ['--disable-blink-features=AutomationControlled'],
  });
  try {
    const context = await browser.newContext({
      locale: 'en-AU',
      timezoneId: 'Australia/Sydney',
      viewport: { width: 1280, height: 900 },
    });
    await installReadOnlyGuard(context);
    const page = await context.newPage();
    const session = await login(page, credentials);
    return await fn(page, session);
  } finally {
    await browser.close();
  }
}

async function fetchAssignedCourses(page, origin) {
  const base = `${origin}/api/v3/training/hippo`;
  const collections = await apiGet(page, `${base}/api/course-collections/sync?pageSize=999&includeDrafts=false&page=1`);
  if (collections.status !== 200) {
    throw new Error(`Course collection request failed with HTTP ${collections.status}.`);
  }
  const courses = [];
  for (const collection of collections.body.items || []) {
    for (const course of collection.courses || []) {
      courses.push({
        courseId: course.courseId,
        title: String(course.title || '').trim(),
        description: course.description || collection.description || '',
        mandatory: course.mandatory || null,
        dueAt: course.dueBy && course.dueBy.date ? course.dueBy.date : null,
        lessons: (course.lessons || []).map((lesson) => ({
          id: lesson.id,
          title: String(lesson.title || '').trim(),
          lessonType: lesson.lessonType || 'Lesson',
        })),
      });
    }
  }
  const progressUrl = `${base}/api/courseprogress/sync?${courses.map((course, index) => `courseIds[${index}]=${course.courseId}`).join('&')}`;
  const progress = courses.length ? await apiGet(page, progressUrl) : { status: 200, body: { items: [] } };
  if (progress.status !== 200) {
    throw new Error(`Course progress request failed with HTTP ${progress.status}.`);
  }
  const progressById = new Map((progress.body.items || []).map((item) => [item.courseId, item]));
  const catalog = loadCatalog();
  const usedSlugs = new Set();
  return courses.map((course) => {
    const itemProgress = progressById.get(course.courseId) || null;
    const known = (catalog.inductions || []).find((item) => item.courseId === course.courseId);
    let slug = known ? known.slug : slugify(course.title);
    if (usedSlugs.has(slug)) slug = `${slugify(course.title)}-${String(course.courseId).slice(-6)}`;
    usedSlugs.add(slug);
    return {
      ...course,
      slug,
      client: clientFor(catalog, course),
      status: statusOf(itemProgress),
      score: itemProgress ? itemProgress.score : null,
      percentageCompleted: itemProgress ? itemProgress.percentageCompleted : 0,
      completedDate: itemProgress ? itemProgress.completedDate : null,
      certificate: Boolean(itemProgress && itemProgress.certificateUrl),
      certificateExpiresAt: itemProgress ? itemProgress.completionExpiryDate : null,
      overdueFlag: Boolean(course.mandatory && course.mandatory.overdue),
      blockers: blockersFor(catalog, course.courseId),
    };
  });
}

async function fetchLessonStructure(page, origin, lessonId) {
  const result = await apiGet(page, `${origin}/api/v3/training/hippo/api/lessons/sync?ids=${encodeURIComponent(lessonId)}`);
  if (result.status !== 200) {
    throw new Error(`Lesson ${lessonId} request failed with HTTP ${result.status}.`);
  }
  const lesson = (result.body.items || [])[0];
  if (!lesson) throw new Error(`Lesson ${lessonId} was not returned.`);
  const slides = (lesson.configuration && lesson.configuration.slides) || [];
  return {
    id: lesson.id,
    title: lesson.title,
    containsSurvey: Boolean(lesson.doesContainSurvey),
    ...summarizeSlides(slides),
  };
}

async function whoAmI(page, origin) {
  const result = await apiGet(page, `${origin}/api/v3/accounts/user/v1/user:WhoAmI`);
  if (result.status !== 200) {
    throw new Error(`Profile request failed with HTTP ${result.status}.`);
  }
  const body = result.body || {};
  return {
    userId: body.user_id || null,
    organisationId: body.organisation_id || null,
    firstName: body.firstname || '',
    lastName: body.lastname || '',
    email: body.email || '',
    hasMobile: Boolean(body.mobile_phone),
  };
}

function findCourse(courses, query) {
  const needle = slugify(query);
  const catalog = loadCatalog();
  const known = (catalog.inductions || []).find((item) => item.slug === query || item.slug === needle);
  if (known) {
    const match = courses.find((course) => course.courseId === known.courseId);
    if (match) return { ...match, slug: known.slug, title: known.title || match.title };
  }
  const matches = courses.filter((course) => course.slug === needle || course.courseId === query || slugify(course.title) === needle);
  if (matches.length > 1) {
    const slugs = (catalog.inductions || [])
      .filter((item) => matches.some((course) => course.courseId === item.courseId))
      .map((item) => item.slug);
    throw new Error(`More than one induction matches ${query}. Use one of: ${slugs.join(', ') || query}`);
  }
  return matches[0] || null;
}

module.exports = {
  LOGIN_URL,
  classifyLoginText,
  isSuccessfulLoginUrl,
  fetchAssignedCourses,
  fetchLessonStructure,
  findCourse,
  login,
  redact,
  whoAmI,
  withSession,
};
