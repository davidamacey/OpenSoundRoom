import { describe, expect, it } from 'vitest';
import contract from '../../../../contracts/openapi.json';
import { isForeign, mayProxy, passOn, pick } from './proxy';

const id = '0192f0c1-2222-7333-8444-555566667777';

describe('mayProxy', () => {
  const routes = Object.entries(contract.paths).flatMap(([path, methods]) =>
    Object.keys(methods).map((method) => [
      method.toUpperCase(),
      path.replace(/\{(job|output|draft)_id\}/, id).replace('{model_id}', 'fake-music-1.5')
    ])
  );

  // The session routes are for the web server alone: it holds the visitor's token in a cookie.
  const forBrowsers = routes.filter(([, path]) => !/^\/(health|ready|api\/session)$/.test(path!));

  it.each(forBrowsers)('passes %s %s on', (method, path) => {
    expect(mayProxy(method!, path!)).toBe(true);
  });

  it.each([
    ['DELETE', '/v1/jobs'],
    ['GET', '/v1/jobs/x'],
    ['GET', `/v1/outputs/${id}/extra`],
    ['GET', '/api/models/..%2F..%2Fready/licence'],
    ['GET', '/openapi.json'],
    ['GET', '/api/session'],
    ['POST', '/api/session'],
    ['GET', '/ready']
  ])('refuses %s %s', (method, path) => {
    expect(mayProxy(method, path)).toBe(false);
  });
});

describe('isForeign', () => {
  const own = '127.0.0.1:5773';

  it.each([
    ['GET', null, own],
    ['GET', 'http://evil.example', own],
    ['POST', `http://${own}`, own],
    ['POST', null, own]
  ])('lets %s from %s to %s through', (method, origin, host) => {
    expect(isForeign(method, origin, host, own)).toBe(false);
  });

  it.each([
    ['POST', 'http://evil.example', own],
    ['POST', 'null', own],
    ['GET', null, 'evil.example:5773'],
    ['POST', 'http://evil.example:5773', 'evil.example:5773'],
    ['GET', null, null]
  ])('refuses %s from %s to %s', (method, origin, host) => {
    expect(isForeign(method, origin, host, own)).toBe(true);
  });
});

describe('headers', () => {
  it('copies only the named ones', () => {
    const from = new Headers({ range: 'bytes=0-1', cookie: 'a=b' });
    expect([...pick(from, ['range', 'etag'])]).toEqual([['range', 'bytes=0-1']]);
  });

  it('passes a part of a file on and lets nothing be stored', () => {
    const answer = new Response('RI', {
      status: 206,
      headers: { 'content-range': 'bytes 0-1/9', server: 'x' }
    });
    const passed = passOn(answer);
    expect(passed.status).toBe(206);
    expect(passed.headers.get('content-range')).toBe('bytes 0-1/9');
    expect(passed.headers.get('cache-control')).toBe('no-store');
    expect(passed.headers.has('server')).toBe(false);
  });
});
