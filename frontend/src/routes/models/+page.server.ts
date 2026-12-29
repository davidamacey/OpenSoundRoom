import type { Models } from '#lib/api/types.ts';
import { readApi } from '#lib/server/api.ts';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async () => {
  const answer = await readApi<Models>('/api/models');
  return {
    models: answer.data?.models ?? [],
    freeBytes: answer.data?.free_bytes ?? 0,
    problem: answer.problem
  };
};
