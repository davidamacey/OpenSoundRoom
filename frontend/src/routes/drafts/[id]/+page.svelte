<!-- One draft: change it and approve it, and hear it here afterwards. The address stays. -->
<script lang="ts">
  import { invalidateAll } from '$app/navigation';
  import { resolve } from '$app/paths';
  import { announce } from '#lib/announce.svelte.ts';
  import { send, type Reply } from '#lib/api/client.ts';
  import type { HistoryJob, MusicRequest, SoundDraft, SoundEffectRequest } from '#lib/api/types.ts';
  import ConfirmDialog from '#lib/components/ConfirmDialog.svelte';
  import DraftEditor from '#lib/components/DraftEditor.svelte';
  import JobList from '#lib/components/JobList.svelte';
  import Page from '#lib/components/Page.svelte';
  import ErrorState from '#lib/components/ui/ErrorState.svelte';
  import { formatTime } from '#lib/format.ts';
  import { pollJobs } from '#lib/jobPoll.svelte.ts';

  type Params = MusicRequest['params'] | SoundEffectRequest['params'];

  let { data } = $props();

  let draft = $derived(data.draft);
  let jobs = $derived(draft?.job ? [draft.job] : []);
  let busy = $state(false);
  let problem = $state('');
  let refused = $state<string | null>(null);
  let discarding = $state(false);

  const operation = $derived(data.operations.find((one) => one.id === draft?.operation));
  const change = (next: (now: HistoryJob[]) => HistoryJob[]) => (jobs = next(jobs));
  pollJobs(() => jobs, change);

  /** Show a refusal. A draft that changed elsewhere is read again. */
  async function failed(reply: Reply<unknown>) {
    if (reply.ok) return false;
    problem = reply.message;
    refused = reply.field;
    if (reply.status === 409) await invalidateAll();
    return true;
  }

  async function save(params: Params): Promise<boolean> {
    busy = true;
    problem = '';
    refused = null;
    const reply = await send<SoundDraft>('PATCH', `/v1/drafts/${draft!.draft_id}`, {
      operation: draft!.operation,
      params,
      version: draft!.version
    });
    busy = false;
    if (await failed(reply)) return false;
    if (reply.ok) draft = reply.data;
    announce('Saved');
    return true;
  }

  /** Store what is on the screen, then approve exactly that. */
  async function generate(params: Params) {
    if (!(await save(params))) return;
    busy = true;
    const reply = await send<SoundDraft>('POST', `/v1/drafts/${draft!.draft_id}/approve`, {
      version: draft!.version
    });
    busy = false;
    if ((await failed(reply)) || !reply.ok) return;
    draft = reply.data;
    announce('Job queued');
  }

  async function discard() {
    discarding = false;
    const reply = await send<null>('DELETE', `/v1/drafts/${draft!.draft_id}`);
    if (await failed(reply)) return;
    draft = { ...draft!, state: 'discarded' };
    announce('Discarded');
  }
</script>

<Page
  title="Draft"
  description={draft?.state === 'approved'
    ? 'Approved. It is made on this server.'
    : 'Prepared for you to check.'}
  problem={data.problem}
>
  {#if problem}<ErrorState message={problem} />{/if}
  {#if !draft}
    <p class="surface p-3 text-body text-warn-text">That draft is not here, or not any more.</p>
  {:else}
    {#if draft.chat_url}
      <p class="mb-3 text-meta">
        <a class="underline" href={draft.chat_url} rel="external">Back to the chat</a>
      </p>
    {/if}
    {#if draft.state === 'approved'}
      <JobList {jobs} empty="Its job was removed." onchange={change} />
    {:else if draft.state === 'discarded'}
      <p class="surface p-3 text-body text-fg-2">
        This draft was discarded. <a class="underline" href={resolve('/')}>Make something</a>
      </p>
    {:else}
      <p class="mb-2 text-meta text-fg-3">
        Nothing is made until you press Generate.
        {#if draft.expires_at}
          <span>Removed on {formatTime(draft.expires_at)} if it is not approved.</span>
        {/if}
      </p>
      {#if operation}
        {#key draft.version}
          <DraftEditor
            {draft}
            {operation}
            {busy}
            {refused}
            ongenerate={generate}
            onsave={save}
            ondiscard={() => (discarding = true)}
          />
        {/key}
      {/if}
    {/if}
  {/if}
</Page>
{#if discarding}
  <ConfirmDialog
    title="Discard this draft"
    message="Nothing is made from it."
    onconfirm={discard}
    oncancel={() => (discarding = false)}
  />
{/if}
