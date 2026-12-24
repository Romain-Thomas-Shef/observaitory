# Skydex test files

Taken from [macrogrants/skydex](https://github.com/macrogrants/skydex) at commit `421d13b` (2026-12-19), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Each finding's page at `https://skydex.org/<id>` names its authors.

Changed for the tests: only the header fields we need are kept, text and authors' names are removed, and the lists of files are shortened. The `---` stuck to the end of a line in `jwst-hst-muse-cool-j0335-1927.md` is in the original file.

`added.log` is the output of `git log --diff-filter=A --format=%x00%B%x01 --name-only -- findings/` for these files, from a clone of the same commit. Commit texts and people's names are replaced; the AI trailers are as written. The first commit, which adds `fashi-zoa-465-galaxies.md` again, is made up, to show that only the oldest adding commit is read.

`code.json` lists two of the folders in `findings/code/` (hashes made up). `files/findings/code/fashi-zoa-465-galaxies/catalog.csv` keeps the first 3 of its 465 rows. The `coords` of three findings are as in the original files.

`tables/` holds five batches from commit `b6627ae` (2026-12-23): the header fields we need in `finding.md`, and their tables with every row but only some columns. They are a null result, a list in a table of another name, two tables of the same objects, a table of control objects, and 17 observations of one of 17 objects.
