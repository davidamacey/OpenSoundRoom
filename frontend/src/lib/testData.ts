/** Made-up answers for the tests. */
import type {
  HistoryJob,
  ModelInfo,
  MusicParams,
  Operation,
  OperationModel,
  SoundDraft
} from './api/types';

export const musicModel: OperationModel = {
  id: 'fake-music',
  name: 'Fake Music',
  default: true,
  ready: true,
  limits: {
    min_seconds: 10,
    max_seconds: 600,
    max_count: 4,
    bpm: { min: 30, max: 300 },
    accepts: ['bpm', 'key', 'lyrics', 'seed']
  }
};

export const effectsModel: OperationModel = {
  id: 'fake-effects',
  name: 'Fake Effects',
  default: true,
  ready: true,
  limits: { min_seconds: 1, max_seconds: 30, max_count: 4, bpm: null, accepts: ['seed'] }
};

export function operationOf(id: 'music' | 'sound_effect', models: OperationModel[]): Operation {
  return { id, summary: 'Make it.', params: {}, ready: true, models };
}

export function jobOf(changes: Partial<HistoryJob>): HistoryJob {
  return {
    job_id: '0192f0c1-2222-7333-8444-555566667777',
    operation: 'music',
    status: 'queued',
    progress: 0,
    summary: 'Waiting for a free graphics card',
    outputs: [],
    error: null,
    created_at: '2026-12-26T20:00:00Z',
    finished_at: null,
    params: { prompt: 'rain', seconds: 30, count: 1, format: 'flac', instrumental: true },
    ...changes
  };
}

export const unaccepted: ModelInfo = {
  id: 'fake-home',
  name: 'Fake Home',
  best_for: 'Effects',
  operations: ['sound_effect'],
  default_for: [],
  capabilities: ['sound-effects'],
  limits: effectsModel.limits,
  revision: '0'.repeat(40),
  bytes: 10e9,
  vram_mb: 11_000,
  gated: true,
  licence: {
    id: 'LicenseRef-home',
    url: 'https://example.test/home',
    home_use_only: true,
    text_sha256: '0'.repeat(64),
    accepted_at: null
  },
  installed: false,
  download: null
};

export function draftOf(params: Partial<MusicParams>): SoundDraft {
  return {
    draft_id: '0192f0c1-2222-7333-8444-555566667778',
    operation: 'music',
    params: {
      prompt: 'a slow waltz',
      seconds: 30,
      count: 1,
      format: 'flac',
      bpm: 96,
      instrumental: true,
      ...params
    },
    state: 'draft',
    version: 1,
    source: null,
    chat_url: null,
    links: { ui: '/drafts/0192f0c1-2222-7333-8444-555566667778' },
    job: null,
    created_at: '2026-12-26T20:00:00Z',
    updated_at: '2026-12-26T20:00:00Z',
    expires_at: '2027-01-25T20:00:00Z'
  };
}
