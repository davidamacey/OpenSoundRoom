<!-- One model: what it is for, its licence, and its download once that licence is accepted. -->
<script lang="ts">
  import type { ModelInfo } from '#lib/api/types.ts';
  import { formatBytes } from '#lib/format.ts';
  import { isDownloading } from '#lib/models.ts';
  import Icon from './ui/Icon.svelte';

  let {
    model,
    freeBytes,
    busy = false,
    onread,
    ondownload,
    oncancel
  }: {
    model: ModelInfo;
    freeBytes: number;
    busy?: boolean;
    onread: (model: ModelInfo) => void;
    ondownload: (model: ModelInfo) => void;
    oncancel: (model: ModelInfo) => void;
  } = $props();

  const { licence, download } = $derived(model);
  const accepted = $derived(licence.accepted_at !== null);
  const loading = $derived(isDownloading(model));
  const stopped = $derived(download?.state === 'failed' || download?.state === 'cancelled');
</script>

<article class="surface flex h-full flex-col gap-2 p-3">
  <div class="flex flex-wrap items-start gap-2">
    <h2 class="min-w-0 flex-1 text-title font-semibold break-words">{model.name}</h2>
    {#if model.installed}
      <span class="chip chip-success">Installed</span>
    {:else if loading}
      <span class="chip chip-accent">Downloading</span>
    {:else}
      <span class="chip">Not downloaded</span>
    {/if}
  </div>
  <p class="text-body text-fg-2">{model.best_for}</p>
  <p class="text-meta text-fg-3">
    {model.limits.min_seconds} to {model.limits.max_seconds} seconds. Download {formatBytes(
      model.bytes
    )}. Graphics memory {formatBytes(model.vram_mb * 1024 * 1024)}.
  </p>
  <div class="flex flex-wrap gap-2">
    <a class="chip underline" href={licence.url} rel="external noreferrer" target="_blank">
      {licence.id}
    </a>
    {#if licence.home_use_only}<span class="chip chip-warn">Home use only</span>{/if}
    {#if accepted}<span class="chip chip-success">Licence accepted</span>{/if}
  </div>
  {#if model.gated}
    <p class="text-meta text-fg-3">
      The publisher also asks for an account that accepted its terms on its own site.
    </p>
  {/if}
  {#if download && loading}
    <progress
      class="progress"
      max={download.bytes_total}
      value={download.bytes_done}
      aria-label="Download of {model.name}"
    ></progress>
    <p class="text-meta text-fg-2">
      {download.state === 'queued' ? 'Waiting to start' : formatBytes(download.bytes_done)} of
      {formatBytes(download.bytes_total)}
    </p>
  {/if}
  {#if download?.state === 'failed'}
    <p class="text-meta text-danger-text">{download.error ?? 'The download failed.'}</p>
  {:else if download?.state === 'cancelled'}
    <p class="text-meta text-warn-text">The download was cancelled.</p>
  {/if}
  {#if !model.installed && !loading && model.bytes > freeBytes}
    <p class="text-meta text-warn-text">Only {formatBytes(freeBytes)} are free.</p>
  {/if}
  <div class="mt-auto flex flex-wrap justify-end gap-2 pt-1">
    {#if !accepted}
      <button type="button" class="btn" onclick={() => onread(model)}>Read the licence</button>
    {/if}
    {#if loading}
      <button type="button" class="btn" aria-disabled={busy} onclick={() => oncancel(model)}>
        Cancel download
      </button>
    {:else if accepted && !model.installed}
      <button
        type="button"
        class="btn btn-primary"
        aria-disabled={busy}
        onclick={() => ondownload(model)}
      >
        <Icon name="download" />
        {stopped ? 'Resume download' : 'Download'}
      </button>
    {/if}
  </div>
</article>
