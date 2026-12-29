import type { Models, Preferences, Storage } from '#lib/api/types.ts';
import { readApi } from '#lib/server/api.ts';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async () => {
  const [settings, storage, models] = await Promise.all([
    readApi<Preferences>('/api/settings'),
    readApi<Storage>('/api/storage'),
    readApi<Models>('/api/models')
  ]);
  return {
    settings: settings.data,
    storage: storage.data,
    models: models.data?.models ?? [],
    problem: settings.problem ?? storage.problem ?? models.problem
  };
};
