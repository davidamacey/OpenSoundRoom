import { error, type RequestEvent } from '@sveltejs/kit';
import { callApi, pageKey, SEARCH_TIMEOUT_MS } from './api';
import { FORWARDED, isApproval, mayProxy, passOn, pick } from './proxy';

// Longer than the API's own limits, so that its message arrives first: a job may be waited for
// 120 seconds, a file takes as long as the line needs.
const TIMEOUTS_MS: [RegExp, number][] = [
  [/^\/v1\/outputs\//, 600_000],
  [/^\/v1\/jobs$/, 150_000],
  [/^\/v1\/library\/search$/, SEARCH_TIMEOUT_MS],
  [/./, 15_000]
];

/** Hand a request of the page to the API, if it is one the page may make. */
export async function forward(event: RequestEvent): Promise<Response> {
  const { pathname, search } = event.url;
  const { method, headers, body, signal } = event.request;
  if (!mayProxy(method, pathname)) error(404, 'There is nothing here.');
  const timeout = TIMEOUTS_MS.find(([path]) => path.test(pathname))![1];
  const sent = pick(headers, FORWARDED);
  if (isApproval(pathname)) {
    // A browser names its origin on every change, so a request without one is not from the page.
    if (URL.parse(headers.get('origin') ?? '')?.host !== event.url.host) {
      error(403, 'Only the app’s own page can approve.');
    }
    sent.set('x-opensoundroom-page', pageKey());
  }
  const answer = await callApi(pathname + search, {
    method,
    headers: sent,
    body,
    duplex: 'half',
    signal: AbortSignal.any([signal, AbortSignal.timeout(timeout)])
  });
  return passOn(answer);
}
