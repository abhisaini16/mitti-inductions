'use strict';

function summaryLine(ok, text) {
  return `${ok ? '✅' : '❌'} ${text}`;
}

function writeResult(options, ok, summary, payload) {
  const line = summaryLine(ok, summary);
  if (options.json) {
    process.stdout.write(`${JSON.stringify({ ok, summary: line, ...payload }, null, 2)}\n`);
  } else if (payload && payload.text) {
    process.stdout.write(payload.text.endsWith('\n') ? payload.text : `${payload.text}\n`);
    process.stdout.write(`${line}\n`);
  } else {
    process.stdout.write(`${line}\n`);
  }
  return ok ? 0 : 1;
}

module.exports = { summaryLine, writeResult };
