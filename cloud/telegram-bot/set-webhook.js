'use strict';
// One-time setup: TELEGRAM_BOT_TOKEN=... WEBHOOK_SECRET=... node cloud/telegram-bot/set-webhook.js <service-url>
// Points @Inductions_dimeo_bot at the mitti-bot service and registers its slash commands.
// Read the token and secret from Secret Manager into env; never pass them on the command line.
const url = process.argv[2];
const { TELEGRAM_BOT_TOKEN: TOKEN, WEBHOOK_SECRET: SECRET } = process.env;
if (!url || !TOKEN || !SECRET) { console.error('Usage: TELEGRAM_BOT_TOKEN=.. WEBHOOK_SECRET=.. node set-webhook.js <service-url>'); process.exit(2); }
const call = (method, body) => fetch(`https://api.telegram.org/bot${TOKEN}/${method}`, {
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
}).then((r) => r.json());
(async () => {
  console.log('setWebhook', JSON.stringify(await call('setWebhook', { url, secret_token: SECRET, allowed_updates: ['message'], drop_pending_updates: false })));
  console.log('setMyCommands', JSON.stringify(await call('setMyCommands', { commands: [
    { command: 'audit', description: 'Audit all cleaners (read-only)' },
    { command: 'list', description: 'List my inductions' },
    { command: 'menu', description: 'Show the buttons' },
  ] })));
})();
