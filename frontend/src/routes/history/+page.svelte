<script lang="ts">
  import { resolve } from '$app/paths';
  import { announce } from '#lib/announce.svelte.ts';
  import { send } from '#lib/api/client.ts';
  import type { HistoryJob, JobPage } from '#lib/api/types.ts';
  import ConfirmDialog from '#lib/components/ConfirmDialog.svelte';
  import DraftList from '#lib/components/DraftList.svelte';
  import JobList from '#lib/components/JobList.svelte';
  import Page from '#lib/components/Page.svelte';
  import ErrorState from '#lib/components/ui/ErrorState.svelte';
  import { pollJobs } from '#lib/jobPoll.svelte.ts';
  import { STATUS } from '#lib/jobs.ts';

  let { data } = $props();

  let jobs = $derived(data.jobs);
  // The job of the address is shown on top and left out of the list below it.
  let linked = $derived(data.linked ? [data.linked] : []);
  const rest = $derived(jobs.filter((job) => job.job_id !== linked[0]?.job_id));
  let cursor = $derived(data.cursor);
  let problem = $state('');
  let loading = $state(false);
  let doomed = $state<HistoryJob | null>(null);

  const change = (next: (now: HistoryJob[]) => HistoryJob[]) => (jobs = next(jobs));
  pollJobs(() => jobs, change);
  const changeLinked = (next: (now: HistoryJob[]) => HistoryJob[]) => (linked = next(linked));
  pollJobs(() => linked, changeLinked);

  async function more() {
    if (loading || !cursor) return;
    loading = true;
    const asked = data.query;
    const query = [asked, `cursor=${encodeURIComponent(cursor)}`].filter(Boolean).join('&');
    const reply = await send<JobPage>('GET', `/api/jobs?${query}`);
    loading = false;
    // The filter may have changed while this page was on its way.
    if (asked !== data.query) return;
    problem = reply.ok ? '' : reply.message;
    if (!reply.ok) return;
    jobs = [...jobs, ...reply.data.items];
    cursor = reply.data.next_cursor;
  }

  async function remove(job: HistoryJob) {
    doomed = null;
    const reply = await send<null>('DELETE', `/api/jobs/${job.job_id}`);
    problem = reply.ok ? '' : reply.message;
    if (!reply.ok) return;
    jobs = jobs.filter((one) => one.job_id !== job.job_id);
    linked = linked.filter((one) => one.job_id !== job.job_id);
    announce('Deleted');
  }
</script>

<Page title="History" description="Every sound that was made or imported." problem={data.problem}>
  <div class="mb-3 flex gap-2" role="group" aria-label="What to list">
    <a
      class="btn"
      href={resolve('/history')}
      aria-current={data.tab === 'jobs' ? 'page' : undefined}
    >
      Jobs
    </a>
    <a
      class="btn"
      href="{resolve('/history')}?tab=drafts"
      aria-current={data.tab === 'drafts' ? 'page' : undefined}
    >
      Drafts
    </a>
  </div>
  {#if data.tab === 'drafts'}
    <DraftList drafts={data.drafts} cursor={data.draftCursor} />
  {:else}
    {#if linked.length || data.missing}
      <section class="mb-6 space-y-3" aria-labelledby="linked">
        <div class="flex flex-wrap items-center gap-3">
          <h2 id="linked" class="min-w-0 flex-1 text-title font-semibold">The job you opened</h2>
          <a class="btn-sm" href={resolve('/history')}>Close</a>
        </div>
        {#if linked.length}
          <JobList
            jobs={linked}
            empty=""
            onchange={changeLinked}
            ondelete={(job) => (doomed = job)}
          />
        {:else}
          <p class="surface p-3 text-body text-warn-text">That job is not here, or not any more.</p>
        {/if}
      </section>
    {/if}
    <form class="mb-3 flex flex-wrap gap-3" data-sveltekit-keepfocus data-sveltekit-noscroll>
      <label>
        <span class="label">Kind</span>
        <select
          class="select"
          name="operation"
          value={data.filter.operation}
          onchange={(event) => event.currentTarget.form?.requestSubmit()}
        >
          <option value="">All</option>
          <option value="music">Music</option>
          <option value="sound_effect">Sound effects</option>
          <option value="library_import">Library imports</option>
        </select>
      </label>
      <label>
        <span class="label">State</span>
        <select
          class="select"
          name="status"
          value={data.filter.status}
          onchange={(event) => event.currentTarget.form?.requestSubmit()}
        >
          <option value="">All</option>
          {#each Object.entries(STATUS) as [value, { label }] (value)}
            <option {value}>{label}</option>
          {/each}
        </select>
      </label>
    </form>
    {#if problem}<ErrorState message={problem} />{/if}
    <JobList
      jobs={rest}
      empty={data.query ? 'Nothing matches this filter.' : 'Finished sounds are listed here.'}
      onchange={change}
      ondelete={(job) => (doomed = job)}
    />
    {#if cursor}
      <div class="mt-4 flex justify-center">
        <button type="button" class="btn" aria-disabled={loading} onclick={more}>
          {loading ? 'Loading' : 'Show older'}
        </button>
      </div>
    {/if}
  {/if}
</Page>
{#if doomed}
  <ConfirmDialog
    title="Delete this job"
    message="Its prompt and its files are removed for good."
    onconfirm={() => remove(doomed!)}
    oncancel={() => (doomed = null)}
  />
{/if}
