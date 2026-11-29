#!/usr/bin/env node
'use strict';

// Cloud Run Job entry point. Runs one CLI command or per-induction script, mirrors its
// output to stdout (Cloud Logging), and — when TELEGRAM_BOT_TOKEN and a chat id are set —
// posts that same output to Telegram. The chat is REPLY_TO_CHAT_ID (set by the Telegram bot
// per execution) or TELEGRAM_CHAT_ID. The child process never sees the Telegram token, so
// `audit` does not double-post and a Telegram failure never changes the job's exit code.

const { spawnSync } = require('child_process');
const fs = require('fs');
const path = require('path');
const { sendTelegram } = require('../../scripts/lib/telegram');

const repoRoot = path.join(__dirname, '..', '..');
const cliPath = path.join(repoRoot, 'scripts', 'mitti-cli.js');

function parseJobArgs(argv) {
  if (!argv.length) {
    return {
      error: 'Cloud Run Job needs a command or script. Example: list, audit --logins <file.json>, run <induction>, or scripts/run-<slug>.js',
    };
  }
  const [first, ...rest] = argv;
  if (first.endsWith('.js')) return { type: 'script', script: first, args: rest };
  if (first.startsWith('run-')) return { type: 'script', script: path.join('scripts', `${first}.js`), args: rest };
  return { type: 'cli', args: argv };
}

function resolveScript(spec) {
  const candidates = [
    path.resolve(process.cwd(), spec),
    path.resolve(repoRoot, spec),
    path.resolve(repoRoot, 'scripts', spec),
  ];
  return candidates.find((candidate) => fs.existsSync(candidate)) || null;
}

function childEnv(env = process.env) {
  const copy = { ...env };
  delete copy.TELEGRAM_BOT_TOKEN;
  delete copy.TELEGRAM_CHAT_ID;
  delete copy.REPLY_TO_CHAT_ID;
  return copy;
}

function telegramTarget(env = process.env, argv = []) {
  if (env.MITTI_NOTIFY === '0' || argv.includes('--no-notify')) return null;
  const token = env.TELEGRAM_BOT_TOKEN;
  const chatId = env.REPLY_TO_CHAT_ID || env.TELEGRAM_CHAT_ID;
  if (!token || !chatId) return null;
  return { token, chatId };
}

function execute(parsed) {
  let argv;
  if (parsed.type === 'cli') {
    argv = [cliPath, ...parsed.args];
  } else {
    const scriptPath = resolveScript(parsed.script);
    if (!scriptPath) return { status: 1, output: `❌ mitti job — script not found: ${parsed.script}\n` };
    argv = [scriptPath, ...parsed.args];
  }
  const child = spawnSync(process.execPath, argv, {
    env: childEnv(),
    encoding: 'utf8',
    maxBuffer: 32 * 1024 * 1024,
    stdio: ['ignore', 'pipe', 'inherit'],
  });
  return { status: child.status == null ? 1 : child.status, output: child.stdout || '' };
}

async function run() {
  const argv = process.argv.slice(2);
  const parsed = parseJobArgs(argv);
  const result = parsed.error
    ? { status: 1, output: `❌ mitti job — ${parsed.error}\n` }
    : execute(parsed);
  process.stdout.write(result.output);
  const target = telegramTarget(process.env, argv);
  if (target) {
    const header = `Mitti: ${argv.filter((a) => !a.startsWith('/secrets/')).join(' ') || '(no command)'}\n\n`;
    try {
      await sendTelegram(`${header}${result.output.trim() || '(no output)'}`, { config: target });
      process.stdout.write('telegram: sent\n');
    } catch (error) {
      process.stdout.write(`telegram: not sent (${error.message})\n`);
    }
  }
  process.exit(result.status);
}

if (require.main === module) run();

module.exports = { childEnv, parseJobArgs, resolveScript, telegramTarget };
