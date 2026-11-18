'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const test = require('node:test');
const { loadCatalog } = require('../scripts/lib/catalog');
const { bucketType, buildRunPlan, statusOf, summarizeSlides } = require('../scripts/lib/plan');
const { slugify } = require('../scripts/lib/slug');
const { findCourse } = require('../scripts/lib/session');
const { parseArgs } = require('../scripts/mitti-cli');
const { parseJobArgs } = require('../commands/cloud/run-job');

test('every catalog induction has a unique slug and a run script', () => {
  const catalog = loadCatalog();
  const slugs = catalog.inductions.map((induction) => induction.slug);
  assert.strictEqual(new Set(slugs).size, slugs.length);
  assert.ok(slugs.length >= 32);
  for (const induction of catalog.inductions) {
    if (induction.slug !== 'use-of-microfibre-de') {
      assert.strictEqual(induction.slug, slugify(induction.title));
    }
    assert.ok(fs.existsSync(path.join(__dirname, '..', 'scripts', `run-${induction.slug}.js`)));
  }
  assert.ok(slugs.includes('use-of-microfibre'));
  assert.ok(slugs.includes('use-of-microfibre-de'));
});

test('slide buckets distinguish quizzes from reading', () => {
  const summary = summarizeSlides([
    { type: 'title', templateName: 'title' },
    { type: 'multiple-choice-game', templateName: 'multiple choice' },
    { type: 'exit', templateName: 'exit lesson' },
    { type: 'video', templateName: 'video' },
  ]);
  assert.deepStrictEqual(summary.stepBuckets, { reading: 1, quiz: 1, exit: 1, video: 1 });
  assert.strictEqual(bucketType('drag-to-match'), 'interactive');
});

test('run plan never submits', () => {
  const catalog = loadCatalog();
  const plan = buildRunPlan(catalog.inductions[0]);
  assert.strictEqual(plan.submitted, false);
  assert.strictEqual(plan.mode, 'read-only');
  assert.strictEqual(plan.lessonCount, catalog.inductions[0].lessons.length);
  assert.ok(plan.lessons.every((lesson) => lesson.action === 'read-structure-only'));
});

test('status follows progress flags', () => {
  assert.strictEqual(statusOf(null), 'assigned');
  assert.strictEqual(statusOf({ unlocked: true }), 'available');
  assert.strictEqual(statusOf({ opened: true }), 'in-progress');
  assert.strictEqual(statusOf({ completed: true, opened: true }), 'completed');
});

test('duplicate microfibre titles resolve by catalog slug', () => {
  const catalog = loadCatalog();
  const courses = catalog.inductions
    .filter((item) => item.slug.startsWith('use-of-microfibre'))
    .map((item) => ({
      courseId: item.courseId,
      title: 'Use of Microfibre',
      slug: 'use-of-microfibre',
      lessons: item.lessons,
    }));
  assert.strictEqual(courses.length, 2);
  assert.strictEqual(findCourse(courses, 'use-of-microfibre-de').courseId, courses.find((course) => course.courseId !== findCourse(courses, 'use-of-microfibre').courseId).courseId);
  assert.notStrictEqual(findCourse(courses, 'use-of-microfibre').courseId, findCourse(courses, 'use-of-microfibre-de').courseId);
});

test('--login-name selects one cleaner from a logins file', () => {
  const parsed = parseArgs(['list', '--logins', 'cleaners.json', '--login-name', 'Pema Dolkar']);
  assert.strictEqual(parsed.options.loginsFile, 'cleaners.json');
  assert.strictEqual(parsed.options.login, 'Pema Dolkar');
  assert.strictEqual(parsed.command, 'list');
});

test('cloud job args accept a command, a slug script, or a path', () => {
  assert.deepStrictEqual(parseJobArgs(['list']), { type: 'cli', args: ['list'] });
  assert.strictEqual(parseJobArgs(['run', 'jll-induction']).type, 'cli');
  assert.strictEqual(parseJobArgs(['run-jll-induction.js']).type, 'script');
  assert.strictEqual(parseJobArgs(['scripts/run-jll-induction.js']).script, 'scripts/run-jll-induction.js');
  assert.ok(parseJobArgs([]).error);
});
