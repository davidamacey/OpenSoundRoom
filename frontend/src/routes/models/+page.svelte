<script lang="ts">
  import { announce } from '#lib/announce.svelte.ts';
  import { send } from '#lib/api/client.ts';
  import type { Download, ModelInfo, Models } from '#lib/api/types.ts';
  import LicenceDialog from '#lib/components/LicenceDialog.svelte';
  import ModelCard from '#lib/components/ModelCard.svelte';
  import Page from '#lib/components/Page.svelte';
  import EmptyState from '#lib/components/ui/EmptyState.svelte';
  import ErrorState from '#lib/components/ui/ErrorState.svelte';
  import { isDownloading } from '#lib/models.ts';

  const EVERY_MS = 2000;

  let { data } = $props();

  let models = $derived(data.models);
  let freeBytes = $derived(data.freeBytes);
  let reading = $state<ModelInfo | null>(null);
  let busy = $state(false);
  let problem = $state('');

  const downloading = $derived(models.some(isDownloading));

  async function reload() {
    const reply = await send<Models>('GET', '/api/models');
    if (!reply.ok) return;
    models = reply.data.models;
    freeBytes = reply.data.free_bytes;
  }

  $effect(() => {
    if (!downloading) return;
    const timer = setInterval(reload, EVERY_MS);
    return () => clearInterval(timer);
  });

  async function change(model: ModelInfo, action: 'download' | 'download/cancel') {
    if (busy) return;
    busy = true;
    const reply = await send<Download>('POST', `/api/models/${model.id}/${action}`);
    problem = reply.ok ? '' : reply.message;
    await reload();
    busy = false;
  }

  function accepted(model: ModelInfo) {
    models = models.map((one) => (one.id === model.id ? model : one));
    reading = null;
    announce('Licence accepted');
  }
</script>

<Page
  title="Models"
  description="What each model does, its licence and its download."
  problem={data.problem}
>
  {#if problem}<ErrorState message={problem} />{/if}
  {#if models.length}
    <ul class="card-grid">
      {#each models as model (model.id)}
        <li>
          <ModelCard
            {model}
            {freeBytes}
            {busy}
            onread={(one) => (reading = one)}
            ondownload={(one) => change(one, 'download')}
            oncancel={(one) => change(one, 'download/cancel')}
          />
        </li>
      {/each}
    </ul>
  {:else if !data.problem}
    <EmptyState icon="boxes" title="No models" description="The registry lists none." />
  {/if}
</Page>
{#if reading}
  <LicenceDialog model={reading} onaccepted={accepted} onclose={() => (reading = null)} />
{/if}
