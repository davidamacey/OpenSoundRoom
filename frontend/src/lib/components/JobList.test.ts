import { render } from 'svelte/server';
import { describe, expect, it } from 'vitest';
import type { HistoryJob } from '../api/types';
import { jobOf } from '../testData';
import JobList from './JobList.svelte';

const draw = (jobs: HistoryJob[]) =>
  render(JobList, { props: { jobs, empty: 'Make something.', onchange: () => {} } }).body;

describe('JobList', () => {
  it('has an empty state', () => {
    expect(draw([])).toContain('Make something.');
  });

  it('says why a job waits and offers to cancel it', () => {
    const html = draw([jobOf({})]);
    expect(html).toContain('Waiting for a free graphics card');
    expect(html).toContain('Cancel job');
    expect(html).not.toContain('<progress');
  });

  it('says what failed and offers nothing to cancel', () => {
    const html = draw([jobOf({ status: 'failed', error: 'The model stopped.' })]);
    expect(html).toContain('Failed');
    expect(html).toContain('The model stopped.');
    expect(html).not.toContain('Cancel job');
  });

  it('marks a cancelled job', () => {
    const html = draw([jobOf({ status: 'cancelled' })]);
    expect(html).toContain('Cancelled');
    expect(html).not.toContain('Cancel job');
  });

  it('offers delete only for an ended job and only where the page can delete', () => {
    const jobs = [jobOf({ status: 'succeeded' })];
    const deletable = render(JobList, {
      props: { jobs, empty: '', onchange: () => {}, ondelete: () => {} }
    }).body;
    expect(deletable).toContain('Delete');
    expect(draw(jobs)).not.toContain('Delete');
    const running = render(JobList, {
      props: { jobs: [jobOf({})], empty: '', onchange: () => {}, ondelete: () => {} }
    }).body;
    expect(running).not.toContain('Delete');
  });

  it('has the player read each file, so its length shows before it is played', () => {
    const html = draw([
      jobOf({
        status: 'succeeded',
        outputs: [
          {
            id: 'a',
            schema: 'opensuite.media-output/1',
            kind: 'music',
            links: { ui: '/history?job=a', content: '/v1/outputs/a' },
            url: '/v1/outputs/a',
            asset: 'x',
            media_type: 'audio/flac',
            bytes: 1,
            measured: {
              seconds: 5,
              sample_rate: 48000,
              channels: 1,
              loudness_lufs: -14,
              peak_dbtp: -1.5
            },
            origin: {
              type: 'generated',
              model: 'm',
              revision: 'r',
              seed: 1,
              prompt: 'Rain',
              asked: { seconds: 5 },
              licence: { id: 'MIT', url: 'https://example.test/mit', home_use_only: false }
            }
          }
        ]
      })
    ]);
    expect(html).toContain('preload="metadata"');
  });
});

describe('an import', () => {
  it('is named after what was imported', () => {
    const job = jobOf({
      operation: 'library_import',
      status: 'succeeded',
      params: { source: 'openverse', item_id: '7', kind: 'music' },
      outputs: [
        {
          schema: 'opensuite.media-output/1',
          kind: 'music',
          links: { ui: '/history?job=1', content: '/v1/outputs/1' },
          id: '0192f0c1-1111-7333-8444-555566667777',
          asset: 'a'.repeat(64),
          url: '/v1/outputs/0192f0c1-1111-7333-8444-555566667777',
          media_type: 'audio/mpeg',
          bytes: 10,
          origin: {
            type: 'library',
            source: 'openverse',
            item_id: '7',
            title: 'Rain on tin',
            creator: null,
            page_url: 'https://example.test/7',
            licence: { id: 'CC0-1.0', url: 'https://example.test/l', home_use_only: false },
            attribution: '"Rain on tin", CC0',
            preview: true,
            bpm: null
          },
          measured: {
            seconds: 1,
            sample_rate: 44100,
            channels: 2,
            loudness_lufs: null,
            peak_dbtp: null
          }
        }
      ]
    });

    const html = render(JobList, { props: { jobs: [job], empty: '', onchange: () => {} } }).body;

    expect(html).toContain('>Rain on tin</h3>');
  });
});
