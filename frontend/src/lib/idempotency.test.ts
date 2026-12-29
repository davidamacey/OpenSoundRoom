import { describe, expect, it } from 'vitest';
import { keyFor } from './idempotency';

describe('keyFor', () => {
  it('keeps the key for the same request and changes it for another', () => {
    const first = keyFor('a', null);
    expect(first.key).toMatch(/^[0-9a-f]{32}$/);
    expect(keyFor('a', first).key).toBe(first.key);
    expect(keyFor('b', first).key).not.toBe(first.key);
  });
});
