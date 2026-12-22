import type { APIRoute } from "astro";
import { loadSourcePages } from "../lib/data";
import { LAUNCHED } from "../lib/launch";
import { loadNotes } from "../lib/notes";
import { OBSERVATIONS } from "../lib/observations";
import { sitemap } from "../lib/sitemap";

export const GET: APIRoute = async ({ site }) => {
  const paths = [
    "/",
    "/search/",
    "/platforms/",
    ...loadSourcePages().map(({ key }) => `/platforms/${key}/`),
    ...OBSERVATIONS.map(({ href }) => href),
    "/control-room/",
    ...(await loadNotes()).map(({ id }) => `/control-room/${id}/`),
    "/method/",
  ];
  return new Response(sitemap(LAUNCHED ? paths : [], site!), { headers: { "Content-Type": "application/xml" } });
};
