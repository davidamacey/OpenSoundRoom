<script lang="ts">
  import type { HistoryJob } from '#lib/api/types.ts';
  import { formatTime } from '#lib/format.ts';
  import { isEnded, STATUS } from '#lib/jobs.ts';
  import OutputItem from './OutputItem.svelte';

  let {
    job,
    oncancel,
    ondelete
  }: {
    job: HistoryJob;
    oncancel: (job: HistoryJob) => void;
    ondelete?: (job: HistoryJob) => void;
  } = $props();

  // An import is known by its item's title once it has one.
  const origin = $derived(job.outputs[0]?.origin);
  const title = $derived(
    'prompt' in job.params
      ? job.params.prompt
      : origin?.type === 'library'
        ? origin.title
        : 'Library import'
  );
  const status = $derived(STATUS[job.status]);
</script>

<article class="surface space-y-2 p-3">
  <div class="flex flex-wrap items-start gap-2">
    <h3 class="min-w-0 flex-1 text-body font-medium break-words">{title}</h3>
    <span class={status.chip}>{status.label}</span>
  </div>
  <p class="text-meta text-fg-3">{formatTime(job.created_at)}</p>
  {#if !isEnded(job.status)}
    <p class="text-meta text-fg-2">{job.summary}</p>
    {#if job.status !== 'queued'}
      <progress class="progress" max="1" value={job.progress} aria-label="Progress"></progress>
    {/if}
  {/if}
  {#if job.error}<p class="text-meta text-danger-text">{job.error}</p>{/if}
  {#each job.outputs as output, index (output.id)}
    <OutputItem {output} label="{title}, variant {index + 1}" />
  {/each}
  <div class="flex justify-end gap-2">
    {#if job.status === 'queued' || job.status === 'running'}
      <button type="button" class="btn-sm" onclick={() => oncancel(job)}>Cancel job</button>
    {:else if ondelete && isEnded(job.status)}
      <button type="button" class="btn-sm btn-ghost" onclick={() => ondelete(job)}>Delete</button>
    {/if}
  </div>
</article>
