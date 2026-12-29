# Writing wiki pages

Follow these rules for every wiki edit. For a complete, validator-clean page, see [the page exemplar](example_page.md).

## Wiki layout

- Every folder containing wiki pages needs an `index.md` that links its pages and child folders and is linked from its parent `index.md`.
- Name concept pages in `snake_case` (`<concept>.md`).
- Reserved filenames (`index.md`, `_index.md`, `log.md`, `README.md`, `AGENTS.md` at any depth) need no concept frontmatter. A subfolder `index.md` has none (it opens with its `# Title` H1); the wiki-root `index.md` may carry OKF bundle metadata (`okf_version`, `title`, `description`, `license`), which edits must keep. `log.md` is an optional OKF changelog.
- In-wiki links may be relative (`../x.md`) or start at the wiki root (`/folder/x.md`); prefer relative.

## OKF page format

Every non-reserved `.md` file should follow the [Open Knowledge Format (OKF) specification](https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md) with YAML frontmatter and a non-empty `type` (without one, OKF does not treat the file as a concept and `check` warns `frontmatter_missing` or `missing_type`; add them to `error_on_warnings` to require them). Podarcis uses `title` and `description` for `podarcis.py index`, and omits YAML `sources:` in favor of footnotes as the single source of truth:

```markdown
---
type: concept                # concept, protocol, decision, metric, ...
title: Gene regulation
description: Transcriptional and post-transcriptional mechanisms controlling gene expression.
status: draft                # OKF lifecycle: draft, stable (default when absent), or deprecated
stale_after: 2027-01-15      # optional review date (YYYY-MM-DD or date-time with offset) for fast-moving internal docs
---
```

`type` is an open vocabulary. Reuse a type the wiki already uses (`open` shows the `types` allowlist if set) and add a new lowercase type only when none fits; if `types` is set, ask the user before extending it. Every page opens with a single `# <title>` H1 matching `title`, and no two pages may share a title.

`status: draft` marks a page that has not passed review. Give it to every page you create and to every page you rewrite substantially; following `podarcis.py review` settles when a page may leave it. Never remove `draft` or set another status on your own.

## Footnote citations

Every factual claim needs an inline `[^id]` footnote with a matching `[^id]:` definition. Place each marker right after the claim or figure it supports rather than as a catch-all at the end of a paragraph. On core concept pages, synthesize at least two independent sources when available. When summarizing a fact already sourced on another wiki page, link to that page instead.

- **Papers (`doi.org`, `openalex.org/W...`, `arxiv.org`, `pubmed.ncbi.nlm.nih.gov`):**
  - Tag each footnote `full-text` (with a locator such as `p. 4` or a section name) or `abstract-only`. When one source backs claims from different parts of it, give each group its own footnote and locator rather than one broad range such as `Sections 2–4`, so a checker can find each claim where the footnote says.
  - Never present quantitative or methodological claims from an `abstract-only` paper as verified facts. Under `search_mode: academic`, `abstract-only` and `retracted_paper` citations fail validation (`retracted_paper` warns in other modes; suppress it with page-level `ignore_warnings` only when documenting a retraction). `preprint_citation` warns on preprints—prefer the peer-reviewed DOI when one has been published.
  - Pair every `full-text` DOI, OpenAlex, or PubMed citation with an open-access PDF when one exists (`pdf_url` from `openalex_cli.py fetch`, arXiv, or PMC): `[DOI](https://doi.org/...) · [PDF](https://...) (p. 4, full-text)`.
  - For a paywalled paper supplied locally by the user, run `openalex_cli.py fetch <DOI> --file <pdf>` so fact-checkers read the same copy. Cite the DOI with `(p. 4, full-text)`, leave the `paper_missing_pdf` warning, and note it in your report.
- **Bibliographic metadata (`openalex.org/A...`, `I...`):** When an OpenAlex author or institution record supports only authorship or affiliation facts, tag it `(metadata-only, accessed YYYY-MM-DD)`.
- **Internal docs (Google Drive, Confluence):** These change over time, so cite a canonical URL with `(Section, accessed YYYY-MM-DD)`, or `(accessed YYYY-MM-DD)` for a whole document.
- **Repository files (GitLab, GitHub):** Pin the URL to the commit that last changed the cited path (`git log -1 --format=%H -- <path>`), not a branch, tag, or the repo's HEAD, and read the file at that commit (`git show <sha>:<path>`), not from the working tree. Include the short SHA in the footnote text without an access date, e.g. ``(commit `a1b2c3d`)`` or ``(L10–L42, commit `a1b2c3d`)``. The commit must be on the remote (`git branch -r --contains <sha>`); a WIP branch is fine. If it isn't, ask the user to push it, and leave the claim out until they do.
- **Another local wiki:** Cite the page by relative link and section, e.g. `[Protein requirements](../../wiki/nutrition/protein_requirements.md) (Daily intake)`; its own footnotes carry the primary sources.

## Diagrams and images

Like Wikipedia (`MOS:IMAGES`), add a figure only when it conveys structure that prose cannot.

- **When to add one:** A mechanism or pipeline of three or more interacting parts, a branching protocol, a state machine, a hierarchy, a numeric trend, or the milestones of related lines of work usually earns one figure, typically in its Mechanism or Architecture section. Skip definitional pages, `decision` pages without an architectural change, two-box diagrams, and diagrams that merely restate an adjacent list or table; a timeline's drawing is the one exception, since it shows the order and dependencies its table only lists. Budget: at most one figure per `##` section.
- **No original research (`WP:OI`):** Every node, edge, and label must restate a claim already cited in the prose or a table; cite it there first or drop it.
- **Caption:** Follow every figure with an italic caption line ending in the footnotes its content rests on, e.g. `*Figure: Regulatory layers from DNA to protein (original).*[^alberts_2022]`. A timeline's drawing instead carries its caption as alt text, since its table's rows already carry the citations.
- **Diagrams (`mermaid`):** Prefer inline ` ```mermaid ` blocks whenever Mermaid can draw the structure, such as nodes and edges, sequences, or states.
- **Charts (`xychart`):** Plot a numeric trend or comparison as a Mermaid `xychart` (bar or line) when its shape (growth, crossover, scaling) matters more than exact values; it may replace the table that would hold the same numbers. Take values only from cited text or tables, never read off a source's plot, and name each series (`line "p50" [...]`) so the legend labels it.
- **Timelines:** Give one project, or a set of related ones, a table with `Date` (`YYYY`, `YYYY-MM`, or `YYYY-MM-DD`) and `Track` columns, oldest first, where each track is a line of work and each row one cited outcome: a paper submitted, accepted, or presented, a thesis defended, a release, a first working prototype, or a headline result, never a progress update. Fold the small steps of one month into one row; future targets are allowed. An optional `Builds on` column names, comma-separated, what a milestone takes work from, only where a source says so: a track of the same table, or a link to the page of one that lives elsewhere; on a track's first row it marks where the track branched from, and on later rows what it merged in. `check` draws the table into `./assets/<page>_timeline.svg` (`_timeline-2.svg` for a second table), showing `Builds on` as edges and the other columns as written, and redraws it whenever the table changes; put it above the table as `![<caption> (original).](./assets/<page>_timeline.svg)` and commit it with the page.
- **Tracked images (`assets/`):** Commit binary or vector figures only when Mermaid cannot carry the information (scatter or log-scale plots, error bars, waveforms, screenshots, photos). Store them in a co-located `./assets/<page>_<slug>.svg` (or root `assets/` when shared across folders). Redraw plots from cited table numbers (`Table N`) rather than copying source figures.
- **Image licensing:** Every image's caption or cited footnote must state its terms:
  - `original`: drawn for the wiki from cited facts, without copying a source figure's layout.
  - `internal`: team documents or screenshots.
  - A reuse license (`public domain`, `CC0`, `CC BY`, or `CC BY-SA`) from Wikimedia Commons or an open-access paper, confirmed via OpenAlex `best_oa_location.license` (never assumed). Cite reused figures with their number and license: `[DOI](...) · [PDF](...) (Fig. 3, CC BY 4.0, adapted)`.

  Ask the user before reusing `CC BY-NC` or `CC BY-ND` figures. Never reuse figures from paywalled papers, license-less "free to read" papers, or image searches; describe the figure in prose and cite its number instead.

## Glossary

A wiki may keep a glossary on any page whose frontmatter sets `def-type: consolidated` (by convention in `definitions/`). Its body is a sequence of entries—each a `# Term` line, an optional `*alias, alias*` line, and the definition—separated by `---` lines, with footnote definitions after a final `%%END%%` line. Because editors show glossary definitions on hover, don't link glossary terms in prose; define new terms in the matching glossary page instead of inline.

## Wiki style (Wikipedia rules)

- **Lead as scope contract (`WP:LEAD`):** Organize by concept, not by source (no per-paper summary pages). Open with 1–2 paragraphs before the first `##` heading that define the concept, set its scope, and summarize the major sections; material outside that lead belongs on another page.
- **Prose for reasoning, lists and tables for discrete items (`WP:PROSE`, `MOS:LIST`):** Write explanations and arguments as connected paragraphs with topic sentences, transitions, and zero meta-commentary (no *"This page discusses..."* or frontmatter repetition). Use a list for discrete parallel items, and a table when three or more items share two or more attributes (designs, papers, options, rules). Cite each row (or each cell when its values come from different sources) rather than the table as a whole, and don't convert a working list or table to prose just to clear a warning. Keep every `index.md` a crisp, grouped map with one-line descriptions.
- **Readable prose:** Write one idea per sentence with concrete subjects and active verbs, not nominalized chains (*"RNA polymerase starts transcription when..."*, not *"Initiation of transcription by RNA polymerase is gated by..."*). Spell out acronyms on first use, prefer plain words to slash-compounds and backticked identifiers, and explain *what* and *why* before formulas or tables. Keep code blocks for short commands or syntax; describe source code in prose and cite the pinned file. Cut filler without compressing distinct ideas into telegraphic shorthand (see [example_page.md](example_page.md)).
- **Neutral, concrete tone (`WP:NPOV`, `WP:WEASEL`):** Avoid promotional adjectives (*"state-of-the-art"*, *"powerful"*) and vague attribution (*"studies show"*). Attribute claims to named authors, teams, or benchmarks, and state disagreements neutrally.
- **Inline links at first mention (`WP:BUILD`):** Link related wiki pages naturally in prose the first time they appear using standard relative Markdown links (not `[[wikilinks]]`; skip glossary terms). Keep `## See also` limited to related pages not linked in the body. Inline links are for wiki pages only; every external URL belongs in a `[^id]:` footnote.
- **Summary style (`WP:SUMMARY`):** Keep canonical detail on one page and replace repeats elsewhere with a one-sentence link. When a section grows large enough to stand on its own, spin it out into its own page and leave a 2–3 sentence summary plus a relative link.
- **No unflagged synthesis (`WP:SYNTH`):** Never combine claims from separate sources to imply a conclusion neither states. Mark any hypothesis or inference explicitly as an inference, not a cited fact.
- **Rewrite and integrate, don't append (`WP:COATRACK`, `WP:UNDUE`):** Each fact has one home. Weave new information into existing prose rather than tacking on paragraphs or `## Update` logs. Delete superseded claims, merge overlapping or stub pages, flatten sparse subfolders (1–2 pages), remove obsolete pages (Git keeps history; update incoming links and `index.md`), and keep weight proportional.

## Default section outlines

Use these outlines by `type`, with `##` for sections and `###` for subsections. Omit sections that do not apply:

- **`concept`:** Lead (1–2 paragraphs) → Mechanism or architecture → Trade-offs and limitations → Applications or comparisons → See also
- **`decision`:** Lead → Context → Chosen approach → Alternatives considered → Consequences
- **`protocol`:** Lead → Scope and prerequisites → Procedure → Verification and failure modes
