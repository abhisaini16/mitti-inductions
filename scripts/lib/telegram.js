'use strict';

const https = require('https');

function telegramConfig(env = process.env) {
  const token = env.TELEGRAM_BOT_TOKEN;
  const chatId = env.TELEGRAM_CHAT_ID;
  if (!token || !chatId) return null;
  return { token, chatId };
}

function defaultPost(config, text) {
  const chunks = splitText(text, 4000);
  return chunks.reduce((chain, chunk) => chain.then(() => postOnce(config, chunk)), Promise.resolve());
}

function postOnce(config, text) {
  const body = JSON.stringify({ chat_id: config.chatId, text });
  return new Promise((resolve, reject) => {
    const request = https.request({
      hostname: 'api.telegram.org',
      path: `/bot${config.token}/sendMessage`,
      method: 'POST',
      headers: {
        'content-type': 'application/json',
        'content-length': Buffer.byteLength(body),
      },
    }, (response) => {
      response.on('data', () => {});
      response.on('end', () => {
        if (response.statusCode >= 200 && response.statusCode < 300) resolve();
        else reject(new Error(`Telegram send failed with HTTP ${response.statusCode}`));
      });
    });
    request.on('error', () => reject(new Error('Telegram send failed')));
    request.write(body);
    request.end();
  });
}

function splitText(text, limit) {
  const chunks = [];
  let rest = String(text);
  while (rest.length > limit) {
    chunks.push(rest.slice(0, limit));
    rest = rest.slice(limit);
  }
  if (rest) chunks.push(rest);
  return chunks.length ? chunks : [''];
}

async function sendTelegram(text, options = {}) {
  const config = options.config === undefined ? telegramConfig(options.env) : options.config;
  if (!config) return { sent: false, skipped: true };
  const post = options.post || defaultPost;
  await post(config, text);
  return { sent: true, skipped: false };
}

module.exports = {
  sendTelegram,
  telegramConfig,
};
