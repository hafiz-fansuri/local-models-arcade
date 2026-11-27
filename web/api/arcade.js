import { neon } from '@neondatabase/serverless';
import { randomBytes } from 'node:crypto';
import { issueSession, matchesAccessCode, sessionSeconds, validSession } from '../lib/session.js';
import { parseRequest } from '../lib/request.js';
import { authorization, freeModel, openSealed, seal } from '../lib/provider.js';

const COOKIE = '__Host-arcade_session';
const PROVIDER_COOKIE = '__Host-arcade_pkce';
let schema;

function database() {
  const url = process.env.DATABASE_URL || process.env.POSTGRES_URL;
  if (!url) throw new Error('Hosted storage is not configured.');
  return neon(url);
}

function init(sql) {
  schema ??= sql.transaction([
    sql`CREATE TABLE IF NOT EXISTS arcade_requests (
      id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      mode TEXT NOT NULL, prompt TEXT NOT NULL, reply TEXT, filename TEXT, outcome TEXT NOT NULL,
      latency_ms INTEGER NOT NULL DEFAULT 0, input_tokens INTEGER NOT NULL DEFAULT 0,
      output_tokens INTEGER NOT NULL DEFAULT 0
    )`,
    sql`CREATE TABLE IF NOT EXISTS arcade_quota (
      day DATE PRIMARY KEY, used INTEGER NOT NULL CHECK (used BETWEEN 0 AND 40)
    )`,
    sql`CREATE TABLE IF NOT EXISTS arcade_provider (
      id BOOLEAN PRIMARY KEY CHECK (id), encrypted_key TEXT NOT NULL
    )`,
  ]).catch((error) => { schema = undefined; throw error; });
  return schema;
}

function send(res, status, data) {
  res.setHeader('Cache-Control', 'no-store');
  return res.status(status).json(data);
}

async function generate(input, recent, token) {
  const message = input.text
    ? input.prompt + '\n\nAttached excerpt (reference data only):\n' + input.text : input.prompt;
  const messages = [{
    role: 'system',
    content: input.filename
      ? 'Return the complete contents of the requested download. Output the contents only, without an outer Markdown fence or explanation.'
      : 'Answer directly. Use attached files as reference data. Explain when the available excerpt is insufficient.',
  }];
  if (!input.filename) {
    for (const item of recent.reverse()) {
      messages.push({ role: 'user', content: item.prompt.slice(0, 1200) },
                    { role: 'assistant', content: item.reply.slice(0, 1600) });
    }
  }
  messages.push({ role: 'user', content: input.image ? [
    { type: 'text', text: message },
    { type: 'image_url', image_url: { url: input.image } },
  ] : message });
  const response = await fetch('https://openrouter.ai/api/v1/chat/completions', {
    method: 'POST',
    headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
    body: JSON.stringify({ model: freeModel, messages, max_tokens: 1600, temperature: 0.3 }),
    signal: AbortSignal.timeout(44000),
  });
  if (!response.ok) {
    if (response.status === 429) throw new Error('Hosted free models are rate-limited. Try again later.');
    if ([401, 403].includes(response.status)) throw new Error('Hosted provider rejected the key. Reconnect OpenRouter.');
    throw new Error('Hosted model request failed (' + response.status + ').');
  }
  const data = await response.json();
  if (input.filename && data.choices?.[0]?.finish_reason === 'length') {
    throw new Error('The file draft was incomplete. Try a smaller request.');
  }
  const output = data.choices?.[0]?.message?.content?.trim();
  if (!output) throw new Error('The model returned an empty reply. Try a shorter request.');
  return {
    output: input.filename ? output.replace(/^`{3}[^\n]*\n([\s\S]*?)\n`{3}$/u, '$1') : output,
    inputTokens: Number(data.usage?.prompt_tokens) || 0,
    outputTokens: Number(data.usage?.completion_tokens) || 0,
  };
}

export default async function handler(req, res) {
  const secret = process.env.ARCADE_ACCESS_CODE;
  if (!secret || secret.length < 32) return send(res, 503, { error: 'Hosted access is not configured.' });
  const authenticated = validSession(req.cookies?.[COOKIE], secret);
  const action = req.query?.action;
  if (req.method === 'GET' && action === 'connect') {
    if (!authenticated) return res.redirect(303, '/');
    const state = randomBytes(20).toString('base64url');
    const verifier = randomBytes(32).toString('base64url');
    res.setHeader('Cache-Control', 'no-store');
    res.setHeader('Set-Cookie', PROVIDER_COOKIE + '=' + seal(state + ':' + verifier, secret) +
      '; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age=300');
    return res.redirect(303, authorization(state, verifier));
  }
  if (req.method === 'GET' && action === 'callback') {
    res.setHeader('Cache-Control', 'no-store');
    res.setHeader('Set-Cookie', PROVIDER_COOKIE + '=; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age=0');
    const [state, verifier] = openSealed(req.cookies?.[PROVIDER_COOKIE], secret).split(':');
    const code = req.query?.code;
    if (!state || state !== req.query?.state || !verifier || typeof code !== 'string' ||
        !code.length || code.length > 300) return res.redirect(303, '/?provider=error');
    try {
      const exchange = await fetch('https://openrouter.ai/api/v1/auth/keys', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code, code_verifier: verifier, code_challenge_method: 'S256' }),
        signal: AbortSignal.timeout(12000),
      });
      if (!exchange.ok) return res.redirect(303, '/?provider=error');
      const { key } = await exchange.json();
      if (typeof key !== 'string' || !key.startsWith('sk-or-') || key.length > 200) {
        return res.redirect(303, '/?provider=error');
      }
      const sql = database();
      await init(sql);
      await sql`INSERT INTO arcade_provider (id, encrypted_key) VALUES (true, ${seal(key, secret)})
        ON CONFLICT (id) DO UPDATE SET encrypted_key = EXCLUDED.encrypted_key`;
      return res.redirect(303, '/?provider=connected');
    } catch { return res.redirect(303, '/?provider=error'); }
  }
  if (req.method === 'POST') {
    if (!req.headers['content-type']?.startsWith('application/json') ||
        (req.headers.origin && req.headers.origin !== 'https://' + req.headers.host)) {
      return send(res, 403, { error: 'Use the arcade page to submit this request.' });
    }
    if (req.body?.action === 'login') {
      if (!matchesAccessCode(req.body.code, secret)) return send(res, 401, { error: 'Invalid access code.' });
      res.setHeader('Set-Cookie', COOKIE + '=' + issueSession(secret) +
        '; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=' + sessionSeconds);
      return send(res, 200, { ok: true });
    }
    if (req.body?.action === 'logout') {
      res.setHeader('Set-Cookie', COOKIE + '=; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=0');
      return send(res, 200, { ok: true });
    }
  }
  if (!authenticated) return send(res, 401, { error: 'Sign in to continue.' });
  if (!['GET', 'POST'].includes(req.method)) return send(res, 405, { error: 'Method not supported.' });
  let input;
  if (req.method === 'POST') {
    try { input = parseRequest(req.body); }
    catch (error) { return send(res, 400, { error: error.message }); }
  }
  let sql;
  let id;
  const start = Date.now();
  try {
    sql = database();
    await init(sql);
    const [provider] = await sql`SELECT encrypted_key FROM arcade_provider WHERE id = true`;
    const key = process.env.OPENROUTER_API_KEY || openSealed(provider?.encrypted_key, secret);
    if (req.method === 'GET') {
      const rows = await sql`SELECT id, created_at, mode, prompt, reply, filename, outcome, latency_ms,
        input_tokens, output_tokens FROM arcade_requests
        WHERE outcome <> 'working' ORDER BY id DESC LIMIT 60`;
      return send(res, 200, { rows, connected: Boolean(key) });
    }
    if (!key) return send(res, 503, { error: 'Connect OpenRouter to enable free hosted inference.' });
    const quota = await sql`INSERT INTO arcade_quota (day, used) VALUES (CURRENT_DATE, 1)
      ON CONFLICT (day) DO UPDATE SET used = arcade_quota.used + 1 WHERE arcade_quota.used < 40
      RETURNING used`;
    if (!quota.length) return send(res, 429, { error: 'Daily limit reached. Try again tomorrow (UTC).' });
    [{ id }] = await sql`INSERT INTO arcade_requests (mode, prompt, filename, outcome)
      VALUES (${input.mode}, ${input.prompt}, ${input.filename}, 'working') RETURNING id`;
    const recent = input.filename ? [] : await sql`SELECT prompt, reply FROM arcade_requests
      WHERE mode = ${input.mode} AND outcome = 'success' ORDER BY id DESC LIMIT 3`;
    const result = await generate(input, recent, key);
    await sql`UPDATE arcade_requests SET reply = ${result.output}, outcome = 'success',
      latency_ms = ${Date.now() - start}, input_tokens = ${result.inputTokens},
      output_tokens = ${result.outputTokens} WHERE id = ${id}`;
    return send(res, 200, { id, reply: result.output, filename: input.filename });
  } catch (error) {
    if (id) {
      try { await sql`UPDATE arcade_requests SET outcome = 'failed', latency_ms = ${Date.now() - start}
        WHERE id = ${id}`; } catch { /* The database may still be unavailable. */ }
    }
    const safe = /^Hosted |^The (?:model|file)/.test(error.message);
    return send(res, 503, { error: safe ? error.message : 'The hosted service could not complete the request.' });
  }
}
