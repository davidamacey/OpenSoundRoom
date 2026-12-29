<!-- One search result with its licence and credit. -->
<script lang="ts">
  import type { LibraryItem } from '#lib/api/types.ts';
  import { formatSeconds } from '#lib/format.ts';

  let { item, added, onadd }: { item: LibraryItem; added: boolean; onadd: () => void } = $props();
</script>

<li class="surface space-y-2 p-3">
  <div class="flex flex-wrap items-start gap-2">
    <h3 class="min-w-0 flex-1 text-body font-medium break-words">{item.title}</h3>
    <a class="chip underline" href={item.licence.url} target="_blank" rel="external noreferrer">
      {item.licence.id}
    </a>
    {#if item.licence.home_use_only}<span class="chip chip-warn">Home use only</span>{/if}
    <button type="button" class="btn-sm" disabled={added} onclick={onadd}>
      {added ? 'Added' : 'Add'}
    </button>
  </div>
  <p class="text-meta text-fg-2">
    {item.creator ?? 'Unknown creator'}{#if item.seconds}, {formatSeconds(
        item.seconds
      )}{/if}{#if item.bpm},
      {item.bpm} BPM as the source states it{/if}.
    <a class="underline" href={item.page_url} target="_blank" rel="external noreferrer">
      Its page
    </a>
  </p>
  {#if item.preview_url}
    <audio controls preload="none" src={item.preview_url} class="w-full" aria-label={item.title}
    ></audio>
  {/if}
  <p class="text-meta break-words text-fg-3">{item.attribution}</p>
</li>
