<!-- The licence text, and the acceptance of exactly that text. -->
<script lang="ts">
  import { send } from '#lib/api/client.ts';
  import type { LicenceText, ModelInfo } from '#lib/api/types.ts';
  import Modal from './Modal.svelte';
  import ErrorState from './ui/ErrorState.svelte';

  let {
    model,
    onaccepted,
    onclose
  }: {
    model: ModelInfo;
    onaccepted: (model: ModelInfo) => void;
    onclose: () => void;
  } = $props();

  let shown = $state<LicenceText | null>(null);
  let problem = $state('');
  let busy = $state(false);

  const path = $derived(`/api/models/${model.id}/licence`);

  async function load() {
    const reply = await send<LicenceText>('GET', path);
    if (reply.ok) shown = reply.data;
    else problem = reply.message;
  }

  async function accept() {
    if (busy || !shown) return;
    busy = true;
    const reply = await send<ModelInfo>('POST', path, { text_sha256: shown.text_sha256 });
    busy = false;
    if (reply.ok) return onaccepted(reply.data);
    problem = reply.message;
    // The text may have changed under the reader: show the present one.
    if (reply.status === 409) {
      shown = null;
      await load();
    }
  }

  $effect(() => void load());
</script>

<Modal title="Licence of {model.name}" wide {onclose}>
  {#if problem}<ErrorState message={problem} />{/if}
  {#if shown}
    <p class="mb-2 text-meta text-fg-2">
      {shown.licence.id}.
      {#if shown.licence.home_use_only}Commercial use is not allowed.{/if}
    </p>
    <pre
      class="rounded-control border border-line bg-surface-2 p-3 break-words whitespace-pre-wrap">{shown.text}</pre>
  {:else if !problem}
    <p role="status" class="text-body text-fg-2">Loading</p>
  {/if}
  <div class="mt-4 flex justify-end gap-2">
    <button type="button" class="btn" onclick={onclose}>Not now</button>
    <button type="button" class="btn btn-primary" aria-disabled={busy || !shown} onclick={accept}>
      Accept this licence
    </button>
  </div>
</Modal>
