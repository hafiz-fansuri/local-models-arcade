import { createHmac, createHash, timingSafeEqual } from 'node:crypto';

export const sessionSeconds = 8 * 60 * 60;
const digest = (text) => createHash('sha256').update(text).digest();

export function matchesAccessCode(value, secret) {
  return typeof value === 'string' && value.length <= 128 &&
    typeof secret === 'string' && secret.length >= 32 &&
    timingSafeEqual(digest(value), digest(secret));
}

export function issueSession(secret, now = Date.now()) {
  const expiry = String(Math.floor(now / 1000) + sessionSeconds);
  return expiry + '.' + createHmac('sha256', secret).update(expiry).digest('hex');
}

export function validSession(value, secret, now = Date.now()) {
  if (!secret || typeof value !== 'string' || !/^\d{10}\.[a-f0-9]{64}$/.test(value)) return false;
  const [expiry, signature] = value.split('.');
  const remaining = Number(expiry) - Math.floor(now / 1000);
  if (remaining < 1 || remaining > sessionSeconds) return false;
  const expected = createHmac('sha256', secret).update(expiry).digest();
  return timingSafeEqual(Buffer.from(signature, 'hex'), expected);
}
