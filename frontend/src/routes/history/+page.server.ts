import type { DraftPage, HistoryJob, JobPage } from '#lib/api/types.ts';
import { isId } from '#lib/ids.ts';
import { readApi } from '#lib/server/api.ts';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ url }) => {
  if (url.searchParams.get('tab') === 'drafts') {
    const answer = await readApi<DraftPage>('/api/drafts');
    return {
      tab: 'drafts' as const,
      filter: { operation: '', status: '' },
      query: '',
      jobs: [],
      cursor: null,
      drafts: answer.data?.items ?? [],
      draftCursor: answer.data?.next_cursor ?? null,
      linked: null,
      missing: false,
      problem: answer.problem
    };
  }
  const filter = {
    operation: url.searchParams.get('operation') ?? '',
    status: url.searchParams.get('status') ?? ''
  };
  const query = new URLSearchParams(Object.entries(filter).filter(([, value]) => value)).toString();
  // A link to one job: `/history?job=<id>`. Anything but an id is not put into an address.
  const wanted = url.searchParams.get('job');
  const [answer, one] = await Promise.all([
    readApi<JobPage>(`/api/jobs?${query}`),
    wanted !== null && isId(wanted) ? readApi<HistoryJob>(`/api/jobs/${wanted}`) : null
  ]);
  return {
    tab: 'jobs' as const,
    filter,
    query,
    jobs: answer.data?.items ?? [],
    cursor: answer.data?.next_cursor ?? null,
    drafts: [],
    draftCursor: null,
    linked: one?.data ?? null,
    missing: wanted !== null && !one?.data,
    problem: answer.problem
  };
};
