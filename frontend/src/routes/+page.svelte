<script lang="ts">
  import { announce } from '#lib/announce.svelte.ts';
  import { send } from '#lib/api/client.ts';
  import type { HistoryJob, JobAccepted, SoundOperation } from '#lib/api/types.ts';
  import JobList from '#lib/components/JobList.svelte';
  import MakeForm from '#lib/components/MakeForm.svelte';
  import Page from '#lib/components/Page.svelte';
  import ErrorState from '#lib/components/ui/ErrorState.svelte';
  import { keyFor } from '#lib/idempotency.ts';
  import { pollJobs } from '#lib/jobPoll.svelte.ts';
  import { buildRequest, chosenModel, emptyDraft } from '#lib/sound.ts';

  const NAMES = { music: 'Music', sound_effect: 'Sound effect' } as const;

  let { data } = $props();

  let jobs = $derived(data.jobs);
  let wanted = $state<SoundOperation>('music');
  const draft = $state(emptyDraft());
  let busy = $state(false);
  let problem = $state('');
  let refused = $state<string | null>(null);
  let last: ReturnType<typeof keyFor> | null = null;

  const sounds = $derived(data.operations.filter((one) => one.id !== 'library_import'));
  const operation = $derived(sounds.find((one) => one.id === wanted) ?? sounds[0]);

  const change = (next: (now: HistoryJob[]) => HistoryJob[]) => (jobs = next(jobs));
  pollJobs(() => jobs, change);

  function choose(id: SoundOperation) {
    wanted = id;
    // The other operation has its own models and lengths.
    draft.model = '';
    draft.seconds = null;
    refused = null;
  }

  async function make() {
    const id = operation!.id as SoundOperation;
    const request = buildRequest(id, draft, chosenModel(operation!, draft.model)!);
    busy = true;
    last = keyFor(JSON.stringify(request), last);
    const reply = await send<JobAccepted>('POST', '/v1/jobs', request, {
      'idempotency-key': last.key
    });
    busy = false;
    problem = reply.ok ? '' : reply.message;
    refused = reply.ok ? null : reply.field;
    if (!reply.ok) return;
    last = null;
    announce('Job queued');
    jobs = [
      {
        job_id: reply.data.job_id,
        operation: id,
        status: reply.data.status,
        progress: 0,
        summary: 'Queued',
        outputs: [],
        error: null,
        created_at: new Date().toISOString(),
        finished_at: null,
        params: request.params
      },
      ...jobs
    ];
  }
</script>

<Page
  title="Make"
  description="Music and sound effects, made on this server."
  problem={data.problem}
>
  {#if operation}
    <div class="mb-3 flex gap-2" role="group" aria-label="What to make">
      {#each sounds as one (one.id)}
        <button
          type="button"
          class="btn"
          aria-pressed={one.id === operation.id}
          onclick={() => choose(one.id as SoundOperation)}
        >
          {NAMES[one.id as SoundOperation]}
        </button>
      {/each}
    </div>
    {#if problem}<ErrorState message={problem} />{/if}
    <MakeForm {operation} {draft} {busy} {refused} onsubmit={make} />
  {/if}
  <h2 class="mt-6 mb-3 text-title font-semibold">Latest sounds</h2>
  <JobList {jobs} empty="What you make appears here." onchange={change} />
</Page>
