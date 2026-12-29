import { render } from 'svelte/server';
import { describe, expect, it, vi } from 'vitest';
import type { SoundDraft } from '#lib/api/types.ts';
import { draftOf, jobOf, musicModel, operationOf } from '#lib/testData.ts';
import Page from './+page.svelte';

vi.mock('$app/navigation', () => ({ invalidateAll: vi.fn() }));

const draw = (draft: SoundDraft | null) =>
  render(Page, {
    props: {
      data: { draft, operations: [operationOf('music', [musicModel])], problem: null }
    }
  } as never).body;

describe('the page of one draft', () => {
  it('lets a waiting draft be changed, approved or discarded, and links back to the chat', () => {
    const html = draw({ ...draftOf({}), chat_url: 'https://chat.example.test/c/1' });

    expect(html).toContain('Generate');
    expect(html).toContain('href="https://chat.example.test/c/1"');
    expect(html).toContain('Nothing is made until you press Generate');
    const text = html.replace(/<[^>]*>/g, '').replace(/\s+/g, ' ');
    expect(text).toContain('press Generate. Removed on');
  });

  it('shows the job under the same address once it is approved', () => {
    const html = draw({ ...draftOf({}), state: 'approved', job: jobOf({}) });

    expect(html).toContain('Waiting for a free graphics card');
    expect(html).not.toContain('Generate</button>');
    expect(html).not.toContain('Discard');
  });

  it('says so for a discarded draft and for one that is gone', () => {
    expect(draw({ ...draftOf({}), state: 'discarded' })).toContain('was discarded');
    expect(draw(null)).toContain('That draft is not here');
  });
});
