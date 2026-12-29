<!-- The controls of one operation, as far as the chosen model has them. -->
<script lang="ts">
  import { resolve } from '$app/paths';
  import type { Snippet } from 'svelte';
  import type { Operation, SoundOperation } from '#lib/api/types.ts';
  import { chosenModel, controlsFor, defaultSeconds, KEYS, type Draft } from '#lib/sound.ts';

  let {
    operation,
    draft = $bindable(),
    busy = false,
    refused = null,
    submitLabel = 'Make',
    actions,
    onsubmit
  }: {
    operation: Operation;
    draft: Draft;
    busy?: boolean;
    /** The parameter the server refused, as `params.bpm`. */
    refused?: string | null;
    submitLabel?: string;
    /** More buttons beside the submit button. */
    actions?: Snippet;
    onsubmit: () => void;
  } = $props();

  const model = $derived(chosenModel(operation, draft.model));
  const has = $derived(model ? controlsFor(model) : null);
  const invalid = (name: string) => (refused === `params.${name}` ? true : undefined);
  const reason = $derived(
    !operation.ready ? operation.reason : model?.ready === false ? model.reason : null
  );
</script>

{#if !model || !has}
  <p class="surface p-3 text-body text-warn-text">
    {operation.reason ?? 'There is no model for this yet.'}
    <a class="underline" href={resolve('/models')}>Models</a>
  </p>
{:else}
  <form
    class="surface space-y-3 p-3"
    onsubmit={(event) => {
      event.preventDefault();
      if (!busy && !reason) onsubmit();
    }}
  >
    <label class="block">
      <span class="label">Describe the {operation.id === 'music' ? 'music' : 'sound'}</span>
      <textarea
        class="input"
        name="prompt"
        rows="3"
        required
        maxlength="2000"
        aria-invalid={invalid('prompt')}
        bind:value={draft.prompt}></textarea>
    </label>
    <div class="grid grid-cols-2 gap-3 md:grid-cols-4">
      <label>
        <span class="label">Model</span>
        <select
          class="select"
          name="model"
          value={model.id}
          onchange={(event) => (draft.model = event.currentTarget.value)}
        >
          {#each operation.models as one (one.id)}
            <option value={one.id}>{one.name}{one.ready ? '' : ' (not ready)'}</option>
          {/each}
        </select>
      </label>
      <label>
        <span class="label">
          Seconds ({model.limits.min_seconds} to {model.limits.max_seconds})
        </span>
        <input
          class="input"
          type="number"
          name="seconds"
          step="any"
          min={model.limits.min_seconds}
          max={model.limits.max_seconds}
          placeholder={String(defaultSeconds(operation.id as SoundOperation, model))}
          aria-invalid={invalid('seconds')}
          bind:value={draft.seconds}
        />
      </label>
      <label>
        <span class="label">Variants</span>
        <input
          class="input"
          type="number"
          name="count"
          required
          min="1"
          max={model.limits.max_count}
          aria-invalid={invalid('count')}
          bind:value={draft.count}
        />
      </label>
      <label>
        <span class="label">File type</span>
        <select class="select" name="format" bind:value={draft.format}>
          <option value="flac">FLAC</option>
          <option value="wav">WAV</option>
        </select>
      </label>
      {#if operation.id === 'music' && has.bpm}
        <label>
          <span class="label">Tempo in BPM (optional)</span>
          <input
            class="input"
            type="number"
            name="bpm"
            min={has.bpm.min}
            max={has.bpm.max}
            aria-invalid={invalid('bpm')}
            bind:value={draft.bpm}
          />
        </label>
      {/if}
      {#if operation.id === 'music' && has.key}
        <label>
          <span class="label">Key (optional)</span>
          <select class="select" name="key" aria-invalid={invalid('key')} bind:value={draft.key}>
            <option value="">Any</option>
            {#each KEYS as key (key)}<option value={key}>{key}</option>{/each}
          </select>
        </label>
      {/if}
    </div>
    {#if has.seed || (operation.id === 'music' && has.lyrics)}
      <details>
        <summary class="cursor-pointer text-meta text-fg-2">Advanced</summary>
        <div class="mt-2 space-y-3">
          {#if operation.id === 'music' && has.lyrics}
            <label class="block">
              <span class="label">Lyrics (left empty, the music is instrumental)</span>
              <textarea
                class="input"
                name="lyrics"
                rows="4"
                maxlength="4000"
                aria-invalid={invalid('lyrics')}
                bind:value={draft.lyrics}></textarea>
            </label>
          {/if}
          {#if has.seed}
            <label class="block max-w-xs">
              <span class="label">Seed (empty: a random one)</span>
              <input
                class="input"
                type="number"
                name="seed"
                min="0"
                max="4294967295"
                aria-invalid={invalid('seed')}
                bind:value={draft.seed}
              />
            </label>
          {/if}
        </div>
      </details>
    {/if}
    <div class="flex flex-wrap items-center gap-3">
      <button type="submit" class="btn btn-primary" aria-disabled={busy || !!reason}>
        {busy ? 'Sending' : submitLabel}
      </button>
      {@render actions?.()}
      {#if reason}
        <p class="text-meta text-warn-text">
          {reason}. <a class="underline" href={resolve('/models')}>Models</a>
        </p>
      {/if}
    </div>
  </form>
{/if}
