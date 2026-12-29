import { forward } from '#lib/server/forward.ts';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = forward;
export const POST: RequestHandler = forward;
export const PATCH: RequestHandler = forward;
export const DELETE: RequestHandler = forward;
