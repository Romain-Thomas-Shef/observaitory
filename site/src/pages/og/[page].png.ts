/** Link preview images, one per page (spec.md §8.2.1). Built at build time only. */
import type { APIRoute, GetStaticPaths } from "astro";
import { loadActivity } from "../../lib/activity-data";
import { loadAiPairs } from "../../lib/aipairs-data";
import { loadAiWeeks } from "../../lib/aiweeks";
import { loadOpenWeights } from "../../lib/openweights";
import { loadAreas } from "../../lib/areas-data";
import { loadOverview, loadSourcePages } from "../../lib/data";
import { loadBoard } from "../../lib/erdos";
import { loadStrip } from "../../lib/oeis";
import { HIGHLIGHTED, largestSources, sourceColors } from "../../lib/overview";
import { loadSky } from "../../lib/sky";
import { platforms } from "../../lib/submitters";
import { loadNotes } from "../../lib/notes";
import { aiCard, aiPairsCard, controlRoomCard, noteCard, openWeightsCard, erdosCard, areasCard, oeisCard, overviewCard, returningCard, skyCard, sourceCard, sourcesCard, submittersCard, toPng } from "../../og/card";

export const getStaticPaths: GetStaticPaths = async () => {
  const overview = loadOverview();
  const pages = loadSourcePages();
  const colours = sourceColors(overview);
  return [
    { params: { page: "index" }, props: { svg: overviewCard(overview, largestSources(overview, HIGHLIGHTED), colours) } },
    { params: { page: "platforms" }, props: { svg: sourcesCard(pages, colours) } },
    { params: { page: "observations-ai" }, props: { svg: aiCard(loadAiWeeks()) } },
    { params: { page: "observations-open-weights" }, props: { svg: openWeightsCard(loadOpenWeights()) } },
    { params: { page: "observations-ai-together" }, props: { svg: aiPairsCard(loadAiPairs()) } },
    {
      params: { page: "observations-submitters" },
      props: { svg: submittersCard(platforms(pages, colours, overview.snapshot), overview.snapshot) },
    },
    { params: { page: "observations-returning" }, props: { svg: returningCard(loadActivity(), overview.snapshot) } },
    {
      params: { page: "observations-math-areas" },
      props: { svg: areasCard(loadAreas("mathematics"), ["Mathematics,", "by area"], ["contributions in", "mathematics"]) },
    },
    {
      params: { page: "observations-cs-areas" },
      props: { svg: areasCard(loadAreas("computer-science"), ["Computer science,", "by area"], ["contributions in", "computer science"]) },
    },
    { params: { page: "observations-erdos" }, props: { svg: erdosCard(loadBoard()) } },
    { params: { page: "observations-oeis" }, props: { svg: oeisCard(loadStrip()) } },
    { params: { page: "observations-sky" }, props: { svg: skyCard(loadSky()) } },
    ...pages.map((p) => ({ params: { page: p.key }, props: { svg: sourceCard(p) } })),
    { params: { page: "control-room" }, props: { svg: controlRoomCard() } },
    ...(await loadNotes()).map((n) => ({ params: { page: `control-room-${n.id}` }, props: { svg: noteCard(n.title, n.date) } })),
  ];
};

export const GET: APIRoute = ({ props }) =>
  new Response(new Uint8Array(toPng(props.svg as string)), { headers: { "Content-Type": "image/png" } });
