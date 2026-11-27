import { createCipheriv, createDecipheriv, createHash, createHmac, randomBytes } from 'node:crypto';

export const publicOrigin = 'https://local-models-arcade.vercel.app';
export const freeModel = 'openrouter/free';

function secretKey(secret) {
  return createHmac('sha256', secret).update('arcade/provider/v1').digest();
}

export function seal(value, secret) {
  const nonce = randomBytes(12);
  const cipher = createCipheriv('aes-256-gcm', secretKey(secret), nonce);
  const body = Buffer.concat([cipher.update(value, 'utf8'), cipher.final()]);
  return Buffer.concat([nonce, cipher.getAuthTag(), body]).toString('base64url');
}

export function openSealed(envelope, secret) {
  if (typeof envelope !== 'string' || !envelope || envelope.length > 700) return '';
  try {
    const raw = Buffer.from(envelope, 'base64url');
    const cipher = createDecipheriv('aes-256-gcm', secretKey(secret), raw.subarray(0, 12));
    cipher.setAuthTag(raw.subarray(12, 28));
    return Buffer.concat([cipher.update(raw.subarray(28)), cipher.final()]).toString('utf8');
  } catch { return ''; }
}

export function authorization(state, verifier) {
  const callback = new URL('/api/arcade?action=callback', publicOrigin);
  callback.searchParams.set('state', state);
  const url = new URL('https://openrouter.ai/auth');
  url.searchParams.set('callback_url', callback.href);
  url.searchParams.set('code_challenge', createHash('sha256').update(verifier).digest('base64url'));
  url.searchParams.set('code_challenge_method', 'S256');
  return url.href;
}
