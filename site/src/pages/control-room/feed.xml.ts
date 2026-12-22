import type { APIRoute } from "astro";
import { atomFeed } from "../../lib/controlroom";
import { loadNotes } from "../../lib/notes";

// The Control Room's feed (spec.md §8.5).
export const GET: APIRoute = async ({ site }) =>
  new Response(atomFeed(await loadNotes(), site!), { headers: { "Content-Type": "application/atom+xml; charset=utf-8" } });
