<script lang="ts">
  import { send } from '#lib/api/client.ts';
  import type { HistoryJob, Job } from '#lib/api/types.ts';
  import JobCard from './JobCard.svelte';
  import EmptyState from './ui/EmptyState.svelte';
  import ErrorState from './ui/ErrorState.svelte';

  let {
    jobs,
    empty,
    onchange,
    ondelete
  }: {
    jobs: HistoryJob[];
    empty: string;
    onchange: (change: (jobs: HistoryJob[]) => HistoryJob[]) => void;
    ondelete?: (job: HistoryJob) => void;
  } = $props();

  let problem = $state('');

  async function cancel(job: HistoryJob) {
    const reply = await send<Job>('POST', `/v1/jobs/${job.job_id}/cancel`);
    problem = reply.ok ? '' : reply.message;
    if (!reply.ok) return;
    onchange((now) =>
      now.map((one) => (one.job_id === job.job_id ? { ...one, ...reply.data } : one))
    );
  }
</script>

{#if problem}<ErrorState message={problem} />{/if}
{#if jobs.length === 0}
  <EmptyState icon="audio-lines" title="Nothing here yet" description={empty} />
{:else}
  <ul class="card-grid items-start">
    {#each jobs as job (job.job_id)}
      <li><JobCard {job} oncancel={cancel} {ondelete} /></li>
    {/each}
  </ul>
{/if}
