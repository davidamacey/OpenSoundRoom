import { render } from 'svelte/server';
import { describe, expect, it } from 'vitest';
import { draftOf, musicModel, operationOf } from '../testData';
import DraftEditor from './DraftEditor.svelte';

const draw = (draft: ReturnType<typeof draftOf>) =>
  render(DraftEditor, {
    props: {
      draft,
      operation: operationOf('music', [musicModel]),
      ongenerate: () => {},
      onsave: () => {},
      ondiscard: () => {}
    }
  }).body;

describe('DraftEditor', () => {
  it('shows what was prepared, to change before it is made', () => {
    const html = draw(draftOf({}));

    expect(html).toContain('a slow waltz');
    expect(html).toContain('value="96"');
    for (const action of ['Generate', 'Save', 'Discard']) expect(html).toContain(action);
  });

  it('says how long the result will be', () => {
    expect(draw(draftOf({}))).toContain('Expected: 30 s');
    expect(draw(draftOf({ count: 3 }))).toContain('Expected: 3 variants of 30 s');
  });
});
