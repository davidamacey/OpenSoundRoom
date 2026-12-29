import type { JobPage, Operations } from '#lib/api/types.ts';
import { readApi } from '#lib/server/api.ts';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async () => {
  const [operations, recent] = await Promise.all([
    readApi<Operations>('/v1/operations'),
    readApi<JobPage>('/api/jobs?limit=6')
  ]);
  return {
    operations: operations.data?.operations ?? [],
    jobs: recent.data?.items ?? [],
    problem: operations.problem ?? recent.problem
  };
};
