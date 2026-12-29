<!-- Provenance: the layout is OpenAudio's frontend/src/lib/components/shell/AboutDialog.svelte. -->
<script lang="ts">
  import { APP_NAME, SOURCE_URL } from '#lib/app.ts';
  import Modal from '../Modal.svelte';

  let { onclose }: { onclose: () => void } = $props();
</script>

<Modal title="About {APP_NAME}" {onclose}>
  <div class="space-y-5 text-body text-fg-2">
    <div class="flex items-center gap-4 rounded-card border border-accent-line bg-accent-soft p-4">
      <img src="/favicon.svg" alt="" class="size-14 shrink-0" />
      <div>
        <p class="text-title font-semibold text-fg-1">Music and sound effects</p>
        <p>Made on your own server, each with the model and licence it came from.</p>
      </div>
    </div>
    <p class="border-t border-line pt-3 text-meta text-fg-3">
      {APP_NAME}
      {__APP_VERSION__} is licensed AGPL-3.0-or-later;
      <a class="underline" href={SOURCE_URL} target="_blank" rel="external noreferrer">
        source code
      </a>. Interface styling from OpenAudio, OpenSpeakers and Cropwright (AGPL-3.0). Icons by
      Lucide (ISC). Fonts Inter and JetBrains Mono (OFL-1.1).
    </p>
  </div>
</Modal>
