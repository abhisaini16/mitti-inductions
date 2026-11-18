'use strict';

const fs = require('fs');
const path = require('path');
const { slugify } = require('./slug');

const CATALOG_PATH = path.join(__dirname, '..', '..', 'tests', 'data', 'induction-catalog.json');

function loadCatalog() {
  return JSON.parse(fs.readFileSync(CATALOG_PATH, 'utf8'));
}

function knownByCourseId(catalog) {
  const map = new Map();
  for (const induction of catalog.inductions || []) map.set(induction.courseId, induction);
  return map;
}

function clientFor(catalog, course) {
  const known = (catalog.inductions || []).find(
    (item) => item.courseId === course.courseId || item.slug === slugify(course.title),
  );
  return known ? known.client : catalog.account.organisation;
}

function blockersFor(catalog, courseId) {
  const known = (catalog.inductions || []).find((item) => item.courseId === courseId);
  return known && known.blockers
    ? known.blockers
    : ['Phase 1 run is read-only and does not submit answers, progress, uploads, or completion.'];
}

module.exports = {
  CATALOG_PATH,
  blockersFor,
  clientFor,
  knownByCourseId,
  loadCatalog,
};
