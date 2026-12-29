// Provenance: adapted from OpenPapers' frontend/src/lib/server/api.ts (commit 18bf766).
import { readFileSync } from 'node:fs';
import { error } from '@sveltejs/kit';
import {
  OPENSOUNDROOM_API_TOKEN,
  OPENSOUNDROOM_API_TOKEN_FILE,
  OPENSOUNDROOM_API_URL,
  OPENSOUNDROOM_PAGE_TOKEN,
  OPENSOUNDROOM_PAGE_TOKEN_FILE
} from '$app/env/private';
import type { Refusal } from '#lib/api/types.ts';
import { APP_NAME } from '#lib/app.ts';

const TIMEOUT_MS = 10_000;
/** The API gives a library 20 seconds to answer; its own message should arrive first. */
export const SEARCH_TIMEOUT_MS = 25_000;
const SILENT = `${APP_NAME} is not answering. Try again in a moment.`;

let token: string | undefined;

function apiToken(): string {
  token ??=
    OPENSOUNDROOM_API_TOKEN ||
    readFileSync(OPENSOUNDROOM_API_TOKEN_FILE || '/run/secrets/api_token', 'utf-8').trim();
  return token;
}

let key: string | undefined;

/** The key that says a request is the page's own. Without its file nothing can be approved. */
export function pageKey(): string {
  try {
    key ??=
      OPENSOUNDROOM_PAGE_TOKEN ||
      readFileSync(OPENSOUNDROOM_PAGE_TOKEN_FILE || '/run/secrets/page_token', 'utf-8').trim();
  } catch {
    error(503, 'Approving is not set up: run the setup script again.');
  }
  return key;
}

/** Call the API with its token, which never reaches the browser. A 502 is thrown when it is silent. */
export function callApi(
  path: string,
  { headers, ...init }: RequestInit & { duplex?: 'half' } = {}
): Promise<Response> {
  const sent = new Headers(headers);
  sent.set('authorization', `Bearer ${apiToken()}`);
  return fetch(new URL(path, OPENSOUNDROOM_API_URL || 'http://127.0.0.1:5774'), {
    signal: AbortSignal.timeout(TIMEOUT_MS),
    ...init,
    headers: sent
  }).catch(() => error(502, SILENT));
}

export type Answer<T> = { data: T; problem: null } | { data: null; problem: string };

/** Read one answer for a page; a refusal becomes a sentence for the page to show. */
export async function readApi<T>(path: string, timeout = TIMEOUT_MS): Promise<Answer<T>> {
  const answer = await callApi(path, { signal: AbortSignal.timeout(timeout) }).catch(() => null);
  if (answer?.ok) return { data: (await answer.json()) as T, problem: null };
  // The status only: a path could hold what was searched for.
  console.error(`the API ${answer ? `answered ${answer.status}` : 'does not answer'}`);
  const body = (await answer?.json().catch(() => null)) as Refusal | null | undefined;
  return { data: null, problem: body?.message ?? SILENT };
}
