import { beforeEach, describe, expect, it, vi } from 'vitest';
import { callApi } from './api';
import { forward } from './forward';

vi.mock('./api', () => ({
  callApi: vi.fn(() => Promise.resolve(new Response('{}'))),
  pageKey: () => 'the-page-key',
  SEARCH_TIMEOUT_MS: 25_000
}));

const HOST = 'http://127.0.0.1:5773';
const ID = '0192f0c1-2222-7333-8444-555566667777';
const APPROVE = `/v1/drafts/${ID}/approve`;
const called = vi.mocked(callApi);

const event = (method: string, path: string, headers: Record<string, string> = {}) =>
  ({
    url: new URL(HOST + path),
    request: new Request(HOST + path, {
      method,
      headers,
      ...(method !== 'GET' && { body: '{}' })
    })
  }) as never;

const sentKey = () => new Headers(called.mock.calls[0]![1]!.headers).get('x-opensoundroom-page');

describe('approving a draft', () => {
  beforeEach(() => called.mockClear());

  it('carries the page key when the page itself asks', async () => {
    await forward(event('POST', APPROVE, { origin: HOST }));

    expect(sentKey()).toBe('the-page-key');
  });

  it.each<Record<string, string>>([{}, { origin: 'http://elsewhere.test' }, { origin: 'null' }])(
    'is refused for a request that is not from the page (%o)',
    async (headers: Record<string, string>) => {
      await expect(forward(event('POST', APPROVE, headers))).rejects.toMatchObject({
        status: 403
      });
      expect(called).not.toHaveBeenCalled();
    }
  );

  it.each([
    ['POST', '/v1/drafts'],
    ['PATCH', `/v1/drafts/${ID}`],
    ['POST', '/v1/jobs']
  ])('sends the key with nothing else (%s %s), whatever the caller sends', async (method, path) => {
    await forward(event(method, path, { origin: HOST, 'x-opensoundroom-page': 'guess' }));

    expect(sentKey()).toBeNull();
  });
});

describe('a library search', () => {
  it('is given longer than the API gives the library', async () => {
    const timeout = vi.spyOn(AbortSignal, 'timeout');

    await forward(event('GET', '/v1/library/search?q=rain'));

    expect(timeout.mock.calls[0]![0]).toBeGreaterThan(20_000);
    timeout.mockRestore();
  });
});
