# Pastdex test files

Taken from [dexes-org/pastdex](https://github.com/dexes-org/pastdex) at commit `c4224db` (2027-01-01), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Each finding's page at `https://pastdex.org/<id>` names its authors.

Changed for the tests, as for Earthdex: only the header fields we need are kept, text is removed, accounts are replaced by `@person-1` and so on, credit lines keep only the names of AI, and the lists of files are shortened. `@person-3_x` stands for a handle with an underscore, as in the original.

`added.log` is the output of `git log --diff-filter=A --format=%x00%B%x01 --name-only` for these files, without the commit texts and people's names.
