import { describe, expect, it } from 'vitest';
import { formatBytes, formatSeconds, formatTime } from './format';

describe('format', () => {
  it.each([
    [0, '0 B'],
    [999, '999 B'],
    [1500, '1.5 KB'],
    [30_100_000_000, '30.1 GB']
  ])('says %d bytes as %s', (bytes, text) => {
    expect(formatBytes(bytes)).toBe(text);
  });

  it.each([
    [8, '8 s'],
    [30.02, '30 s'],
    [185, '3 min 5 s'],
    [119.7, '2 min 0 s']
  ])('says %d seconds as %s', (seconds, text) => {
    expect(formatSeconds(seconds)).toBe(text);
  });

  it('says a time in UTC', () => {
    expect(formatTime('2026-12-26T20:39:40.5Z')).toBe('2026-12-26 20:39 UTC');
  });
});
