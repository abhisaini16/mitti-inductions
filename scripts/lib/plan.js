'use strict';

const QUIZ_TYPES = new Set([
  'multiple-choice-game',
  'multiple-choice',
  'game-true-or-false',
  'circle-the-answer',
  'missing-word',
  'multiple-choice-survey',
  'quiz',
  'survey',
]);

const INTERACTIVE_TYPES = new Set([
  'comparison',
  'categorise',
  'categorize',
  'reveal',
  'expandable-list',
  'scratch-to-reveal',
  'connect',
  'drag-to-match',
  'chat',
  'list',
]);

function bucketType(typeName) {
  const name = String(typeName || '').toLowerCase();
  if (QUIZ_TYPES.has(name) || name.includes('choice') || name.includes('quiz')) return 'quiz';
  if (name === 'exit') return 'exit';
  if (INTERACTIVE_TYPES.has(name)) return 'interactive';
  if (name.includes('video')) return 'video';
  if (name.includes('upload')) return 'upload';
  if (name.includes('sign')) return 'signature';
  if (name.includes('document') || name.includes('pdf')) return 'document';
  return 'reading';
}

function addCount(target, key, amount = 1) {
  target[key] = (target[key] || 0) + amount;
}

function summarizeSlides(slides) {
  const templates = {};
  const stepBuckets = {};
  for (const slide of slides || []) {
    const typeName = slide.type || 'unknown';
    const template = slide.templateName || slide.subtype || '-';
    addCount(templates, `${typeName}/${template}`);
    addCount(stepBuckets, bucketType(typeName));
  }
  return {
    slideCount: (slides || []).length,
    templates,
    stepBuckets,
  };
}

function statusOf(progress) {
  if (!progress) return 'assigned';
  if (progress.completed) return 'completed';
  if (progress.opened || Number(progress.percentageCompleted) > 0) return 'in-progress';
  if (progress.unlocked) return 'available';
  return 'assigned';
}

function buildRunPlan(induction) {
  const lessons = (induction.lessons || []).map((lesson) => ({
    id: lesson.id,
    title: lesson.title,
    slideCount: lesson.slideCount || 0,
    stepBuckets: lesson.stepBuckets || lesson.kinds || {},
    action: 'read-structure-only',
  }));
  return {
    slug: induction.slug,
    title: induction.title,
    courseId: induction.courseId,
    mode: 'read-only',
    phase: 1,
    submitted: false,
    lessonCount: lessons.length,
    slideCount: lessons.reduce((sum, lesson) => sum + lesson.slideCount, 0),
    lessons,
    stoppedBefore: 'Any quiz answer, progress update, upload, signature, or completion request.',
  };
}

module.exports = {
  bucketType,
  buildRunPlan,
  statusOf,
  summarizeSlides,
};
