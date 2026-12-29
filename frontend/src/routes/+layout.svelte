<!-- Provenance: the shell is OpenAudio's frontend/src/routes/+layout.svelte. -->
<script lang="ts">
  import { page } from '$app/state';
  import { announcer } from '#lib/announce.svelte.ts';
  import AppSidebar from '#lib/components/shell/AppSidebar.svelte';
  import '../app.css';

  let { data, children } = $props();
  const signingIn = $derived(page.url.pathname === '/signin');
</script>

<a
  href="#main"
  class="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-control focus:bg-surface-3 focus:px-3 focus:py-2"
>
  Skip to content
</a>
<p class="sr-only" role="status">{announcer.text}</p>
<div class="min-h-dvh md:flex">
  {#if !signingIn}<AppSidebar signOut={data.signInRequired} />{/if}
  <div class="min-w-0 flex-1">
    <main id="main" tabindex="-1">
      {@render children()}
    </main>
  </div>
</div>
