// Runs inside the n8n container. Reads .env from standard input, writes the logins and the filled-in workflows to /tmp/build.
// Prints the ids of the workflows that have everything they need. The others are loaded but stay switched off.
const fs = require('fs');
const env = {};
for (const line of fs.readFileSync(0, 'utf8').split(/\r?\n/)) {
  const m = line.match(/^([A-Z_]+)=(.*)$/);
  if (m) env[m[1]] = m[2].trim().replace(/^(["'])(.*)\1$/, '$2');
}
const settings = JSON.parse(fs.readFileSync('/setup/config/settings.json', 'utf8'));
for (const k in settings) if (Array.isArray(settings[k])) settings[k] = settings[k].join('\n');

const mailLogin = (host, port, secure) => ({ user: env.MAIL_USER, password: env.MAIL_PASSWORD, host, port: Number(port), secure });
const google = env.GOOGLE_KEY_JSON ? JSON.parse(env.GOOGLE_KEY_JSON) : null;
const logins = {
  postgres: ['LeadDatabase0001', true, { host: 'db', port: 5432, database: 'leads', user: 'leads', password: env.LEADS_DB_PASSWORD, ssl: 'disable', maxConnections: 10 }],
  anthropicApi: ['LeadClaude000001', env.ANTHROPIC_API_KEY, { apiKey: env.ANTHROPIC_API_KEY, url: 'https://api.anthropic.com' }],
  telegramApi: ['LeadTelegram0001', env.TELEGRAM_BOT_TOKEN, { accessToken: env.TELEGRAM_BOT_TOKEN, baseUrl: 'https://api.telegram.org' }],
  smtp: ['LeadSmtp00000001', env.SMTP_HOST, mailLogin(env.SMTP_HOST, env.SMTP_PORT, env.SMTP_PORT === '465')],
  imap: ['LeadImap00000001', env.IMAP_HOST, mailLogin(env.IMAP_HOST, env.IMAP_PORT, env.IMAP_PORT === '993')],
  crypto: ['LeadMetaSecret01', env.META_APP_SECRET, { hmacSecret: env.META_APP_SECRET }],
  facebookGraphApi: ['LeadMetaPage0001', env.META_PAGE_TOKEN, { accessToken: env.META_PAGE_TOKEN }],
  whatsAppApi: ['LeadWhatsApp0001', env.WHATSAPP_TOKEN, { accessToken: env.WHATSAPP_TOKEN, businessAccountId: env.WHATSAPP_ACCOUNT_ID }],
  googleApi: ['LeadGoogle000001', google, google && { region: 'global', email: google.client_email, privateKey: google.private_key }],
};
const loginFor = { postgres: 'postgres', telegram: 'telegramApi', emailSend: 'smtp', emailReadImap: 'imap', crypto: 'crypto',
  facebookGraphApi: 'facebookGraphApi', whatsApp: 'whatsAppApi', googleSheets: 'googleApi', httpRequest: 'anthropicApi' };
const optional = new Set(['whatsAppApi']);          // follow-ups work without it as long as nobody agreed to WhatsApp

const ready = [];
const out = '/tmp/build';
fs.rmSync(out, { recursive: true, force: true });
fs.mkdirSync(out + '/workflows', { recursive: true, mode: 0o700 });
fs.writeFileSync(out + '/logins.json', JSON.stringify(Object.entries(logins).filter(([, l]) => l[1])
  .map(([type, [id, , data]]) => ({ id, name: 'Lead engine: ' + type, type, data }))), { mode: 0o600 });
for (const file of fs.readdirSync('/setup/n8n').filter((f) => f.endsWith('.json')).sort()) {
  const w = JSON.parse(fs.readFileSync('/setup/n8n/' + file, 'utf8'));
  const missing = new Set();
  for (const n of w.nodes) {
    for (const a of n.parameters.assignments?.assignments ?? []) if (a.name in settings) a.value = settings[a.name];
    const type = loginFor[n.type.split('.').pop()];
    if (!type) continue;
    if (logins[type][1]) n.credentials = { [type]: { id: logins[type][0], name: 'Lead engine: ' + type } };
    else if (!optional.has(type)) missing.add(type);
  }
  fs.writeFileSync(`${out}/workflows/${w.id}.json`, JSON.stringify(w));
  if (missing.size) console.error(`  off: ${w.name} (not set in .env: ${[...missing].join(', ')})`);
  else ready.push(w.id);
}
// n8n switches a workflow on only after the workflows it calls
const first = ['LeadErrors000001', 'LeadAnswer000001'];
console.log([...first.filter((id) => ready.includes(id)), ...ready.filter((id) => !first.includes(id))].join('\n'));
