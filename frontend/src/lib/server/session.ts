/** The optional sign-in: the API says whether this cookie's session is one of its own. */
import { error } from '@sveltejs/kit';
import type { SessionState } from '#lib/api/types.ts';
import { APP_NAME } from '#lib/app.ts';
import { callApi } from './api';

export const COOKIE = 'opensoundroom_session';

export async function sessionState(token: string): Promise<SessionState> {
  const answer = await callApi('/api/session', { headers: { 'x-opensoundroom-session': token } });
  // Without an answer nobody is let in: a passphrase may be set.
  if (!answer.ok) error(503, `${APP_NAME} cannot check the sign-in. Try again in a moment.`);
  return (await answer.json()) as SessionState;
}
