import { fail, redirect } from '@sveltejs/kit';
import type { Refusal, SessionStarted } from '#lib/api/types.ts';
import { callApi } from '#lib/server/api.ts';
import { COOKIE, sessionState } from '#lib/server/session.ts';
import type { Actions, PageServerLoad } from './$types';

const HERE = 'http://page.invalid';

/** A path of this page to go on to. Anything a browser would read as another site is "/". */
function nextPage(wanted: unknown): string {
  if (typeof wanted !== 'string' || !wanted.startsWith('/')) return '/';
  const url = URL.parse(wanted, HERE);
  if (url?.origin !== HERE || url.pathname === '/signin') return '/';
  return url.pathname + url.search;
}

export const load: PageServerLoad = async ({ url, cookies }) => {
  const next = nextPage(url.searchParams.get('next'));
  if ((await sessionState(cookies.get(COOKIE) ?? '')).signed_in) redirect(303, next);
  return { next };
};

export const actions = {
  signin: async ({ request, cookies, url, getClientAddress }) => {
    const form = await request.formData();
    const answer = await callApi('/api/session', {
      method: 'POST',
      headers: {
        'content-type': 'application/json',
        'x-opensoundroom-client': getClientAddress()
      },
      body: JSON.stringify({ passphrase: String(form.get('passphrase') ?? '') })
    });
    if (!answer.ok) {
      const refusal = (await answer.json().catch(() => null)) as Refusal | null;
      // The action's address has no `next`: the page to go on to is handed back with the refusal.
      return fail(answer.status, {
        message: refusal?.message ?? 'Sign-in did not work.',
        next: nextPage(form.get('next'))
      });
    }
    const session = (await answer.json()) as SessionStarted;
    cookies.set(COOKIE, session.token, {
      path: '/',
      httpOnly: true,
      sameSite: 'lax',
      // A home network is often plain HTTP; the page's own address says which it is.
      secure: url.protocol === 'https:',
      maxAge: session.max_age_s
    });
    redirect(303, nextPage(form.get('next')));
  },
  signout: async ({ cookies }) => {
    await callApi('/api/session', {
      method: 'DELETE',
      headers: { 'x-opensoundroom-session': cookies.get(COOKIE) ?? '' }
    });
    cookies.delete(COOKIE, { path: '/' });
    redirect(303, '/signin');
  }
} satisfies Actions;
