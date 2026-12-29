<!-- One library: whether it is searched, and its key, which can be set and never read back. -->
<script lang="ts">
  import type { LibrarySourceState, PreferencesChange } from '#lib/api/types.ts';

  let {
    state: source,
    busy = false,
    onchange
  }: {
    state: LibrarySourceState;
    busy?: boolean;
    /** Resolves to true when the change was stored. */
    onchange: (change: NonNullable<PreferencesChange['sources']>[number]) => Promise<boolean>;
  } = $props();

  const NAMES = { openverse: 'Openverse', freesound: 'Freesound' };

  let clientId = $state('');
  let key = $state('');
  const name = $derived(NAMES[source.source]);

  async function save(event: SubmitEvent) {
    event.preventDefault();
    if (busy || !key) return;
    const stored = await onchange({
      source: source.source,
      key,
      ...(clientId && { client_id: clientId })
    });
    if (stored) {
      key = '';
      clientId = '';
    }
  }
</script>

<form class="surface space-y-2 p-3" onsubmit={save}>
  <div class="flex flex-wrap items-center gap-2">
    <h3 class="min-w-0 flex-1 text-body font-medium">{name}</h3>
    <span class="chip {source.key_set ? 'chip-success' : ''}">
      {source.key_set ? 'Key is set' : 'No key'}
    </span>
  </div>
  <label class="flex min-h-8 items-center gap-2 text-body">
    <input
      type="checkbox"
      checked={source.enabled}
      onchange={(event) =>
        onchange({ source: source.source, enabled: event.currentTarget.checked })}
    />
    Search {name}
  </label>
  {#if source.source === 'openverse'}
    <label class="block">
      <span class="label">Client ID</span>
      <input class="input" autocomplete="off" maxlength="200" bind:value={clientId} />
    </label>
  {/if}
  <label class="block">
    <span class="label">{source.source === 'openverse' ? 'Client secret' : 'API key'}</span>
    <input class="input" type="password" autocomplete="off" maxlength="500" bind:value={key} />
  </label>
  <div class="flex justify-end gap-2">
    {#if source.key_set}
      <button
        type="button"
        class="btn-sm btn-ghost"
        onclick={() => onchange({ source: source.source, key: '' })}
      >
        Remove key
      </button>
    {/if}
    <button type="submit" class="btn-sm" aria-disabled={busy || !key}>Save key</button>
  </div>
</form>
