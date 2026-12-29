import { error } from '@sveltejs/kit';
import type { Operations, SoundDraft } from '#lib/api/types.ts';
import { isId } from '#lib/ids.ts';
import { readApi } from '#lib/server/api.ts';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ params }) => {
  if (!isId(params.id)) error(404, 'There is nothing here.');
  const [draft, operations] = await Promise.all([
    readApi<SoundDraft>(`/v1/drafts/${params.id}`),
    readApi<Operations>('/v1/operations')
  ]);
  return {
    draft: draft.data,
    operations: operations.data?.operations ?? [],
    problem: draft.problem ?? operations.problem
  };
};
