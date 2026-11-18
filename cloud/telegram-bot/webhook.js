'use strict';

// Telegram webhook for @Inductions_dimeo_bot — runs as the Cloud Run SERVICE `mitti-bot`
// (min instances 0). Two buttons, each starts one execution of the Cloud Run Job
// `mitti-induction`; the job posts its own result back to the chat that asked.
// Security: every request must carry Telegram's secret-token header (WEBHOOK_SECRET), and
// only the allowed chat (TELEGRAM_CHAT_ID, plus optional ALLOWED_CHAT_IDS) is served.
// Everything here is read-only on Mitti: no command submits or completes an induction.

const http = require('http');

const TOKEN = process.env.TELEGRAM_BOT_TOKEN;
const OWNER_CHAT = String(process.env.TELEGRAM_CHAT_ID || '').trim();
const WEBHOOK_SECRET = process.env.WEBHOOK_SECRET;
const PROJECT = process.env.GCP_PROJECT || 'cbr-automation-510513';
const REGION = process.env.GCP_REGION || 'australia-southeast1';
const JOB = process.env.MITTI_JOB || 'mitti-induction';
const ALLOWED = new Set([OWNER_CHAT, ...String(process.env.ALLOWED_CHAT_IDS || '').split(',').map((s) => s.trim())].filter(Boolean));

const ACTIONS = {
  audit: {
    label: 'Audit all cleaners',
    args: ['audit', '--logins', '/secrets/mitti-logins'],
    started: 'Started the audit of every cleaner login. It logs in one by one, so the result takes about 10–25 minutes.',
  },
  list: {
    label: 'List my inductions',
    args: ['list', '--login', 'Abhi'],
    started: 'Listing your inductions. The result follows in about a minute.',
  },
};

function actionFor(text) {
  const value = String(text || '').trim().toLowerCase();
  if (value === ACTIONS.audit.label.toLowerCase() || /^\/audit\b/.test(value)) return 'audit';
  if (value === ACTIONS.list.label.toLowerCase() || /^\/list\b/.test(value)) return 'list';
  return null;
}

const tg = (method, body) => fetch(`https://api.telegram.org/bot${TOKEN}/${method}`, {
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}),
}).then((r) => r.json()).catch((e) => console.error(method, 'failed', e.message));

function menu(chat) {
  return tg('sendMessage', {
    chat_id: chat,
    text: 'Mitti inductions (read-only). Tap a button:\n• Audit all cleaners — every cleaner login, which inductions are done or outstanding\n• List my inductions — your own account',
    reply_markup: {
      keyboard: [[{ text: ACTIONS.audit.label }], [{ text: ACTIONS.list.label }]],
      is_persistent: true,
      resize_keyboard: true,
    },
  });
}

async function gcpAccessToken() {
  const r = await fetch('http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token', { headers: { 'Metadata-Flavor': 'Google' } });
  return (await r.json()).access_token;
}

async function startJob(action, chat) {
  const token = await gcpAccessToken();
  const r = await fetch(`https://run.googleapis.com/v2/projects/${PROJECT}/locations/${REGION}/jobs/${JOB}:run`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ overrides: { containerOverrides: [{ args: ACTIONS[action].args, env: [{ name: 'REPLY_TO_CHAT_ID', value: String(chat) }] }] } }),
  });
  if (!r.ok) throw new Error(`run API ${r.status}: ${(await r.text()).slice(0, 200)}`);
}

async function handle(update) {
  const msg = update.message;
  if (!msg || !msg.chat) return;
  const chat = String(msg.chat.id);
  if (!ALLOWED.has(chat)) { console.log('ignored chat', chat); return; }
  const action = actionFor(msg.text);
  if (!action) { await menu(chat); return; }
  try {
    await startJob(action, chat);
    await tg('sendMessage', { chat_id: chat, text: `▶️ ${ACTIONS[action].started}` });
  } catch (e) {
    console.error(e);
    await tg('sendMessage', { chat_id: chat, text: `❌ Could not start "${ACTIONS[action].label}": ${e.message}` });
  }
}

function serve() {
  if (!TOKEN || !OWNER_CHAT || !WEBHOOK_SECRET) { console.error('TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID / WEBHOOK_SECRET missing'); process.exit(1); }
  http.createServer((req, res) => {
    if (req.method !== 'POST') { res.writeHead(200); res.end('mitti-bot ok'); return; }
    if (req.headers['x-telegram-bot-api-secret-token'] !== WEBHOOK_SECRET) { res.writeHead(403); res.end('no'); return; }
    let raw = '';
    req.on('data', (c) => { raw += c; if (raw.length > 1e6) req.destroy(); });
    req.on('end', async () => {
      try { await handle(JSON.parse(raw || '{}')); } catch (e) { console.error('update failed', e.message); }
      res.writeHead(200); res.end('ok');
    });
  }).listen(Number(process.env.PORT || 8080), () => console.log('mitti-bot listening'));
}

if (require.main === module) serve();

module.exports = { ACTIONS, actionFor };
