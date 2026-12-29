import type { LibraryPage, LibrarySource } from '#lib/api/types.ts';
import { readApi, SEARCH_TIMEOUT_MS } from '#lib/server/api.ts';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ url }) => {
  const words = (url.searchParams.get('q') ?? '').trim();
  const kind: 'music' | 'sound_effect' =
    url.searchParams.get('kind') === 'sound_effect' ? 'sound_effect' : 'music';
  const source: LibrarySource =
    url.searchParams.get('source') === 'freesound' ? 'freesound' : 'openverse';
  const search = { q: words, kind, source };
  // The words leave the house, so only a search that was asked for is sent.
  if (!words) return { search, query: '', items: [], cursor: null, problem: null };
  const query = new URLSearchParams(search).toString();
  const answer = await readApi<LibraryPage>(`/v1/library/search?${query}`, SEARCH_TIMEOUT_MS);
  return {
    search,
    query,
    items: answer.data?.items ?? [],
    cursor: answer.data?.next_cursor ?? null,
    problem: answer.problem
  };
};
