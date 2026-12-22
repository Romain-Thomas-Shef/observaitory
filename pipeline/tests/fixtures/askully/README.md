# Askully test files

Taken from [askully.org](https://askully.org) on 2026-12-19: its list of posts (`/posts/`) and the pages of five posts (`/posts/ASK-2612.<n>/`). Posts are under the licence each chose (CC BY 4.0, or CC BY-NC-ND 4.0 for `ASK-2612.00017`).

Changed for the tests: only the five posts are kept in the list, and its count says five; authors' names are replaced by `Person One`… (two posts share `Person Two`, to test that submitters are counted once), ORCID links and badges are removed, previews and the lists of checks are `[left out]`, GitHub accounts in links are `account`, and a personal site's host is `example.github.io`. Each page keeps only its header line, title, details (domain and how the work was generated, as written) and "Also posted at" links.

Added on 2026-12-22, when the list had grown past 20 posts and was split into pages: `list-page-2.html`, from the second page (`/posts/?page=2`), and the page of its last post, `ASK-2612.00001` (CC BY 4.0), changed in the same ways. Only that post is kept, by `Person Five`, and the count says it is the sixth of six. The submitter's name is also taken out of the PDF's file name. The tests give `list.html` the matching count and the site's "Older →" link when they need two pages.
