'use strict';

const fs = require('fs');

const FILE_CANDIDATES = ['/secrets/mitti-logins', '/secrets/mitti-logins.json'];

function isObject(value) {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value);
}

function normalizeEntry(entry, index) {
  if (!isObject(entry)) {
    throw new Error(`Login entry ${index + 1} must be an object with name, email, and password.`);
  }
  const email = String(entry.email || '').trim();
  const password = String(entry.password || '');
  const name = String(entry.name || email || `login-${index + 1}`).trim();
  if (!email || !email.includes('@')) {
    throw new Error(`Login entry ${name || index + 1} is missing an email.`);
  }
  if (!password) {
    throw new Error(`Login entry ${name} is missing a password.`);
  }
  return { name, email, password };
}

function readLoginFile(filePath) {
  let parsed;
  try {
    parsed = JSON.parse(fs.readFileSync(filePath, 'utf8'));
  } catch (error) {
    throw new Error(`Could not read logins file ${filePath}: ${error.message}`);
  }
  const entries = Array.isArray(parsed) ? parsed : parsed && Array.isArray(parsed.logins) ? parsed.logins : null;
  if (!entries) {
    throw new Error(`Logins file ${filePath} must be a JSON list of {name, email, password}.`);
  }
  return entries.map(normalizeEntry);
}

function resolveLoginFile(explicitPath) {
  if (explicitPath) return explicitPath;
  if (process.env.MITTI_LOGINS_FILE) return process.env.MITTI_LOGINS_FILE;
  return FILE_CANDIDATES.find((candidate) => fs.existsSync(candidate)) || null;
}

function selectLogin(entries, selector) {
  if (selector) {
    const match = entries.find((entry) => entry.name === selector || entry.email.toLowerCase() === selector.toLowerCase());
    if (!match) {
      const names = entries.map((entry) => entry.name).join(', ');
      throw new Error(`No login named ${selector}. Available names: ${names}`);
    }
    return match;
  }
  if (entries.length === 1) return entries[0];
  const names = entries.map((entry) => entry.name).join(', ');
  throw new Error(`Multiple logins are configured. Set MITTI_LOGIN to one of: ${names}`);
}

function loadCredentials(options = {}) {
  const email = process.env.MITTI_EMAIL && process.env.MITTI_EMAIL.trim();
  const password = process.env.MITTI_PASSWORD;
  const selector = options.login || options.loginName || process.env.MITTI_LOGIN || null;

  if (options.loginsFile) {
    if (!fs.existsSync(options.loginsFile)) {
      throw new Error(`Logins file not found: ${options.loginsFile}`);
    }
    const selected = selectLogin(readLoginFile(options.loginsFile), selector);
    return { ...selected, source: 'file' };
  }

  if (email && password) {
    return {
      name: selector || 'env',
      email,
      password,
      source: 'env',
    };
  }

  const filePath = resolveLoginFile(null);
  if (!filePath) {
    throw new Error(
      'Set MITTI_EMAIL and MITTI_PASSWORD, or mount the mitti-logins JSON and set MITTI_LOGINS_FILE.',
    );
  }
  if (!fs.existsSync(filePath)) {
    throw new Error(`Logins file not found: ${filePath}`);
  }
  const entries = readLoginFile(filePath);
  const selected = selectLogin(entries, selector || email || null);
  return { ...selected, source: 'file' };
}

function publicIdentity(credentials) {
  return { name: credentials.name, email: credentials.email, source: credentials.source };
}

module.exports = {
  loadCredentials,
  normalizeEntry,
  publicIdentity,
  readLoginFile,
  selectLogin,
};
