'use strict';

function formatList(courses) {
  if (!courses.length) return 'No inductions are assigned to this login.\n';
  const lines = ['Slug | Status | Lessons | Client | Title', '--- | --- | --- | --- | ---'];
  for (const course of courses) {
    lines.push(`${course.slug} | ${course.status} | ${course.lessons.length} | ${course.client} | ${course.title}`);
  }
  return `${lines.join('\n')}\n`;
}

function formatCourse(course, lessons) {
  const lines = [
    `${course.title}`,
    `slug: ${course.slug}`,
    `courseId: ${course.courseId}`,
    `client: ${course.client}`,
    `status: ${course.status}`,
    `score: ${course.score}`,
    `certificate: ${course.certificate ? 'yes' : 'no'}`,
    `certificateExpiresAt: ${course.certificateExpiresAt || 'none'}`,
    `overdueFlag: ${course.overdueFlag ? 'yes' : 'no'}`,
    'lessons:',
  ];
  for (const lesson of lessons || course.lessons) {
    const slides = lesson.slideCount == null ? '' : `, ${lesson.slideCount} slides`;
    const buckets = lesson.stepBuckets ? `, ${JSON.stringify(lesson.stepBuckets)}` : '';
    lines.push(`- ${lesson.title}${slides}${buckets}`);
  }
  return `${lines.join('\n')}\n`;
}

function formatPlan(plan) {
  const lines = [
    `Read-only plan for ${plan.title}`,
    `slug: ${plan.slug}`,
    `submitted: false`,
    `stopped before: ${plan.stoppedBefore}`,
    `lessons: ${plan.lessonCount}`,
    `slides: ${plan.slideCount}`,
  ];
  for (const lesson of plan.lessons) {
    lines.push(`- ${lesson.title}: ${lesson.slideCount} slides ${JSON.stringify(lesson.stepBuckets)} (${lesson.action})`);
  }
  return `${lines.join('\n')}\n`;
}

function formatProfile(profile, catalogAccount) {
  return [
    `name: ${profile.firstName} ${profile.lastName}`.trim(),
    `email: ${profile.email}`,
    `userId: ${profile.userId}`,
    `organisationId: ${profile.organisationId}`,
    `organisation: ${catalogAccount.organisation}`,
    `role: ${catalogAccount.role}`,
    `groups: ${catalogAccount.groups.join(', ')}`,
    `credentialsOnFile: ${catalogAccount.credentialsOnFile}`,
    `nativeInductionAssignments: ${catalogAccount.nativeInductionAssignments}`,
    `hasMobile: ${profile.hasMobile ? 'yes' : 'no'}`,
    '',
  ].join('\n');
}

function formatCertificates(courses) {
  const lines = ['Slug | Certificate | Expires | Status | Title', '--- | --- | --- | --- | ---'];
  for (const course of courses) {
    lines.push(`${course.slug} | ${course.certificate ? 'yes' : 'no'} | ${course.certificateExpiresAt || '-'} | ${course.status} | ${course.title}`);
  }
  return `${lines.join('\n')}\n`;
}

module.exports = {
  formatCertificates,
  formatCourse,
  formatList,
  formatPlan,
  formatProfile,
};
