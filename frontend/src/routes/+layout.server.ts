import type { LayoutServerLoad } from './$types';

export const load: LayoutServerLoad = ({ locals }) => ({
  signInRequired: locals.signInRequired ?? false
});
