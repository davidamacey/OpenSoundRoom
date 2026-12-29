import { render } from 'svelte/server';
import { describe, expect, it } from 'vitest';
import LibrarySourceForm from './LibrarySourceForm.svelte';

const draw = (source: 'openverse' | 'freesound', key_set: boolean) =>
  render(LibrarySourceForm, {
    props: { state: { source, enabled: true, key_set }, onchange: async () => true }
  }).body;

describe('LibrarySourceForm', () => {
  it('says that a key is set and offers to remove it, without any of it', () => {
    const html = draw('freesound', true);
    expect(html).toContain('Key is set');
    expect(html).toContain('Remove key');
    expect(html).not.toMatch(/type="password"[^>]*value="[^"]+"/);
  });

  it('asks for a client id only where the source has one', () => {
    expect(draw('openverse', false)).toContain('Client ID');
    expect(draw('freesound', false)).not.toContain('Client ID');
    expect(draw('freesound', false)).not.toContain('Remove key');
  });
});
