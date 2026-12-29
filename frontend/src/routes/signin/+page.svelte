<!-- The household passphrase, when one is set. Provenance: OpenUpscale's SignIn.svelte. -->
<script lang="ts">
  import { APP_NAME } from '#lib/app.ts';

  let { data, form } = $props();
</script>

<svelte:head><title>Sign in | {APP_NAME}</title></svelte:head>

<div class="mx-auto flex min-h-dvh max-w-sm flex-col justify-center p-4">
  <form class="surface space-y-3 p-4" method="POST" action="?/signin">
    <h1 class="flex items-center gap-2 text-title font-semibold">
      <img src="/favicon.svg" alt="" class="size-6" />
      {APP_NAME}
    </h1>
    <input type="hidden" name="next" value={form?.next ?? data.next} />
    <label class="block space-y-1 text-body">
      <span>Household passphrase</span>
      <input
        class="input w-full"
        type="password"
        name="passphrase"
        autocomplete="current-password"
        maxlength="200"
        required
      />
    </label>
    {#if form?.message}
      <p class="text-body text-danger-text" role="alert">{form.message}</p>
    {/if}
    <button type="submit" class="btn btn-primary w-full">Sign in</button>
  </form>
</div>
