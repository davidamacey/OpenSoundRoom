import { redirect } from '@sveltejs/kit';
import type { Handle } from '@sveltejs/kit/hooks';
import { isForeign } from '#lib/server/proxy.ts';
import { COOKIE, sessionState } from '#lib/server/session.ts';

/** Passed on to the API by the routes below these: they answer a program, so no redirect. */
const PASSED_ON = /^\/(api|v1)\//;

const refusal = (status: number, text: string) => new Response(text, { status });

/** Refuse other sites and, when a passphrase is set, visitors who did not sign in. The health check
 * answers under any name and without either: monitors use the container's. */
export const handle: Handle = async ({ event, resolve }) => {
  const { method, headers } = event.request;
  const { pathname, search, origin, host } = event.url;
  if (pathname === '/healthz') return resolve(event);
  if (isForeign(method, headers.get('origin'), headers.get('host'), host)) {
    return refusal(403, `Open this page at ${origin} (the ORIGIN setting).`);
  }
  const session = await sessionState(event.cookies.get(COOKIE) ?? '');
  event.locals.signInRequired = session.required;
  if (!session.signed_in && pathname !== '/signin') {
    if (PASSED_ON.test(pathname) || (method !== 'GET' && method !== 'HEAD')) {
      return Response.json(
        { code: 'sign_in_required', message: 'Please sign in.', field: null },
        { status: 401 }
      );
    }
    redirect(303, `/signin?next=${encodeURIComponent(pathname + search)}`);
  }
  return resolve(event);
};
