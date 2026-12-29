import { render } from 'svelte/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { readApi } from '#lib/server/api.ts';
import { draftOf, jobOf } from '#lib/testData.ts';
import { load } from './+page.server';
import Page from './+page.svelte';

vi.mock('#lib/server/api.ts', () => ({ readApi: vi.fn() }));

const ID = '0192f0c1-2222-7333-8444-555566667777';
const reads = vi.mocked(readApi);

const open = (search: string) =>
  load({ url: new URL(`http://page.test/history${search}`) } as never) as Promise<
    Record<string, unknown>
  >;
const asked = () => reads.mock.calls.map(([path]) => path);

describe('a link to one job', () => {
  beforeEach(() => {
    reads.mockReset();
    reads.mockImplementation((path: string) =>
      Promise.resolve(
        path === `/api/jobs/${ID}`
          ? { data: jobOf({ job_id: ID }) as never, problem: null }
          : { data: { items: [], next_cursor: null } as never, problem: null }
      )
    );
  });

  it('reads that job beside the list, which keeps its own filters', async () => {
    const data = await open(`?job=${ID}&status=queued`);

    expect(asked()).toContain(`/api/jobs/${ID}`);
    expect(asked()).toContain('/api/jobs?status=queued');
    expect(data.linked).toMatchObject({ job_id: ID });
    expect(data.missing).toBe(false);
  });

  it('asks nothing for an address that is no job id', async () => {
    const data = await open('?job=..%2Fsettings');

    expect(asked()).toEqual(['/api/jobs?']);
    expect(data.linked).toBeNull();
    expect(data.missing).toBe(true);
  });

  const draw = (linked: ReturnType<typeof jobOf> | null, missing: boolean) =>
    render(Page, {
      props: {
        data: {
          filter: { operation: '', status: '' },
          query: '',
          jobs: [],
          cursor: null,
          tab: 'jobs',
          drafts: [],
          draftCursor: null,
          linked,
          missing,
          problem: null
        }
      }
    } as never).body;

  it('shows the job it names at the top', () => {
    const html = draw(jobOf({ job_id: ID }), false);

    expect(html).toContain('The job you opened');
    expect(html).toContain('Waiting for a free graphics card');
  });

  it('says so when the job is gone', () => {
    expect(draw(null, true)).toContain('That job is not here');
    expect(draw(null, false)).not.toContain('That job is not here');
  });
});

describe('the drafts that wait', () => {
  beforeEach(() => {
    reads.mockReset();
    reads.mockResolvedValue({ data: { items: [draftOf({})], next_cursor: null }, problem: null });
  });

  it('are read on their own tab and listed with a link to each', async () => {
    const data = await open('?tab=drafts');

    expect(asked()).toEqual(['/api/drafts']);
    const html = render(Page, { props: { data } } as never).body;
    expect(html).toContain('a slow waltz');
    expect(html).toContain('href="/drafts/0192f0c1-2222-7333-8444-555566667778"');
  });
});
