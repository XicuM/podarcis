# Writing wiki pages

Follow these rules for every change to a wiki page. For a complete, validator-clean page, see [the page exemplar](example_page.md).

## Wiki layout

- Every folder containing wiki pages needs an `index.md` that links its pages and child folders and is itself linked from its parent `index.md`. The root `index.md` links top-level concept pages and each `<topic>/index.md`.
- Name concept pages in snake_case (`<concept>.md`).
- When a folder exceeds `max_pages_per_dir` direct concept pages, group related pages into `<subtopic>/` folders.
- `assets/` is optional and tracked: SVG, PNG or WebP figures referenced by pages, at the root or co-located in a topic folder.
- Reserved filenames (`index.md`, `_index.md`, `log.md`, `README.md`, `AGENTS.md` at any depth) need no concept frontmatter. `log.md` is an optional OKF changelog.

## OKF page format

Every non-reserved `.md` file in the wiki must follow the [Open Knowledge Format (OKF) specification](https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md) with YAML frontmatter and a non-empty `type`. Podarcis uses `title` and `description` (OKF's summary field) for `podarcis.py index`, and omits YAML `sources:` in favor of footnotes as the single source of truth:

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

`type` is an open vocabulary (OKF registers no values). Reuse a type the wiki already uses (`index` shows them, `open` shows the `types` allowlist if set) and add a new lowercase one only when none fits; if `types` is set, ask the user before extending it. Every page opens with a single `# <title>` H1 matching `title` (`title_h1`), and no two pages share a title (`duplicate_title`: merge them or retitle one).

## Footnote citations

Every factual claim needs an inline `[^id]` footnote with a matching `[^id]:` definition; `podarcis.py check` fails on undefined or unused footnotes. Place each marker right after the claim or figure it supports, not as one catch-all at the end of the paragraph. On core concept pages, synthesize at least two independent sources when they exist. Never cite a primary URL you did not read. When you summarize a fact that another wiki page already sources, link to that page instead.

- **Papers (`doi.org`, `openalex.org/W...`, `arxiv.org`, `pubmed.ncbi.nlm.nih.gov`):**
  - Tag each footnote `full-text`, with a locator such as `p. 4` or a section name, or `abstract-only`.
  - Never present quantitative or methodological claims from an `abstract-only` paper as verified facts. Under `search_mode: academic`, `abstract-only` citations fail validation (`abstract_only_citation`).
  - Pair every `full-text` citation of a DOI, OpenAlex, or PubMed record with an open-access copy when one exists: the `pdf_url` that `openalex_cli.py download-pdf` prints, arXiv, or PMC. Format: `[DOI](https://doi.org/...) · [PDF](https://...) (p. 4, full-text)`.
  - When the user supplies a paywalled paper locally, run `openalex_cli.py download-pdf <DOI> --file <pdf>` so the fact-checkers read the same copy. Cite the DOI with `(p. 4, full-text)`, leave the `paper_missing_pdf` warning, and mention it in your report.
- **Bibliographic metadata (`openalex.org/A...`, `I...`):** When an OpenAlex author or institution record supports only an authorship or affiliation fact, tag it `(metadata-only, accessed YYYY-MM-DD)` instead of `full-text` or `abstract-only`.
- **Internal docs (Google Drive, Confluence):** These change over time, so cite a canonical URL with `(Section, accessed YYYY-MM-DD)`, or `(accessed YYYY-MM-DD)` for a whole document.
- **Repository files (GitLab, GitHub):** Pin the URL to a commit SHA; `check` warns `unpinned_code_url` on branch or tag URLs. Show the short SHA in the footnote text instead of an access date, as in ``(commit `a1b2c3d`)`` or ``(L10–L42, commit `a1b2c3d`)``.

## Diagrams and images

Like Wikipedia (`MOS:IMAGES`), add a figure only when it explains something the prose cannot.

- **When to add one:** A page that explains something with a shape usually earns one figure, typically in its Mechanism or Architecture section. Shapes include a mechanism or pipeline of three or more interacting parts, a branching sequence or protocol, a state machine, a hierarchy, and a numeric trend. Skip definitional pages, `decision` pages without an architectural change, two-box diagrams, and diagrams that restate an adjacent list or table. Most pages need no figure or one; never put two in the same `##` section.
- **No original research (`WP:OI`):** Every node, edge, and label must restate a claim already cited in the page's prose. If an arrow needs a source the text lacks, cite it in the text first or drop the arrow.
- **Caption:** Follow every figure with an italic caption line that ends in the footnotes its content rests on, e.g. `*Figure: Regulatory layers from DNA to protein (original).*[^alberts_2002]`. `check` warns `figure_uncited` when neither the caption nor the sentence before a figure has a `[^id]`.
- **Diagrams (`mermaid`):** Prefer inline ` ```mermaid ` blocks for nodes, edges, sequences, and states. They are plain text, so Git diffs them and agents can edit them.
- **Tracked images (`assets/`):** Commit an image file only when Mermaid cannot carry the information, as with plots, waveforms, screenshots, and photos. Store it in an `assets/` folder next to the page (`./assets/<page>_<slug>.svg`), or in the root `assets/` when pages in several folders share it. Redraw a plot from the numbers in a cited table (cite `Table N`) instead of copying the figure.
- **Image licensing:** Every image's caption, or a footnote it cites, states its terms; otherwise `check` warns `figure_missing_license`. The terms are one of:
  - `original`: drawn for the wiki from cited facts, without copying a source figure's layout.
  - `internal`: team documents or screenshots.
  - A reuse license (`public domain`, `CC0`, `CC BY`, or `CC BY-SA`) from Wikimedia Commons or an open-access paper. Confirm it with OpenAlex `best_oa_location.license`; never assume it. Cite a reused figure with its number and license: `[DOI](...) · [PDF](...) (Fig. 3, CC BY 4.0, adapted)`.

  Ask the user before reusing a `CC BY-NC` or `CC BY-ND` figure. Never reuse figures from paywalled papers, from "free to read" papers without a license, or from image searches; describe the figure in prose and cite its number instead.

## Glossary

A wiki may keep a glossary: any page whose frontmatter sets `def-type: consolidated` (by convention in `definitions/`). Its body is a series of entries, each a `# Term` line, an optional `*alias, alias*` line, and the definition, separated by `---` lines. Footnote definitions go after a final `%%END%%` line. Editors that read this format show a term's definition on hover wherever the term, an alias, or a plural occurs, so never link glossary terms in prose. Define a new term in the matching glossary page instead of inline. `check` exempts glossary pages from `title_h1` and warns on `duplicate_term` and `glossary_format`.

## Wiki style (Wikipedia rules)

- **Lead as scope contract (`WP:LEAD`):** Organize by concept, never by source (no per-paper summary pages). Open with 1–2 paragraphs before the first `##` heading that define the concept, establish its scope, and summarize the major sections that follow; if new material doesn't fit that lead, it belongs on a different page.
- **Prose for reasoning, lists for discrete items (`WP:PROSE`, `MOS:LIST`, `MOS:EMBED`):** Write explanation and argument as connected paragraphs with topic sentences and transitions, zero filler (no *"This page discusses..."* meta-commentary, no verbatim repetition of frontmatter). Use lists (or tables) for discrete, parallel items such as components, options, parameters, benchmarks, or steps, introduced by a sentence that says what they enumerate and kept to short items. Never convert a working list to prose just to clear a warning. Keep every `index.md` a crisp, grouped map with one-line descriptions.
- **Readable prose:** Write so a listener can follow every sentence when read aloud, while staying direct and encyclopedic (no conversational filler such as *"Now let's look at..."*). Aim for one idea per sentence (~15–25 words) and 3–4 sentences per paragraph. Lead with concrete subjects and active verbs instead of nominalized chains (*"RNA polymerase starts transcription when..."*, not *"Initiation of transcription by RNA polymerase is gated by..."*). Unpack stacked parentheticals into separate sentences, spell out acronyms on first use, avoid slash-compounds and raw identifiers when plain words work, and explain *what* and *why* in plain English before formulas or tables so the prose stands on its own. Tightening prose means cutting filler and repetition, never compressing distinct ideas into telegraphic shorthand.
- **Neutral, concrete tone (`WP:NPOV`, `WP:WEASEL`):** Avoid promotional adjectives (*"state-of-the-art"*, *"powerful"*) and vague attribution (*"studies show"*); attribute claims to named authors, teams, or benchmarks, and state source disagreements neutrally.
- **Inline wikilinks at first mention (`WP:BUILD`):** Link related wiki pages naturally in prose the first time they appear; keep `## See also` concise and limited to related pages not already linked in the body. Glossary terms are the exception: their hover replaces the link (see Glossary). Inline links are for wiki pages only: every external URL goes in a `[^id]:` footnote (`check` warns `inline_external_link`).
- **Summary style (`WP:SUMMARY`):** Keep canonical detail (explanations, tables, definitions) on one page and replace repeats elsewhere with a 1-sentence link. When a section grows large enough to stand on its own, spin it out into its own page and leave a 2–3 sentence summary plus a relative link.
- **No unflagged synthesis (`WP:SYNTH`):** Never combine claims from separate sources to imply a conclusion neither source states. If you record a hypothesis or inference, mark it explicitly as an inference, not a cited fact.
- **Rewrite and integrate, don't append (`WP:COATRACK`, `WP:UNDUE`):** Each fact has one home. Rewrite existing prose to weave new information in cleanly, adding a dedicated section only when it improves the structure, rather than tacking on paragraphs, subsections, or `## Update` logs. Delete superseded claims, merge overlapping or stub pages, flatten sparse subfolders (1–2 pages), delete obsolete pages (Git keeps history; update incoming links and `index.md`), and keep weight proportional.

## Default section outlines

Use these outlines by `type`, with `##` for sections and `###` for subsections, without skipping levels. Omit sections that do not apply, and name each section for its content: the outline gives the role, not the heading text.

- **`concept`:** Lead (1–2 paragraphs) → Mechanism or architecture → Trade-offs and limitations → Applications or comparisons → See also
- **`decision`:** Lead → Context → Chosen approach → Alternatives considered → Consequences
- **`protocol`:** Lead → Scope and prerequisites → Procedure → Verification and failure modes
