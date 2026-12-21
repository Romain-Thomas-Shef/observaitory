/**
 * The review page, in the dev server only (spec.md §10.1). The build never sees it, so it is
 * never on the site. Its decisions are written to data/overrides.yaml by `/review/save`.
 */
import { existsSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import type { IncomingMessage, ServerResponse } from "node:http";
import { resolve } from "node:path";
import type { AstroIntegration } from "astro";
import { addReview, removeReview, type Review } from "./overrides.ts";

export const OVERRIDES = resolve(import.meta.dirname, "../../../data/overrides.yaml");

function read(): string {
  return existsSync(OVERRIDES) ? readFileSync(OVERRIDES, "utf-8") : "";
}

function body(request: IncomingMessage): Promise<string> {
  return new Promise((done, fail) => {
    let text = "";
    request.on("data", (chunk) => (text += chunk));
    request.on("end", () => done(text));
    request.on("error", fail);
  });
}

const ID = /^[a-z0-9_-]+:\S+$/;

/** Save one review, or take one back with `undo`. Anything else is refused. */
async function save(request: IncomingMessage, response: ServerResponse): Promise<void> {
  try {
    if (request.method !== "POST") throw new Error("POST only");
    const { action, records, score } = JSON.parse(await body(request));
    if (!Array.isArray(records) || records.length !== 2 || !records.every((id) => ID.test(id)))
      throw new Error("two record ids");
    let text: string;
    if (action === "undo") text = removeReview(read(), records);
    else if (action === "match" || action === "split") {
      if (typeof score !== "number") throw new Error("a score");
      const day = new Date().toISOString().slice(0, 10);
      text = addReview(read(), { action, records, score, day } as Review);
    } else throw new Error("match, split or undo");
    // With its last entry taken back, the file goes, as before the first review.
    if (text) writeFileSync(OVERRIDES, text);
    else rmSync(OVERRIDES, { force: true });
    response.statusCode = 200;
    response.end("saved");
  } catch (error) {
    response.statusCode = 400;
    response.end(String(error));
  }
}

export default function review(): AstroIntegration {
  return {
    name: "observaitory-review",
    hooks: {
      "astro:config:setup": ({ command, injectRoute }) => {
        if (command !== "dev") return;
        injectRoute({ pattern: "/review", entrypoint: new URL("./review.astro", import.meta.url) });
      },
      "astro:server:setup": ({ server }) => {
        server.middlewares.use("/review/save", (request, response) => void save(request, response));
      },
    },
  };
}
