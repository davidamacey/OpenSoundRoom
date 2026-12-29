<script lang="ts">
  import { announce } from '#lib/announce.svelte.ts';
  import { send } from '#lib/api/client.ts';
  import type { Preferences, PreferencesChange, SoundOperation } from '#lib/api/types.ts';
  import LibrarySourceForm from '#lib/components/LibrarySourceForm.svelte';
  import Page from '#lib/components/Page.svelte';
  import ErrorState from '#lib/components/ui/ErrorState.svelte';
  import { formatBytes } from '#lib/format.ts';

  let { data } = $props();

  let settings = $derived(data.settings);
  let problem = $state('');
  let busy = $state(false);
  // Counts refusals: the controls are drawn again, with the stored values.
  let refusals = $state(0);

  const defaults: { field: `${SoundOperation}_model`; label: string; operation: SoundOperation }[] =
    [
      { field: 'music_model', label: 'Default for music', operation: 'music' },
      { field: 'sound_effect_model', label: 'Default for sound effects', operation: 'sound_effect' }
    ];

  async function change(sent: PreferencesChange) {
    busy = true;
    const reply = await send<Preferences>('PATCH', '/api/settings', sent);
    busy = false;
    problem = reply.ok ? '' : reply.message;
    if (reply.ok) settings = reply.data;
    else refusals += 1;
    if (reply.ok) announce('Saved');
    return reply.ok;
  }
</script>

<Page
  title="Settings"
  description="Defaults, libraries and the space the files use."
  problem={data.problem}
>
  {#if problem}<ErrorState message={problem} />{/if}
  <div class="space-y-6">
    {#if settings}
      {#key refusals}
        <section class="space-y-3">
          <h2 class="text-title font-semibold">Default models</h2>
          <div class="grid gap-3 md:grid-cols-2">
            {#each defaults as { field, label, operation } (field)}
              <label>
                <span class="label">{label}</span>
                <select
                  class="select"
                  name={field}
                  value={settings[field] ?? ''}
                  onchange={(event) => change({ [field]: event.currentTarget.value || null })}
                >
                  <option value="">The registry's default</option>
                  {#each data.models.filter( (m) => m.operations.includes(operation) ) as model (model.id)}
                    <option value={model.id}>{model.name}</option>
                  {/each}
                </select>
              </label>
            {/each}
          </div>
        </section>
        <section class="space-y-3">
          <h2 class="text-title font-semibold">Libraries</h2>
          <p class="text-body text-fg-2">
            A search sends your words to that library, outside this house.
          </p>
          <label class="flex min-h-8 items-center gap-2 text-body">
            <input
              type="checkbox"
              checked={settings.show_noncommercial}
              onchange={(event) => change({ show_noncommercial: event.currentTarget.checked })}
            />
            Also list sounds that forbid commercial use (NC)
          </label>
          <label class="flex min-h-8 items-center gap-2 text-body">
            <input
              type="checkbox"
              checked={settings.show_sharealike}
              onchange={(event) => change({ show_sharealike: event.currentTarget.checked })}
            />
            Also list sounds whose licence your work would have to carry on (SA)
          </label>
          <div class="card-grid">
            {#each settings.sources as source (source.source)}
              <LibrarySourceForm
                state={source}
                {busy}
                onchange={(one) => change({ sources: [one] })}
              />
            {/each}
          </div>
        </section>
      {/key}
    {/if}
    {#if data.storage}
      <section class="space-y-1">
        <h2 class="text-title font-semibold">Space</h2>
        <p class="text-body text-fg-2">
          Files kept: {data.storage.outputs}, using {formatBytes(data.storage.outputs_bytes)}.
          {formatBytes(data.storage.free_bytes)} are free.
        </p>
      </section>
    {/if}
  </div>
</Page>
