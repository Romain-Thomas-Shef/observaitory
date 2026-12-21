import { defineConfig } from "astro/config";
import review from "./src/review/integration.ts";

export default defineConfig({
  site: "https://observaitory.org",
  output: "static",
  devToolbar: { enabled: false },
  // The review page of title proposals, in the dev server only (spec.md §10.1).
  integrations: [review()],
});
