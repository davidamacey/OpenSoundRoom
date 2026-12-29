import { beforeEach, describe, expect, it, vi } from 'vitest';
import { sessionState } from '#lib/server/session.ts';
import { handle } from './hooks.server';

vi.mock('#lib/server/session.ts', () => ({ COOKIE: 'session', sessionState: vi.fn() }));

const HOST = '127.0.0.1:5773';
const state = vi.mocked(sessionState);
const resolve = vi.fn(() => Promise.resolve(new Response('page')));

const ask = async (path: string, method = 'GET') => {
  const url = new URL(`http://${HOST}${path}`);
  const headers = new Headers({ host: HOST, ...(method !== 'GET' && { origin: url.origin }) });
  const event = {
    url,
    request: new Request(url, { method, headers }),
    cookies: { get: () => 'a-token' },
    locals: {} as Record<string, unknown>
  };
  // `Request` drops a `host` header, so the event carries its own.
  event.request = { method, headers } as Request;
  try {
    const answer = await handle({ event, resolve } as never);
    return { status: answer.status, location: null, locals: event.locals };
  } catch (thrown) {
    const { status, location } = thrown as { status: number; location?: string };
    return { status, location: location ?? null, locals: event.locals };
  }
};

describe('a page that asks for a passphrase', () => {
  beforeEach(() => {
    resolve.mockClear();
    state.mockReset();
    state.mockResolvedValue({ required: true, signed_in: false });
  });

  it.each(['/', '/history?job=1', '/drafts/abc', '/settings'])(
    'sends a visitor to sign in first and back afterwards (%s)',
    async (path) => {
      expect(await ask(path)).toMatchObject({
        status: 303,
        location: `/signin?next=${encodeURIComponent(path)}`
      });
      expect(resolve).not.toHaveBeenCalled();
    }
  );

  it.each([
    ['GET', '/v1/outputs/1'],
    ['GET', '/api/jobs'],
    ['POST', '/v1/jobs'],
    ['POST', '/v1/drafts/1/approve'],
    ['POST', '/settings']
  ])('refuses %s %s with 401', async (method, path) => {
    expect((await ask(path, method)).status).toBe(401);
    expect(resolve).not.toHaveBeenCalled();
  });

  it.each(['/signin', '/healthz'])('lets %s through', async (path) => {
    expect((await ask(path)).status).toBe(200);
  });

  it('lets a signed-in visitor through and says that sign-in is on', async () => {
    state.mockResolvedValue({ required: true, signed_in: true });

    const answer = await ask('/history');

    expect(answer).toMatchObject({ status: 200, locals: { signInRequired: true } });
    expect(state).toHaveBeenCalledWith('a-token');
  });

  it('does not ask the API for the health check', async () => {
    await ask('/healthz');

    expect(state).not.toHaveBeenCalled();
  });
});
