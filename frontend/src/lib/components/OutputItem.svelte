<!-- One finished file with where it came from and under which licence. -->
<script lang="ts">
  import type { Output } from '#lib/api/types.ts';
  import { formatBytes, formatSeconds } from '#lib/format.ts';
  import Icon from './ui/Icon.svelte';

  let { output, label }: { output: Output; label: string } = $props();
  const { origin, measured } = $derived(output);
</script>

<div class="space-y-2 rounded-control border border-line bg-surface-2 p-2">
  <audio controls preload="metadata" src={output.url} class="w-full" aria-label={label}></audio>
  <div class="flex flex-wrap items-center gap-2">
    {#if origin.type === 'generated'}
      <span class="chip">{origin.model}</span>
    {:else}
      <span class="chip">{origin.source}</span>
    {/if}
    <a class="chip underline" href={origin.licence.url} target="_blank" rel="external noreferrer">
      {origin.licence.id}
    </a>
    {#if origin.licence.home_use_only}<span class="chip chip-warn">Home use only</span>{/if}
    <a class="btn-sm ml-auto" href={output.url} rel="external" download>
      <Icon name="download" />
      Save
    </a>
  </div>
  <p class="text-meta text-fg-2">
    {formatSeconds(measured.seconds)}, {measured.sample_rate / 1000} kHz, {formatBytes(
      output.bytes
    )}{#if measured.loudness_lufs !== null}, {measured.loudness_lufs} LUFS{/if}
  </p>
  {#if origin.type === 'generated'}
    <p class="text-meta text-fg-3">
      Asked for {formatSeconds(origin.asked.seconds)}{#if origin.asked.bpm}, {origin.asked.bpm} BPM{/if}{#if origin.asked.key},
        {origin.asked.key}{/if}{#if origin.seed !== null}. Seed {origin.seed}{/if}
    </p>
  {:else}
    <p class="text-meta break-words text-fg-3">{origin.attribution}</p>
    {#if origin.preview}
      <p class="text-meta text-fg-3">This is the source's preview, not its original file.</p>
    {/if}
  {/if}
</div>
