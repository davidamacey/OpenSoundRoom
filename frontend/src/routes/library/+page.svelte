<!-- Search the free libraries and add a sound with its credit. Nothing is sent before a search. -->
<script lang="ts">
  import { announce } from '#lib/announce.svelte.ts';
  import { send } from '#lib/api/client.ts';
  import type { HistoryJob, JobAccepted, LibraryItem, LibraryPage } from '#lib/api/types.ts';
  import JobList from '#lib/components/JobList.svelte';
  import LibraryResult from '#lib/components/LibraryResult.svelte';
  import Page from '#lib/components/Page.svelte';
  import EmptyState from '#lib/components/ui/EmptyState.svelte';
  import ErrorState from '#lib/components/ui/ErrorState.svelte';
  import { pollJobs } from '#lib/jobPoll.svelte.ts';

  let { data } = $props();

  let items = $derived(data.items);
  let cursor = $derived(data.cursor);
  let jobs = $state<HistoryJob[]>([]);
  let problem = $state('');
  let loading = $state(false);
  const sending = $state<Record<string, boolean>>({});
  // An import that failed or was cancelled can be tried again.
  const added = $derived(
    new Set(
      jobs
        .filter(({ status }) => status !== 'failed' && status !== 'cancelled')
        .map(({ params }) => ('item_id' in params ? params.item_id : ''))
    )
  );

  const change = (next: (now: HistoryJob[]) => HistoryJob[]) => (jobs = next(jobs));
  pollJobs(() => jobs, change);

  async function more() {
    if (loading || !cursor) return;
    loading = true;
    const asked = data.query;
    const reply = await send<LibraryPage>(
      'GET',
      `/v1/library/search?${asked}&cursor=${encodeURIComponent(cursor)}`
    );
    loading = false;
    if (asked !== data.query) return;
    problem = reply.ok ? '' : reply.message;
    if (!reply.ok) return;
    const shown = new Set(items.map((item) => item.item_id));
    items = [...items, ...reply.data.items.filter((item) => !shown.has(item.item_id))];
    cursor = reply.data.next_cursor;
  }

  async function add(item: LibraryItem) {
    const params = { source: item.source, item_id: item.item_id, kind: data.search.kind };
    sending[item.item_id] = true;
    const reply = await send<JobAccepted>('POST', '/v1/jobs', {
      operation: 'library_import',
      params
    });
    delete sending[item.item_id];
    problem = reply.ok ? '' : reply.message;
    if (!reply.ok) return;
    announce('Import queued');
    jobs = [
      {
        job_id: reply.data.job_id,
        operation: 'library_import',
        status: reply.data.status,
        progress: 0,
        summary: 'Queued',
        outputs: [],
        error: null,
        created_at: new Date().toISOString(),
        finished_at: null,
        params
      },
      ...jobs
    ];
  }
</script>

<Page title="Library" description="Free music and sounds of Openverse and Freesound.">
  <form class="surface mb-3 flex flex-wrap items-end gap-2 p-3" method="GET" role="search">
    <label class="min-w-0 flex-1 text-meta text-fg-2">
      Search for
      <input class="input mt-1 w-full" name="q" maxlength="200" required value={data.search.q} />
    </label>
    <label class="text-meta text-fg-2">
      Kind
      <select class="select mt-1 block" name="kind" value={data.search.kind}>
        <option value="music">Music</option>
        <option value="sound_effect">Sound effect</option>
      </select>
    </label>
    <label class="text-meta text-fg-2">
      Library
      <select class="select mt-1 block" name="source" value={data.search.source}>
        <option value="openverse">Openverse</option>
        <option value="freesound">Freesound</option>
      </select>
    </label>
    <button type="submit" class="btn btn-primary">Search</button>
  </form>
  <p class="mb-3 text-meta text-fg-3">
    Your words are sent to the library you choose. Only licences that allow changes are listed;
    non-commercial and share-alike ones stay hidden until you switch them on in Settings.
  </p>
  {#if data.problem || problem}<ErrorState message={data.problem || problem} />{/if}
  {#if jobs.length}
    <h2 class="mb-3 text-title font-semibold">Added</h2>
    <div class="mb-6"><JobList {jobs} empty="" onchange={change} /></div>
  {/if}
  {#if items.length}
    <ul class="space-y-2">
      {#each items as item (item.item_id)}
        <LibraryResult
          {item}
          added={sending[item.item_id] || added.has(item.item_id)}
          onadd={() => add(item)}
        />
      {/each}
    </ul>
  {:else if data.query && !data.problem}
    <EmptyState icon="library" title="Nothing found" description="Try other words." />
  {/if}
  {#if cursor}
    <div class="mt-4 flex justify-center">
      <button type="button" class="btn" aria-disabled={loading} onclick={more}>
        {loading ? 'Loading' : 'Show more'}
      </button>
    </div>
  {/if}
</Page>
