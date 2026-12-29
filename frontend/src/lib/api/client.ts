/** Calls from the browser; the web server adds the token and passes them on. */
import type { Refusal } from './types';

export type Reply<T> =
  { ok: true; data: T } | { ok: false; status: number; message: string; field: string | null };

const UNREACHABLE = 'The server could not be reached. Try again.';

export async function send<T>(
  method: 'GET' | 'POST' | 'PATCH' | 'DELETE',
  path: string,
  body?: unknown,
  headers: Record<string, string> = {}
): Promise<Reply<T>> {
  const answer = await fetch(path, {
    method,
    headers: body === undefined ? headers : { 'content-type': 'application/json', ...headers },
    body: body === undefined ? undefined : JSON.stringify(body)
  }).catch(() => null);
  if (!answer) return { ok: false, status: 0, message: UNREACHABLE, field: null };
  const data: unknown = answer.status === 204 ? null : await answer.json().catch(() => undefined);
  if (answer.ok && data !== undefined) return { ok: true, data: data as T };
  const refusal = data as Partial<Refusal> | undefined;
  return {
    ok: false,
    status: answer.status,
    message: refusal?.message ?? UNREACHABLE,
    field: refusal?.field ?? null
  };
}
