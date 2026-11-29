'use strict';

const assert = require('assert');
const test = require('node:test');
const { isSuccessfulLoginUrl } = require('../scripts/lib/session');

const accepted = [
  'https://app.au.mitti.com/home',
  'https://app.au.mitti.com/',
  'https://app.mitti.com/',
  'https://app.mitti.com/home',
  'https://app.au.safetyculture.com',
  'https://app.au.safetyculture.com/home',
  'https://app.safetyculture.com/',
  'https://app.eu.safetyculture.com/home',
  'http://app.au.mitti.com/home',
];

const rejected = [
  'https://app.au.mitti.com/login',
  'https://app.au.mitti.com/u/login',
  'https://app.mitti.com/login',
  'https://app.mitti.com/u/login/identifier',
  'https://auth.safetyculture.com/u/login',
  'https://app.mitti.com/login?redirect=/home',
  'https://mitti.com.au/',
  'https://mitti.com/',
  'https://app.au.mitti.com.evil.example/home',
  'https://not-app.au.mitti.com/home',
  'https://www.app.au.mitti.com/home',
  'https://example.com/app.au.mitti.com/home',
  'not a url',
  '',
];

test('accepts regional Mitti and SafetyCulture app hosts after login', () => {
  for (const url of accepted) {
    assert.strictEqual(isSuccessfulLoginUrl(url), true, url);
  }
  assert.strictEqual(isSuccessfulLoginUrl(new URL('https://app.au.mitti.com/home')), true);
});

test('rejects login pages and unrelated hosts', () => {
  for (const url of rejected) {
    assert.strictEqual(isSuccessfulLoginUrl(url), false, url);
  }
});
