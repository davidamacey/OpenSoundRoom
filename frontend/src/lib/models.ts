import type { ModelInfo } from './api/types';

export function isDownloading(model: ModelInfo): boolean {
  return model.download?.state === 'queued' || model.download?.state === 'running';
}
