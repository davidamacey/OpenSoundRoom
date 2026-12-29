/** The shape of the ids the API gives out. */
export const ID = '[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}';

export function isId(text: string): boolean {
  return new RegExp(`^${ID}$`).test(text);
}
