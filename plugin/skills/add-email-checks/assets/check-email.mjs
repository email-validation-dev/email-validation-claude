// Server only: it reads the secret key. Never import this file from code that runs in the browser.
import { EmailValidation } from '@email-validation/sdk';

const API = { us: 'https://api.email-validation.org', eu: 'https://api-eu.email-validation.org' };

/** `us` and `eu` count in any case, with spaces around. Null for any other value, a blank one too: nothing is sent then. */
function evRegion(value) {
  if (value === undefined) return 'us';
  const named = typeof value === 'string' ? value.trim().toLowerCase() : '';
  return named === 'us' || named === 'eu' ? named : null;
}

function client() {
  // only a variable that is not there means the default; an empty one is a mistake
  const region = evRegion(process.env.EV_REGION ?? 'us');
  if (region === null) throw new Error('EV_REGION must be us or eu');
  if (!process.env.EV_API_KEY) throw new Error('EV_API_KEY is not set');
  const local = process.env.EV_API_BASE; // for tests: a server on this computer
  if (local && !/^http:\/\/127\.0\.0\.1:\d+$/.test(local)) throw new Error('EV_API_BASE is for tests on 127.0.0.1');
  return new EmailValidation({
    apiKey: process.env.EV_API_KEY,
    baseUrl: local || API[region],
    timeoutMs: 10_000,
    maxRetries: 0, // the person at the form is waiting
  });
}

/** ok: false means "ask for another address". checked: false means nothing is known: never treat it as valid. */
export async function checkEmail(email) {
  let answer;
  try {
    answer = await client().validate(email, { timeout: 6 });
  } catch (error) {
    // our code or our own words; never the address, never the key
    console.error(
      `Email check skipped: ${error?.code ?? (error?.message?.startsWith('EV_') ? error.message : 'error')}`,
    );
    return { ok: true, checked: false };
  }
  const { status, reason, action, did_you_mean: suggestion, processed_at: checkedAt } = answer ?? {};
  const checked = action === 'send' || action === 'send_with_caution' || action === 'remove';
  return { ok: action !== 'remove', checked, status, reason, action, checkedAt, suggestion };
}
