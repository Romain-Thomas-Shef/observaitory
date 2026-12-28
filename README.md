<img src="site/public/favicon.svg" alt="The observAItory logo: a ringed planet with a robot's face" width="96" height="96">

# The observAItory

**Observing AI-assisted research.**

Research made with the help of AI is now posted on many new platforms. The observAItory keeps a daily record of what appears on them and shows it on one website: how much is posted on each, which AI models are declared, and which contributions on different platforms address the same problem. It is open to all sciences; most of what it follows today is mathematics.

Names of people are not collected, though some can appear in a title or a link. Every contribution links to its page on the platform.

## What the site shows

- **Overview:** the five largest platforms in numbers, and the contributions of every platform over time, with AI news on the same chart.
- **A page for each platform:** contributions each day, submitters, categories, the AI declared where the platform gives it, and a few contributions at random.
- **Search** over every contribution, by words or by identifier (DOI, arXiv, OEIS, Erdős problem…).
- **Observations**, figures on one subject: which AI is declared over time, the Erdős problems, the OEIS sequences, and a sky map of astronomical objects.
- **Method:** what is counted, and how.

## How it works

Everything is made of files: there is no server and no database.

1. **Every day**, GitHub Actions asks each platform what is new or changed, and stores it in [`data/snapshots/`](data/snapshots) as Parquet files. Only details such as titles, links, dates, categories, identifiers and declared AI models are kept, never the papers.
2. **Contributions are matched** across platforms when they are the same work or address the same problem. Some matches are missed.
3. **The site is built** from these files, which is when the data behind the figures and the search is prepared.

Stored snapshots are never edited. A platform's first one holds everything, and each later one only what changed since.

| Folder | What it holds |
|---|---|
| [`pipeline/`](pipeline) | Python: fetching, matching, and the data behind each page |
| [`site/`](site) | the website, made with [Astro](https://astro.build) |
| [`data/`](data) | the daily snapshots, the number of submitters, the matches and the AI news |
| [`skills/`](skills) | an agent skill that reads the data on the user's computer: search and counts, read-only |
| [`docs/sources/`](docs/sources) | notes on how each platform can be read |
| [`changelog/`](changelog) | the prompts behind each pull request, except the automatic ones, as the project is built with [Claude Code](https://claude.com/claude-code) |

## Run the site

You need [uv](https://docs.astral.sh/uv/), which installs Python 3.12 if needed, and [Node.js](https://nodejs.org/) 24 or later.

```bash
uv sync
cd site
npm install
npm run dev
```

The site then opens at http://localhost:4321 with the official data. `npm run dev:example` shows made-up data instead, labelled as such.

To try fresh data, fetch it from the main folder, then start the site with it. It goes to `local-data/`, which git ignores.

```bash
uv run python -m pipeline.run --source skydex --local
cd site && npm run dev:local
```

## Contribute

[`spec.md`](spec.md) says what the project does and why, and [`CLAUDE.md`](CLAUDE.md) how changes are made. Before opening a pull request, run the checks:

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
cd site && npm test && npm run build
```

## Corrections and removal

If something is wrong, or you want a contribution of yours left out, [open an issue](https://github.com/Romain-Thomas-Shef/observaitory/issues) or write to admin@observaitory.org.

## Licence

The code is under the [MIT licence](LICENSE). The data is under [CC BY 4.0](data/LICENSE.md), subject to each platform's own terms; the records of Left to Solve are under CC BY-SA 4.0.
