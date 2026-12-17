# Writing wiki pages

Follow these rules for every wiki edit. For a complete, validator-clean page, see [the page exemplar](example_page.md).

## Wiki layout

- Every folder containing wiki pages needs an `index.md` that links its pages and child folders and is linked from its parent `index.md`.
- Name concept pages in `snake_case` (`<concept>.md`).
- When a folder exceeds `max_pages_per_dir` direct concept pages, group related pages into `<subtopic>/` folders.
- `assets/` is optional and tracked: SVG, PNG, or WebP figures referenced by pages, at the root or co-located in a topic folder.
- Reserved filenames (`index.md`, `_index.md`, `log.md`, `README.md`, `AGENTS.md` at any depth) need no concept frontmatter, and `index.md` must have none (it opens with its `# Title` H1). `log.md` is an optional OKF changelog.

## OKF page format

Every non-reserved `.md` file must follow the [Open Knowledge Format (OKF) specification](https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md) with YAML frontmatter and a non-empty `type`. Podarcis uses `title` and `description` for `podarcis.py index`, and omits YAML `sources:` in favor of footnotes as the single source of truth:

```markdown
---
type: concept                # concept, protocol, decision, metric, ...
title: Gene regulation
description: Transcriptional and post-transcriptional mechanisms controlling gene expression.
status: active               # optional: active, draft, deprecated
stale_after: 2027-01-15      # optional YYYY-MM-DD for fast-moving internal docs
---

# Gene regulation

Gene regulation controls when, where, and how much RNA or protein a cell produces.[^smith_2024] Preliminary single-cell assays suggest that [isoform switching](./isoform_switching.md) precedes promoter silencing.[^jones_2025]

[^smith_2024]: Smith et al. (2024) — [DOI](https://doi.org/10.1234/example) · [PDF](https://arxiv.org/pdf/2401.00001.pdf) (p. 4, full-text)
[^jones_2025]: Jones & Lee (2025) — [Paper](https://doi.org/10.1234/paywalled) (abstract-only)
```

`type` is an open vocabulary. Reuse a type the wiki already uses (`open` shows the `types` allowlist if set) and add a new lowercase type only when none fits; if `types` is set, ask the user before extending it. Every page opens with a single `# <title>` H1 matching `title`, and no two pages may share a title.

## Footnote citations

Every factual claim needs an inline `[^id]` footnote with a matching `[^id]:` definition. Place each marker right after the claim or figure it supports rather than as a catch-all at the end of a paragraph. On core concept pages, synthesize at least two independent sources when available. Never cite a primary URL you did not read; when summarizing a fact already sourced on another wiki page, link to that page instead.

- **Papers (`doi.org`, `openalex.org/W...`, `arxiv.org`, `pubmed.ncbi.nlm.nih.gov`):**
  - Tag each footnote `full-text` (with a locator such as `p. 4` or a section name) or `abstract-only`. When one source backs claims from different parts of it, give each group its own footnote and locator rather than one broad range such as `Sections 2–4`, so a checker can find each claim where the footnote says.
  - Never present quantitative or methodological claims from an `abstract-only` paper as verified facts. Under `search_mode: academic`, `abstract-only` citations fail validation.
  - Pair every `full-text` DOI, OpenAlex, or PubMed citation with an open-access PDF when one exists (`pdf_url` from `openalex_cli.py download-pdf`, arXiv, or PMC): `[DOI](https://doi.org/...) · [PDF](https://...) (p. 4, full-text)`.
  - For a paywalled paper supplied locally by the user, run `openalex_cli.py download-pdf <DOI> --file <pdf>` so fact-checkers read the same copy. Cite the DOI with `(p. 4, full-text)`, leave the `paper_missing_pdf` warning, and note it in your report.
- **Bibliographic metadata (`openalex.org/A...`, `I...`):** When an OpenAlex author or institution record supports only authorship or affiliation facts, tag it `(metadata-only, accessed YYYY-MM-DD)`.
- **Internal docs (Google Drive, Confluence):** These change over time, so cite a canonical URL with `(Section, accessed YYYY-MM-DD)`, or `(accessed YYYY-MM-DD)` for a whole document.
- **Repository files (GitLab, GitHub):** Pin the URL to a commit SHA (not a branch or tag) and include the short SHA in the footnote text without an access date, e.g. ``(commit `a1b2c3d`)`` or ``(L10–L42, commit `a1b2c3d`)``.

## Diagrams and images

Like Wikipedia (`MOS:IMAGES`), add a figure only when it conveys structure that prose cannot.

- **When to add one:** A mechanism or pipeline of three or more interacting parts, a branching protocol, a state machine, a hierarchy, or a numeric trend usually earns one figure, typically in its Mechanism or Architecture section. Skip definitional pages, `decision` pages without an architectural change, two-box diagrams, and diagrams that merely restate an adjacent list or table. Budget: at most one figure per `##` section.
- **No original research (`WP:OI`):** Every node, edge, and label must restate a claim already cited in the prose; cite it in the text first or drop it.
- **Caption:** Follow every figure with an italic caption line ending in the footnotes its content rests on, e.g. `*Figure: Regulatory layers from DNA to protein (original).*[^alberts_2022]`.
- **Diagrams (`mermaid`):** Prefer inline ` ```mermaid ` blocks for nodes, edges, sequences, and states.
- **Tracked images (`assets/`):** Commit binary or vector figures only when Mermaid cannot carry the information (plots, waveforms, screenshots, photos). Store them in a co-located `./assets/<page>_<slug>.svg` (or root `assets/` when shared across folders). Redraw plots from cited table numbers (`Table N`) rather than copying source figures.
- **Image licensing:** Every image's caption or cited footnote must state its terms:
  - `original`: drawn for the wiki from cited facts, without copying a source figure's layout.
  - `internal`: team documents or screenshots.
  - A reuse license (`public domain`, `CC0`, `CC BY`, or `CC BY-SA`) from Wikimedia Commons or an open-access paper, confirmed via OpenAlex `best_oa_location.license` (never assumed). Cite reused figures with their number and license: `[DOI](...) · [PDF](...) (Fig. 3, CC BY 4.0, adapted)`.

  Ask the user before reusing `CC BY-NC` or `CC BY-ND` figures. Never reuse figures from paywalled papers, license-less "free to read" papers, or image searches; describe the figure in prose and cite its number instead.

## Glossary

A wiki may keep a glossary on any page whose frontmatter sets `def-type: consolidated` (by convention in `definitions/`). Its body is a sequence of entries—each a `# Term` line, an optional `*alias, alias*` line, and the definition—separated by `---` lines, with footnote definitions after a final `%%END%%` line. Because editors show glossary definitions on hover, don't link glossary terms in prose; define new terms in the matching glossary page instead of inline.

## Wiki style (Wikipedia rules)

- **Lead as scope contract (`WP:LEAD`):** Organize by concept, not by source (no per-paper summary pages). Open with 1–2 paragraphs before the first `##` heading that define the concept, set its scope, and summarize the major sections; material outside that lead belongs on another page.
- **Prose for reasoning, lists and tables for discrete items (`WP:PROSE`, `MOS:LIST`):** Write explanations and arguments as connected paragraphs with topic sentences, transitions, and zero meta-commentary (no *"This page discusses..."* or frontmatter repetition). Use a list for discrete parallel items, and a table when three or more items share two or more attributes (designs, papers, options, rules), with one row per item and one column per attribute. Introduce either with a short lead-in sentence, cite each row (or each cell when its values come from different sources) rather than the table as a whole, and don't convert a working list or table to prose just to clear a warning. Keep every `index.md` a crisp, grouped map with one-line descriptions.
- **Readable prose:** Aim for one idea per sentence (~15–25 words) and 3–4 sentences per paragraph, with zero conversational filler (no *"Now let's look at..."*). Lead with concrete subjects and active verbs instead of nominalized chains (*"RNA polymerase starts transcription when..."*, not *"Initiation of transcription by RNA polymerase is gated by..."*). Unpack stacked parentheticals into separate sentences, spell out acronyms on first use, avoid slash-compounds and raw identifiers when plain words work, and explain *what* and *why* in plain English before formulas or tables. Cut filler without compressing distinct ideas into telegraphic shorthand (see [example_page.md](example_page.md)).
- **Neutral, concrete tone (`WP:NPOV`, `WP:WEASEL`):** Avoid promotional adjectives (*"state-of-the-art"*, *"powerful"*) and vague attribution (*"studies show"*). Attribute claims to named authors, teams, or benchmarks, and state disagreements neutrally.
- **Inline links at first mention (`WP:BUILD`):** Link related wiki pages naturally in prose the first time they appear using standard relative Markdown links (not `[[wikilinks]]`; skip glossary terms). Keep `## See also` limited to related pages not linked in the body. Inline links are for wiki pages only; every external URL belongs in a `[^id]:` footnote.
- **Summary style (`WP:SUMMARY`):** Keep canonical detail on one page and replace repeats elsewhere with a one-sentence link. When a section grows large enough to stand on its own, spin it out into its own page and leave a 2–3 sentence summary plus a relative link.
- **No unflagged synthesis (`WP:SYNTH`):** Never combine claims from separate sources to imply a conclusion neither states. Mark any hypothesis or inference explicitly as an inference, not a cited fact.
- **Rewrite and integrate, don't append (`WP:COATRACK`, `WP:UNDUE`):** Each fact has one home. Weave new information into existing prose rather than tacking on paragraphs or `## Update` logs. Delete superseded claims, merge overlapping or stub pages, flatten sparse subfolders (1–2 pages), remove obsolete pages (Git keeps history; update incoming links and `index.md`), and keep weight proportional.

## Default section outlines

Use these outlines by `type`, with `##` for sections and `###` for subsections without skipping levels. Omit sections that do not apply, and name each section for its content rather than copying the generic label:

- **`concept`:** Lead (1–2 paragraphs) → Mechanism or architecture → Trade-offs and limitations → Applications or comparisons → See also
- **`decision`:** Lead → Context → Chosen approach → Alternatives considered → Consequences
- **`protocol`:** Lead → Scope and prerequisites → Procedure → Verification and failure modes
