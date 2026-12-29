<!-- The options of a draft, to change and then approve. A new version is a new editor. -->
<script lang="ts">
  import { untrack } from 'svelte';
  import type { MusicRequest, Operation, SoundDraft, SoundEffectRequest } from '#lib/api/types.ts';
  import { chosenModel, defaultSeconds, editedParams, valuesOf } from '#lib/sound.ts';
  import MakeForm from './MakeForm.svelte';

  type Params = MusicRequest['params'] | SoundEffectRequest['params'];

  let {
    draft,
    operation,
    busy = false,
    refused = null,
    ongenerate,
    onsave,
    ondiscard
  }: {
    draft: SoundDraft;
    operation: Operation;
    busy?: boolean;
    refused?: string | null;
    ongenerate: (params: Params) => void;
    onsave: (params: Params) => void;
    ondiscard: () => void;
  } = $props();

  // The editor is made anew for another version, so the first value is the one to edit.
  const values = $state(untrack(() => valuesOf(draft.params)));
  const model = $derived(chosenModel(operation, values.model));
  const seconds = $derived(
    values.seconds ?? (model ? defaultSeconds(draft.operation, model) : draft.params.seconds)
  );
  const expected = $derived(
    values.count > 1 ? `${values.count} variants of ${seconds} s` : `${seconds} s`
  );
  const edited = () => editedParams(draft.operation, draft.params, values, model!);
</script>

<p class="mb-2 text-meta text-fg-2">Expected: {expected}</p>
<MakeForm
  {operation}
  draft={values}
  {busy}
  {refused}
  submitLabel="Generate"
  onsubmit={() => ongenerate(edited())}
>
  {#snippet actions()}
    <button
      type="button"
      class="btn"
      aria-disabled={busy}
      onclick={() => !busy && onsave(edited())}
    >
      Save
    </button>
    <button type="button" class="btn btn-ghost" onclick={ondiscard}>Discard</button>
  {/snippet}
</MakeForm>
