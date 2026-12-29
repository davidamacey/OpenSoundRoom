// Provenance: copied from OpenPapers' frontend/vite.config.ts (commit 18bf766).
import adapter from '@sveltejs/adapter-node';
import { sveltekit } from '@sveltejs/kit/vite';
import tailwindcss from '@tailwindcss/vite';
import { vitePreprocess } from '@sveltejs/vite-plugin-svelte';
import { defineConfig } from 'vite';

// The Tailwind plugin is OpenAudio's (frontend/vite.config.ts). npm sets the version for its scripts.
export default defineConfig({
  define: { __APP_VERSION__: JSON.stringify(process.env.npm_package_version ?? 'dev') },
  // The policy below allows no `data:` fonts, so the small font subsets stay files.
  build: { assetsInlineLimit: (file) => (/\.woff2?$/.test(file) ? false : undefined) },
  plugins: [
    tailwindcss(),
    sveltekit({
      preprocess: vitePreprocess(),
      adapter: adapter(),
      csp: {
        directives: {
          'default-src': ['self'],
          'style-src': ['self', 'unsafe-inline'],
          'img-src': ['self', 'data:'],
          // Previews of the library search are played from the library's own server.
          'media-src': [
            'self',
            'blob:',
            'https://freesound.org',
            'https://cdn.freesound.org',
            'https://*.jamendo.com',
            'https://upload.wikimedia.org'
          ],
          'form-action': ['self'],
          'base-uri': ['none'],
          'frame-ancestors': ['none']
        }
      }
    })
  ]
});
