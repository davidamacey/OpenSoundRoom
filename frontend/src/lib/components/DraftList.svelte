<!-- The drafts that wait for a yes. -->
<script lang="ts">
  import { resolve } from '$app/paths';
  import { send } from '#lib/api/client.ts';
  import type { DraftPage, SoundDraft } from '#lib/api/types.ts';
  import { formatTime } from '#lib/format.ts';
  import EmptyState from './ui/EmptyState.svelte';
  import ErrorState from './ui/ErrorState.svelte';

  let { drafts: first, cursor: after }: { drafts: SoundDraft[]; cursor: string | null } = $props();

  let drafts = $derived(first);
  let cursor = $derived(after);
  let problem = $state('');
  let loading = $state(false);

  async function more() {
    if (loading || !cursor) return;
    loading = true;
    const reply = await send<DraftPage>('GET', `/api/drafts?cursor=${encodeURIComponent(cursor)}`);
    loading = false;
    problem = reply.ok ? '' : reply.message;
    if (!reply.ok) return;
    drafts = [...drafts, ...reply.data.items];
    cursor = reply.data.next_cursor;
  }
</script>

{#if problem}<ErrorState message={problem} />{/if}
{#if drafts.length === 0}
  <EmptyState
    icon="audio-lines"
    title="No drafts wait"
    description="A sound prepared from a chat waits here until you approve it."
  />
{:else}
  <ul class="space-y-2">
    {#each drafts as draft (draft.draft_id)}
      <li class="surface flex flex-wrap items-center gap-3 p-3">
        <a
          class="min-w-0 flex-1 text-body break-words underline"
          href={resolve('/drafts/[id]', { id: draft.draft_id })}
        >
          {draft.params.prompt}
        </a>
        <span class="chip">{draft.operation === 'music' ? 'Music' : 'Sound effect'}</span>
        <span class="text-meta text-fg-3">{formatTime(draft.created_at)}</span>
      </li>
    {/each}
  </ul>
{/if}
{#if cursor}
  <div class="mt-4 flex justify-center">
    <button type="button" class="btn" aria-disabled={loading} onclick={more}>
      {loading ? 'Loading' : 'Show older'}
    </button>
  </div>
{/if}
