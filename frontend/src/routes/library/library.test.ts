import { render } from 'svelte/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { LibraryItem } from '#lib/api/types.ts';
import { readApi } from '#lib/server/api.ts';
import { load } from './+page.server';
import Page from './+page.svelte';

vi.mock('#lib/server/api.ts', () => ({ readApi: vi.fn(), SEARCH_TIMEOUT_MS: 25_000 }));
vi.mock('$app/navigation', () => ({ goto: vi.fn() }));

const reads = vi.mocked(readApi);
const asked = () => reads.mock.calls.map(([path]) => path);
const open = (search: string) =>
  load({ url: new URL(`http://localhost/library${search}`) } as never) as never;

const item: LibraryItem = {
  source: 'openverse',
  item_id: '0192f0c1-1111-7333-8444-555566667777',
  title: 'Rain',
  creator: 'A. Person',
  page_url: 'https://commons.wikimedia.org/wiki/File:Rain.wav',
  preview_url: 'https://upload.wikimedia.org/audio/rain.wav',
  seconds: 12.5,
  bpm: null,
  licence: { id: 'CC-BY-NC-4.0', url: 'https://example.test/nc', home_use_only: true },
  attribution: '"Rain" by A. Person, CC BY-NC 4.0'
};

describe('the library page', () => {
  beforeEach(() => {
    reads.mockReset();
    reads.mockResolvedValue({ data: { items: [item], next_cursor: '2' }, problem: null });
  });

  it.each(['', '?q=', '?q=%20%20'])(
    'sends nothing before somebody searches (%s)',
    async (search) => {
      const data = await open(search);

      expect(reads).not.toHaveBeenCalled();
      const html = render(Page, { props: { data } } as never).body;
      expect(html).toContain('Your words are sent to');
    }
  );

  it('searches the chosen source and shows each item with its credit and licence', async () => {
    const data = await open('?q=rain&kind=sound_effect&source=freesound&other=1');

    expect(asked()).toEqual(['/v1/library/search?q=rain&kind=sound_effect&source=freesound']);
    // The API gives a library 20 seconds.
    expect(reads.mock.calls[0]![1]).toBeGreaterThan(20_000);
    const html = render(Page, { props: { data } } as never).body;
    expect(html).toContain('A. Person');
    expect(html).toContain('CC-BY-NC-4.0');
    expect(html).toContain('Home use only');
    expect(html).toMatch(/<audio[^>]*preload="none"/);
    expect(html).toContain('Add');
    expect(html).toContain('Show more');
  });

  it('does not put other values than the known ones into the request', async () => {
    await open('?q=rain&kind=nonsense&source=nonsense');

    expect(asked()).toEqual(['/v1/library/search?q=rain&kind=music&source=openverse']);
  });

  it('says why a search did not work', async () => {
    reads.mockResolvedValue({ data: null, problem: 'This library is switched off in Settings.' });

    const html = render(Page, { props: { data: await open('?q=rain') } } as never).body;

    expect(html).toContain('This library is switched off in Settings.');
  });
});
