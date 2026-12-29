import { render } from 'svelte/server';
import { describe, expect, it } from 'vitest';
import { emptyDraft } from '../sound';
import { effectsModel, musicModel, operationOf } from '../testData';
import MakeForm from './MakeForm.svelte';

const draw = (operation: ReturnType<typeof operationOf>) =>
  render(MakeForm, { props: { operation, draft: emptyDraft(), onsubmit: () => {} } }).body;

const names = (html: string) =>
  [...html.matchAll(/ name="([a-z]+)"/g)].map((match) => match[1]).sort();

describe('MakeForm', () => {
  it('draws tempo, key and lyrics for a model that takes them', () => {
    expect(names(draw(operationOf('music', [musicModel])))).toEqual(
      expect.arrayContaining(['bpm', 'key', 'lyrics', 'seed'])
    );
  });

  it('does not draw a control the model lacks', () => {
    const plain = { ...musicModel, limits: { ...musicModel.limits, bpm: null, accepts: [] } };
    expect(names(draw(operationOf('music', [plain])))).toEqual(
      ['count', 'format', 'model', 'prompt', 'seconds'].sort()
    );
    expect(names(draw(operationOf('sound_effect', [effectsModel])))).not.toContain('bpm');
  });

  it('says why a model is not ready and does not offer to make', () => {
    const off = { ...musicModel, ready: false, reason: 'not downloaded' };
    const html = draw(operationOf('music', [off]));
    expect(html).toContain('not downloaded');
    expect(html).toContain('aria-disabled="true"');
  });

  it('says so when there is no model', () => {
    expect(draw(operationOf('music', []))).toContain('There is no model for this yet.');
  });
});
