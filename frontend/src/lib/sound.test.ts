import type { MusicParams } from './api/types';
import { describe, expect, it } from 'vitest';
import type { Operation, OperationModel } from './api/types';
import {
  buildRequest,
  chosenModel,
  defaultSeconds,
  emptyDraft,
  editedParams,
  valuesOf
} from './sound';
import { effectsModel, musicModel } from './testData';

const full = {
  ...emptyDraft(),
  prompt: ' rain ',
  bpm: 120,
  key: 'F# minor',
  lyrics: 'la la',
  seed: 3
};

describe('buildRequest', () => {
  it('sends a tempo, a key and lyrics to a model that takes them', () => {
    expect(buildRequest('music', full, musicModel).params).toMatchObject({
      prompt: 'rain',
      bpm: 120,
      key: 'F# minor',
      lyrics: 'la la',
      instrumental: false,
      seed: 3
    });
  });

  it('sends nothing a model lacks', () => {
    const plain: OperationModel = {
      ...musicModel,
      limits: { ...musicModel.limits, bpm: null, accepts: [] }
    };
    expect(Object.keys(buildRequest('music', full, plain).params).sort()).toEqual(
      ['count', 'format', 'instrumental', 'model', 'prompt', 'seconds'].sort()
    );
  });

  it('keeps music without lyrics instrumental', () => {
    const params = buildRequest('music', { ...full, lyrics: '  ' }, musicModel).params;
    expect(params).toMatchObject({ instrumental: true });
    expect(params).not.toHaveProperty('lyrics');
  });

  it('never sends music fields with an effect', () => {
    const params = buildRequest('sound_effect', full, musicModel).params;
    expect(params).not.toHaveProperty('bpm');
    expect(params).not.toHaveProperty('instrumental');
  });
});

describe('the model and its length', () => {
  const operation = (models: OperationModel[]) => ({ models }) as Operation;

  it('takes a ready model over a default that is not', () => {
    const off = { ...musicModel, id: 'off', ready: false };
    const on = { ...musicModel, id: 'on', default: false };
    expect(chosenModel(operation([off, on]), '')?.id).toBe('on');
    expect(chosenModel(operation([off, on]), 'off')?.id).toBe('off');
    expect(chosenModel(operation([]), '')).toBeUndefined();
  });

  it('keeps the default length inside the limits', () => {
    expect(defaultSeconds('music', musicModel)).toBe(30);
    expect(defaultSeconds('sound_effect', effectsModel)).toBe(5);
    const short = { ...effectsModel, limits: { ...effectsModel.limits, max_seconds: 3 } };
    expect(defaultSeconds('sound_effect', short)).toBe(3);
  });
});

describe('editing a draft', () => {
  const stored: MusicParams = {
    prompt: 'a slow waltz',
    seconds: 45,
    model: musicModel.id,
    count: 2,
    format: 'wav',
    bpm: 96,
    key: 'F# minor',
    seed: 7,
    lyrics: null,
    instrumental: false,
    loudness_lufs: -18
  };

  it('gives the stored options back unchanged, those the form lacks included', () => {
    expect(editedParams('music', stored, valuesOf(stored), musicModel)).toEqual({
      prompt: 'a slow waltz',
      seconds: 45,
      model: musicModel.id,
      count: 2,
      format: 'wav',
      bpm: 96,
      key: 'F# minor',
      seed: 7,
      instrumental: false,
      loudness_lufs: -18
    });
  });

  it('sends what was changed', () => {
    const values = { ...valuesOf(stored), bpm: 120, lyrics: 'la' };

    expect(editedParams('music', stored, values, musicModel)).toMatchObject({
      bpm: 120,
      lyrics: 'la',
      instrumental: false
    });
  });
});
