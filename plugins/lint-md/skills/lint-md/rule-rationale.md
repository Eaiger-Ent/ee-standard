# Rule rationale

Read by Step 2 of `SKILL.md` after it writes `.markdownlint.yaml`. Tell the user why each rule
is set:

- `MD013` (line-length) — capped at 250 chars; code blocks and tables exempt.
- `MD024` (no-duplicate-heading) — `siblings_only: true` permits repeated headings under different parent sections.
- `MD025` (single-title) — `front_matter_title: ""` stops a front-matter `title:` (OKF metadata, which ADRs carry) counting as a heading. This is not a loosening: two `#` headings in a body still fail.
- `MD060` (table-column-style) — `compact` enforces `| --- | --- |` separator style.
- `MD050` (strong-style) — pinned to `asterisk` instead of the default `consistent`, which only matches whichever style a file happens to use first
  and misses bare dunder identifiers (`__init__.py`, `__tests__`) that markdown-it parses as strong emphasis. Wrap them in backticks.
  Exception: structured-data `.md` files (e.g. YAML-parsed pipeline-registry docs) — add an ignore entry to `.markdownlint-cli2.yaml` instead (Step 2b), since backticks there are real command-substitution syntax.
