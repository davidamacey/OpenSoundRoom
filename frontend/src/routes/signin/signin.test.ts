import { render } from 'svelte/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { callApi } from '#lib/server/api.ts';
import { actions, load } from './+page.server';
import Page from './+page.svelte';

vi.mock('#lib/server/api.ts', () => ({ callApi: vi.fn() }));

const called = vi.mocked(callApi);
const answer = (status: number, body: unknown = null) =>
  called.mockResolvedValue(new Response(status === 204 ? null : JSON.stringify(body), { status }));

const form = (fields: Record<string, string>, protocol = 'http:') => {
  const data = new FormData();
  for (const [name, value] of Object.entries(fields)) data.set(name, value);
  return {
    url: new URL(`${protocol}//box.test/signin`),
    request: { formData: () => Promise.resolve(data) },
    cookies: { get: vi.fn(() => 'old'), set: vi.fn(), delete: vi.fn() },
    getClientAddress: () => '192.0.2.7'
  };
};

const thrown = async (work: unknown) => {
  try {
    return { returned: await work };
  } catch (error) {
    return error as { status: number; location: string };
  }
};

describe('signing in', () => {
  beforeEach(() => called.mockReset());

  it('keeps the session in a cookie that scripts cannot read and goes on', async () => {
    answer(200, { token: 'the-session', max_age_s: 60 });
    const event = form({ passphrase: 'a horse', next: '/drafts/1?a=b' });

    const result = await thrown(actions.signin(event as never));

    expect(result).toMatchObject({ status: 303, location: '/drafts/1?a=b' });
    expect(event.cookies.set).toHaveBeenCalledWith('opensoundroom_session', 'the-session', {
      path: '/',
      httpOnly: true,
      sameSite: 'lax',
      secure: false,
      maxAge: 60
    });
    const [path, init] = called.mock.calls[0]!;
    expect(path).toBe('/api/session');
    expect(new Headers(init!.headers).get('x-opensoundroom-client')).toBe('192.0.2.7');
  });

  it('marks the cookie secure on https', async () => {
    answer(200, { token: 't', max_age_s: 60 });
    const event = form({ passphrase: 'a horse' }, 'https:');

    await thrown(actions.signin(event as never));

    expect(event.cookies.set.mock.calls[0]![2]).toMatchObject({ secure: true });
  });

  it.each([
    '//evil.test',
    '/\\evil.test',
    '/\t/evil.test',
    'https://evil.test/',
    'evil',
    '/signin',
    ''
  ])('never goes on to another site (%j)', async (next) => {
    answer(200, { token: 't', max_age_s: 60 });

    const result = await thrown(actions.signin(form({ passphrase: 'a horse', next }) as never));

    expect(result).toMatchObject({ location: '/' });
  });

  it('shows the refusal and sets no cookie', async () => {
    answer(401, { code: 'wrong_passphrase', message: 'That is not the passphrase.' });
    const event = form({ passphrase: 'wrong' });

    const result = await actions.signin(event as never);

    expect(result).toMatchObject({
      status: 401,
      data: { message: 'That is not the passphrase.' }
    });
    expect(event.cookies.set).not.toHaveBeenCalled();
  });

  it('still knows where to go after a wrong passphrase', async () => {
    answer(401, { code: 'wrong_passphrase', message: 'That is not the passphrase.' });

    const result = await actions.signin(form({ passphrase: 'wrong', next: '/drafts/1' }) as never);

    expect(result).toMatchObject({ data: { next: '/drafts/1' } });
    // The action's address has no `next`, so the reloaded page's own data says "/".
    const props = { data: { next: '/' }, form: (result as { data: unknown }).data };
    expect(render(Page, { props } as never).body).toContain('value="/drafts/1"');
  });

  it('ends the session on sign out', async () => {
    answer(204);
    const event = form({});

    const result = await thrown(actions.signout(event as never));

    expect(result).toMatchObject({ status: 303, location: '/signin' });
    expect(new Headers(called.mock.calls[0]![1]!.headers).get('x-opensoundroom-session')).toBe(
      'old'
    );
    expect(event.cookies.delete).toHaveBeenCalledWith('opensoundroom_session', { path: '/' });
  });

  it('is skipped by a visitor who needs none', async () => {
    answer(200, { required: false, signed_in: true });
    const url = new URL('http://box.test/signin');

    const result = await thrown(load({ url, cookies: { get: () => undefined } } as never));

    expect(result).toMatchObject({ status: 303, location: '/' });
  });

  it('asks for the passphrase', () => {
    const html = render(Page, { props: { data: { next: '/history' }, form: null } } as never).body;

    expect(html).toContain('type="password"');
    expect(html).toContain('value="/history"');
  });
});
