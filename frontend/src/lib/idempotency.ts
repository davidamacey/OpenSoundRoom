/**
 * One key per thing asked: a request that got no answer is sent again under the same key.
 * `randomUUID` needs a secure context, which a plain http address in the house is not.
 */
export function keyFor(body: string, last: { body: string; key: string } | null) {
  if (last?.body === body) return last;
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return { body, key: Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('') };
}
