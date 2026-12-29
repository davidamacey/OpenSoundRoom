/** What the Make form draws and sends, from the chosen model's limits. */
import type {
  AudioFormat,
  MusicParams,
  MusicRequest,
  Operation,
  OperationModel,
  SoundEffectRequest,
  SoundOperation
} from './api/types';

export interface Draft {
  prompt: string;
  /** Empty: the default model. */
  model: string;
  seconds: number | null;
  count: number;
  format: AudioFormat;
  bpm: number | null;
  key: string;
  lyrics: string;
  seed: number | null;
}

export function emptyDraft(): Draft {
  return {
    prompt: '',
    model: '',
    seconds: null,
    count: 1,
    format: 'flac',
    bpm: null,
    key: '',
    lyrics: '',
    seed: null
  };
}

export const KEYS = ['C', 'C#', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B'].flatMap(
  (root) => [`${root} major`, `${root} minor`]
);

export function chosenModel(operation: Operation, wanted: string): OperationModel | undefined {
  const { models } = operation;
  return (
    models.find((model) => model.id === wanted) ??
    models.find((model) => model.default && model.ready) ??
    models.find((model) => model.ready) ??
    models[0]
  );
}

export function defaultSeconds(operation: SoundOperation, model: OperationModel): number {
  const { min_seconds, max_seconds } = model.limits;
  return Math.min(Math.max(operation === 'music' ? 30 : 5, min_seconds), max_seconds);
}

/** A control the model lacks is neither drawn nor sent. */
export function controlsFor(model: OperationModel) {
  const { accepts, bpm } = model.limits;
  return {
    bpm: accepts.includes('bpm') ? (bpm ?? null) : null,
    key: accepts.includes('key'),
    lyrics: accepts.includes('lyrics'),
    seed: accepts.includes('seed')
  };
}

export function buildRequest(
  operation: SoundOperation,
  draft: Draft,
  model: OperationModel
): MusicRequest | SoundEffectRequest {
  const has = controlsFor(model);
  const params = {
    prompt: draft.prompt.trim(),
    seconds: draft.seconds ?? defaultSeconds(operation, model),
    model: model.id,
    count: draft.count,
    format: draft.format,
    ...(has.seed && draft.seed !== null && { seed: draft.seed })
  };
  if (operation === 'sound_effect') return { operation, params, wait_s: 0 };
  const lyrics = has.lyrics ? draft.lyrics.trim() : '';
  return {
    operation,
    params: {
      ...params,
      instrumental: !lyrics,
      ...(lyrics && { lyrics }),
      ...(has.bpm && draft.bpm !== null && { bpm: draft.bpm }),
      ...(has.key && draft.key && { key: draft.key })
    },
    wait_s: 0
  };
}

/** The form's values for options that were stored. */
export function valuesOf(params: MusicParams | SoundEffectRequest['params']): Draft {
  const music = params as Partial<MusicParams>;
  return {
    prompt: params.prompt,
    model: params.model ?? '',
    seconds: params.seconds,
    count: params.count,
    format: params.format,
    bpm: music.bpm ?? null,
    key: music.key ?? '',
    lyrics: music.lyrics ?? '',
    seed: params.seed ?? null
  };
}

/** The options of a stored draft with the form's changes. What the form has no control for stays. */
export function editedParams(
  operation: SoundOperation,
  stored: MusicParams | SoundEffectRequest['params'],
  values: Draft,
  model: OperationModel
): MusicRequest['params'] | SoundEffectRequest['params'] {
  const { params } = buildRequest(operation, values, model);
  const loudness = stored.loudness_lufs ?? null;
  const sung = 'instrumental' in stored && !stored.instrumental && !stored.lyrics;
  return {
    ...params,
    ...(loudness !== null && { loudness_lufs: loudness }),
    ...(sung && !values.lyrics.trim() && { instrumental: false })
  };
}
