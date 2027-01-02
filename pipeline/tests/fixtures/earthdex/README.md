# Earthdex test files

Taken from [dexes-org/earthdex](https://github.com/dexes-org/earthdex) at commit `f786c18` (2027-01-01), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Each finding's page at `https://earthdex.org/<id>` names its authors.

Changed for the tests: only the header fields we need are kept, text is removed, accounts are replaced by `@person-1` and so on, credit lines keep only the names of AI (and, in one finding, the words around them), and the lists of files are shortened.

`added.log` is the output of `git log --diff-filter=A --format=%x00%B%x01 --name-only` for these files, without the commit texts and people's names; the AI trailers are as written.
