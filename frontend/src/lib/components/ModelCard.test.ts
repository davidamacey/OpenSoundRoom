import { render } from 'svelte/server';
import { describe, expect, it } from 'vitest';
import type { ModelInfo } from '../api/types';
import { unaccepted } from '../testData';
import ModelCard from './ModelCard.svelte';

const nothing = () => {};
const draw = (model: ModelInfo) =>
  render(ModelCard, {
    props: { model, freeBytes: 500e9, onread: nothing, ondownload: nothing, oncancel: nothing }
  }).body;

/** The words of every button. */
const buttons = (html: string) =>
  [...html.matchAll(/<button[^>]*>([\s\S]*?)<\/button>/g)].map((match) =>
    match[1]!.replace(/<svg[\s\S]*?<\/svg>|<[^>]*>/g, '').trim()
  );

const accepted = {
  ...unaccepted,
  licence: { ...unaccepted.licence, accepted_at: '2026-12-26T20:00:00Z' }
};

describe('ModelCard', () => {
  it('cannot start a download before the licence is accepted', () => {
    expect(buttons(draw(unaccepted))).toEqual(['Read the licence']);
    expect(draw(unaccepted)).toContain('Home use only');
  });

  it('offers the download once it is accepted', () => {
    expect(buttons(draw(accepted))).toEqual(['Download']);
  });

  it('asks again when the licence of an installed model changed', () => {
    expect(buttons(draw({ ...unaccepted, installed: true }))).toEqual(['Read the licence']);
  });

  it('can cancel a download that waits or runs', () => {
    const download = { state: 'queued' as const, bytes_done: 0, bytes_total: 10e9 };
    const html = draw({ ...accepted, download });
    expect(html).toContain('Waiting to start');
    expect(buttons(html)).toEqual(['Cancel download']);
  });

  it('says why a download failed and offers to go on', () => {
    const download = {
      state: 'failed' as const,
      bytes_done: 5,
      bytes_total: 10e9,
      error: 'A file did not match its hash.'
    };
    const html = draw({ ...accepted, download });
    expect(html).toContain('A file did not match its hash.');
    expect(buttons(html)).toEqual(['Resume download']);
  });

  it('says that a download was cancelled', () => {
    const download = { state: 'cancelled' as const, bytes_done: 5, bytes_total: 10e9 };
    expect(draw({ ...accepted, download })).toContain('The download was cancelled.');
  });
});
