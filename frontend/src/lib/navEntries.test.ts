import { describe, expect, it } from 'vitest';
import { currentEntry } from './navEntries';

describe('currentEntry', () => {
  it.each([
    ['/', '/'],
    ['/models', '/models'],
    ['/models/fake-music', '/models'],
    ['/modelsx', ''],
    ['/nowhere', '']
  ])('puts %s under %j', (path, entry) => {
    expect(currentEntry(path)).toBe(entry);
  });
});
