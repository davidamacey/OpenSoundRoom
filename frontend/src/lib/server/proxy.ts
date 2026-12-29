// Provenance: adapted from OpenPapers' frontend/src/lib/server/proxy.ts (commit 18bf766).
import { ID } from '../ids';

/** What the browser may reach through the web server, and nothing else: the API stays on loopback. */
const MODEL = '[A-Za-z0-9][A-Za-z0-9._-]{0,99}';
const ALLOWED: [string, RegExp][] = [
  ['GET', new RegExp('^/v1/(operations|status|library/search)$')],
  ['POST', new RegExp('^/v1/jobs$')],
  ['GET', new RegExp(`^/v1/(jobs|outputs)/${ID}$`)],
  ['POST', new RegExp(`^/v1/jobs/${ID}/cancel$`)],
  ['POST', new RegExp('^/v1/drafts$')],
  ['GET', new RegExp(`^/v1/drafts/${ID}$`)],
  ['PATCH', new RegExp(`^/v1/drafts/${ID}$`)],
  ['DELETE', new RegExp(`^/v1/drafts/${ID}$`)],
  ['POST', new RegExp(`^/v1/drafts/${ID}/approve$`)],
  ['GET', new RegExp('^/api/(jobs|drafts|models|settings|storage)$')],
  ['GET', new RegExp(`^/api/jobs/${ID}$`)],
  ['DELETE', new RegExp(`^/api/jobs/${ID}$`)],
  ['GET', new RegExp(`^/api/models/${MODEL}/licence$`)],
  ['POST', new RegExp(`^/api/models/${MODEL}/(licence|download|download/cancel)$`)],
  ['PATCH', new RegExp('^/api/settings$')]
];

const APPROVAL = new RegExp(`^/v1/drafts/${ID}/approve$`);

/** What only a person on the page may do: its server adds the page key to these and nothing else. */
export function isApproval(pathname: string): boolean {
  return APPROVAL.test(pathname);
}

export function mayProxy(method: string, pathname: string): boolean {
  return ALLOWED.some(([allowed, path]) => allowed === method && path.test(pathname));
}

/**
 * The page has no sign-in and its server holds the API's token, so another site must not be able to
 * use it: neither by sending a change (the browser names its origin on those) nor by pointing its own
 * name at this address (then the host is not the one the page is served under).
 */
export function isForeign(
  method: string,
  origin: string | null,
  host: string | null,
  own: string
): boolean {
  if (host !== own) return true;
  if (method === 'GET' || method === 'HEAD' || origin === null) return false;
  return URL.parse(origin)?.host !== own;
}

/** Only the named headers cross the web server, in either direction. */
export function pick(from: Headers, names: readonly string[]): Headers {
  const sent = new Headers();
  for (const name of names) {
    const value = from.get(name);
    if (value) sent.set(name, value);
  }
  return sent;
}

export const FORWARDED = [
  'accept',
  'content-type',
  'content-length',
  'idempotency-key',
  'range',
  'if-range',
  'if-none-match'
] as const;

const RETURNED = [
  'content-type',
  'content-length',
  'content-range',
  'content-disposition',
  'accept-ranges',
  'etag',
  'last-modified',
  'retry-after'
] as const;

/** Pass an API answer to the browser as it is, streamed, with only the named headers. */
export function passOn(answer: Response): Response {
  const headers = pick(answer.headers, RETURNED);
  headers.set('cache-control', 'no-store');
  headers.set('x-content-type-options', 'nosniff');
  return new Response(answer.body, { status: answer.status, headers });
}
