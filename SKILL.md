---
name: podarcis
description: Build, query, and maintain personal or team Markdown wikis and knowledge vaults (Open Knowledge Format / Podarcis) with cited synthesis and deterministic validation. Use whenever the user asks to look up or answer from their wiki/vault/knowledge base, add or synthesize papers, PDFs, slides, or internal docs (Drive, GitLab, OpenAlex) into wiki pages, check/lint/validate/clean up/garden a vault, or create, clone, register, or configure a vault (including search_mode and allowed_sources). Not for ordinary code repo READMEs or project docs outside a wiki vault.
license: Apache-2.0
compatibility: Requires uv, Python 3.11+, and git.
metadata:
  version: "0.1.0"
---

# Podarcis

Podarcis is a portable skill for building and maintaining **Open Knowledge Format (OKF)** Markdown wikis across any number of personal or team vaults. Sources are ingested ephemerally (via MCP or a temporary directory), synthesized into single-concept wiki pages with canonical URL citations, and verified with a deterministic CLI (`podarcis.py check`).

In commands below, `scripts/...` paths are relative to the directory containing this `SKILL.md`, `<vault-path>` is the vault's filesystem path, and `<vault>` is either a registered vault name or `<vault-path>`.

## Vaults and setup

Vaults can live anywhere on disk and are mapped by name in `~/.config/podarcis/vaults.yaml` (override with `PODARCIS_VAULTS`). Optional user defaults live in `~/.config/podarcis/config.yaml` (`PODARCIS_CONFIG`), with per-vault overrides in `<vault>/podarcis.yaml` (`max_lines`, `max_sections`, `max_pages_per_dir`, `max_paragraph_words`, `max_list_item_words`, `search_mode`, `allowed_sources`, `ignore_warnings`). `<vault>/podarcis.yaml` only accepts those eight keys (do not add custom keys such as `sources:`); `ignore_warnings` accepts a YAML list of warning codes to suppress per vault and never affects errors. `search_mode` controls external search: `none` (no web search or `openalex_cli.py`), `academic` (`openalex_cli.py` only, no general web search), or `open` (default: web search + `openalex_cli.py`). When `allowed_sources` is non-empty, it acts as a strict allowlist accepting domains (e.g., `git.example.com`), URL prefixes (e.g., `https://git.example.com/team/docs` or `git.example.com/team/docs`), or regexes (`re:...` / `^...`). List or set up vaults in one command:

```bash
uv run scripts/podarcis.py vaults
uv run scripts/podarcis.py setup <path> [--clone <url>] [--read-only]
```

Move or rename pages and folders only with `mv` (never plain `mv`/`git mv`); `src`/`dst` are vault-relative, and a `dst` ending in `/` means *into that folder*:

```bash
uv run scripts/podarcis.py mv [<vault>] <src> <dst> [--section "<index heading>"]
```

`mv` rewrites every relative link to and from the moved tree (skipping code), moves the entry's existing `index.md` line verbatim into the destination folder's `index.md` (or builds `- [Title](./page.md) — description` from frontmatter), filing it under `## <index heading>` (created if missing) or at the end, and creates missing `index.md` stubs linked from their parent. It touches nothing else in an index, so afterwards only review what it reports: stub titles, entries filed at the end, and any `emptied_folder`.

For full setup options, see [the setup recipe](references/setup.md).

## Daily workflow

If the user did not name a vault, check whether the current working directory is a vault or run `podarcis.py vaults`; ask if multiple vaults could apply. For read-only questions—or any vault registered with `read_only: true`—stop after syncing (pulling only), mapping, and reading the relevant pages; never edit, garden, commit, or push a `read_only` vault (inform the user if they ask to modify it).

1. **Orient & sync:** Run `uv run scripts/podarcis.py status "<vault>"` (omitting `"<vault>"` auto-detects from `cwd` or a single-vault registry; pass `--json` for structured output). This shows `read_only`, Git branch/clean state, `search_mode`, `allowed_sources`, and health counts in one call. If a writable vault shows `git: none`, run `uv run scripts/podarcis.py setup "<vault-path>"` to initialize Git before editing. Never touch uncommitted user changes; ask before pulling if dirty. Otherwise run `git -C "<vault-path>" pull --rebase` (if a remote is configured); if it conflicts, stop and ask the user how to resolve it.
2. **Map existing knowledge:** Run `uv run scripts/podarcis.py index "<vault>" [subpath]` (or `rg` inside `<vault-path>`) before creating or editing any page. For broad queries spanning many folders or multiple vaults, delegate read-only exploration to subagents when available.
3. **Read sources selectively:** Check `search_mode` and `allowed_sources` from `status` (plus `<vault>/AGENTS.md` if present, for saved upstream sources and team CLI/MCP instructions) before searching—respect `search_mode` (`none`: no web search or `openalex_cli.py`; `academic`: `openalex_cli.py` only, no general web search; `open`: web search + `openalex_cli.py`). Inspect abstracts, headings, and relevant sections only; never cite material you did not read. See [the sources guide](references/sources.md). For ≥2–3 sources or long documents (when subagents are available), delegate per-source fetching, extraction, title/DOI verification, and selective reading to subagents returning compact cited digests (claims, locators, URLs, coverage tag, limitations), keeping cross-source synthesis in the main agent.
4. **Integrate cleanly:** Edit pages in `<vault-path>` following the Vault contract and Wiki style rules below. Rewrite existing prose to weave new material into concept pages rather than tacking on paragraphs or sections—add a dedicated section only when it genuinely improves clarity—and merge overlapping pages or reorganize folders as needed (with `podarcis.py mv`). Link any new page from its folder's `index.md` (or a parent concept page) and link every subfolder's `index.md` from its parent `index.md` so nothing is orphaned.
5. **Verify:** Run `uv run scripts/podarcis.py check "<vault>" [paths...]` (pass touched files/folders to filter output, `--errors-only` to hide warnings, or `--summary` for counts) and fix all reported errors before finishing. After large multi-page syntheses or refactors, optionally have a fresh read-only subagent review the `git diff` for style (`WP:LEAD`, `WP:NPOV`, `WP:SYNTH`, `WP:SUMMARY`) and citation accuracy.
6. **Commit and sync follow-up:** Always stage only the files you changed and commit with a concise message—even when unrelated uncommitted changes exist in the working tree. End the message with a `Co-Authored-By: <model name and version> <vendor noreply email>` trailer identifying the model that made the change (e.g. `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`), unless your harness already adds one; keep the user's git identity as the author. Do not push automatically; instead, always finish with a brief sync follow-up asking the user whether they want to push (and, when pushing on request, use `git -C "<vault-path>" pull --rebase && git -C "<vault-path>" push` if clean, or `git -C "<vault-path>" push` / `pull --rebase --autostash && push` if dirty; never force-push, and stop and ask on conflicts) and noting any other uncommitted or untracked files in the repo that may need to be committed.

## Sources (ephemeral by default)

Read papers and internal docs (Google Drive, GitLab, OpenAlex) via MCP or a temporary directory, synthesize into the vault, and discard the temporary download. Use an untracked (`files/` in `.gitignore`) local folder only for paywalled or unhosted files you need to re-verify later; see [the sources guide](references/sources.md) for commands and selective-reading steps. When the user asks to save a recurring external source (such as a GitLab wiki/repo, Drive folder, or non-Podarcis wiki), create or update `<vault>/AGENTS.md` with its URL, ephemeral fetch method, and target folder (and add its domain or URL prefix to `allowed_sources` in `podarcis.yaml` if an allowlist is active)—never invent custom keys in `podarcis.yaml`.

## Vault contract

### Directory layout

```text
my-vault/                    # Any path on disk, registered in ~/.config/podarcis/vaults.yaml
├── podarcis.yaml            # Optional per-vault overrides (max_lines, max_sections, max_pages_per_dir, search_mode, allowed_sources)
├── .gitignore               # Ignores files/ if local paywalled PDFs are kept
├── files/                   # Optional, untracked: paywalled or unhosted PDFs only
├── assets/                  # Optional, tracked: SVG/PNG/WebP figures referenced by pages
├── index.md                 # Reserved OKF bundle map (links to top-level concepts and <topic>/index.md)
├── log.md                   # Optional reserved OKF changelog
├── <concept>.md             # snake_case OKF concept pages
└── <topic>/                 # Optional nested folders (recursive index.md)
    ├── index.md             # Required subfolder map (linked from parent index.md)
    ├── assets/              # Optional co-located figures for this topic
    ├── <concept>.md         # snake_case OKF concept pages
    └── <subtopic>/          # Deeper nesting when <topic>/ exceeds max_pages_per_dir
        ├── index.md         # Required subfolder map (linked from <topic>/index.md)
        └── <concept>.md
```

Use `snake_case` filenames (e.g., `gene_regulation.md`) for concept pages. Folders nest recursively: every nested folder containing wiki pages requires its own `index.md` linking its local pages and child folders, and each subfolder `index.md` must be linked from its parent `index.md`. Whenever any folder (root or nested) exceeds `max_pages_per_dir` (default `10`) direct concept pages, group related pages into `<subtopic>/` folders, each with its own `index.md` linked from its parent `index.md`.

### OKF page format

Every non-reserved `.md` file in the vault must follow the [Open Knowledge Format (OKF) specification](https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md) with YAML frontmatter and a non-empty `type`. Podarcis uses `title` and `description` (OKF's summary field) for `podarcis.py index`, and omits YAML `sources:` in favor of footnotes as the single source of truth. For section outlines by type and a full Wikipedia-style exemplar article, see [the style guide](references/style.md):

```markdown
---
type: concept                # concept, protocol, decision, metric, ...
title: Gene regulation
description: Transcriptional and post-transcriptional mechanisms controlling gene expression.
status: active               # optional: active, draft, deprecated
stale_after: 2027-01-15      # optional YYYY-MM-DD for fast-moving internal docs
---

Gene regulation controls when, where, and how much RNA or protein a cell produces.[^smith_2024]

Preliminary single-cell assays suggest isoform switching precedes promoter silencing.[^jones_2025] See [Isoform switching](./isoform_switching.md) for details.

## Architecture decisions

The team standardized on pipeline B for 2026 runs.[^arch_doc]

[^smith_2024]: Smith et al. (2024) — [DOI](https://doi.org/10.1234/example) · [PDF](https://arxiv.org/pdf/2401.00001.pdf) (p. 4, full-text)
[^jones_2025]: Jones & Lee (2025) — [Paper](https://doi.org/10.1234/paywalled) (abstract-only)
[^arch_doc]: Q3 Pipeline Review — [GitLab](https://gitlab.example.com/group/repo/-/blob/abc123/decisions.md#pipeline-b) (accessed 2026-10-14)
```

Reserved filenames (`index.md`, `_index.md`, `log.md`, `README.md`, `AGENTS.md` at any depth) are exempt from concept frontmatter requirements. `README.md` and `AGENTS.md` are skipped entirely by `podarcis.py check`, while `index.md`, `_index.md`, and `log.md` are still checked for broken links, anchors, and footnotes.

### Footnote citation rules

Every factual claim belongs to an inline `[^id]` footnote with a matching `[^id]:` definition (kept in 1-to-1 sync; `podarcis.py check` fails on undefined or unused footnotes). Place `[^id]` right after the specific claim or figure it supports rather than as a single catch-all at paragraph end, and synthesize ≥2 independent sources on core concept pages when available. Never cite a primary URL you did not read—when summarizing a fact already sourced elsewhere in the vault, link to that vault page instead.

- **Papers (`doi.org`, `openalex.org/W...`, `arxiv.org`, `pubmed.ncbi.nlm.nih.gov`):** Tag each footnote `full-text` (with a locator like `p. 4` or section name) or `abstract-only`. Never present quantitative or methodological claims from an `abstract-only` paper as verified full-text facts; when `search_mode: academic` is active, `abstract-only` citations fail validation (`abstract_only_citation`). Pair every `full-text` DOI/OpenAlex/PubMed citation with the PDF you read: the online open-access PDF (`pdf_url` from `openalex_cli.py download-pdf`, arXiv, PMC) when one exists, otherwise the local paywalled copy: `[DOI](https://doi.org/...) · [PDF](https://... or ./files/...) (p. 4, full-text)`.
- **Bibliographic metadata (`openalex.org/A...`, `I...`):** When citing OpenAlex author or institution records solely for authorship or affiliation facts, tag `(metadata-only, accessed YYYY-MM-DD)` rather than `full-text` or `abstract-only`.
- **Internal docs (Google Drive, GitLab, Confluence):** Cite a canonical or commit-pinned URL with `(Section, accessed YYYY-MM-DD)` (or `(accessed YYYY-MM-DD)` for whole-document citations).
- **Local unhosted/paywalled files:** Link relative to the page, e.g. `[PDF](./files/smith_2024.pdf) (p. 4, full-text)`.

### Diagrams and images

Like Wikipedia (`MOS:IMAGES`), add a figure only when it gives understanding the prose cannot.

- **When to add one:** A page explaining something with shape—a mechanism or pipeline of ≥3 interacting parts, a branching sequence or protocol, a state machine, a hierarchy, or a numeric trend—usually earns one figure, typically in its Mechanism / Architecture section. Skip definitional pages, `decision` pages without an architectural change, two-box diagrams, and diagrams that restate an adjacent list or table. Budget: 0–1 per page, at most one per `##` section.
- **No original research (`WP:OI`):** Every node, edge, and label must restate a claim already cited in the page's prose; if an arrow needs a source the text lacks, cite it in the text first or drop it.
- **Caption:** Follow every figure with an italic caption line ending in the footnote(s) its content rests on, e.g. `*Figure: Regulatory layers from DNA to protein (original).*[^alberts_2022]`. `check` warns `figure_uncited` when neither the caption nor the sentence before a figure has a `[^id]`.
- **Diagrams (`mermaid`):** Prefer inline ` ```mermaid ` fenced blocks for nodes, edges, sequences, or states (plain text, Git-diffable, agent-editable).
- **Tracked images (`assets/`):** Commit binary or vector figures only when Mermaid cannot carry the information (plots, waveforms, screenshots, photos). Store them in a co-located `assets/` folder (`./assets/<page>_<slug>.svg`, preferring SVG for vectors and compressed PNG/WebP for rasters) with descriptive alt text. Redraw plots from a cited table's numbers (cite `Table N`) rather than copying the figure.
- **Image licensing:** Every image's caption, or a footnote it cites, states its terms (`check` warns `figure_missing_license` otherwise): `original` (drawn for the vault from cited facts, without copying a source figure's layout), `internal` (team docs or screenshots), or a reuse license—`public domain`, `CC0`, `CC BY`, or `CC BY-SA` from Wikimedia Commons or open-access papers (confirm via OpenAlex `best_oa_location.license`, never assume). Cite reused figures with their number and license: `[DOI](...) · [PDF](...) (Fig. 3, CC BY 4.0, adapted)`. Ask the user before reusing `CC BY-NC`/`CC BY-ND` figures (ND forbids cropping or annotating). Never reuse figures from paywalled papers, license-less "free to read" papers, or image searches—summarize and cite the figure number instead. Keep `files/` strictly for untracked local source PDFs.

## Wiki style (Wikipedia rules)

Maintain long-term coherence and encyclopedic quality across the vault (see [the style guide](references/style.md) for section outlines by `type` and a complete exemplar):

- **Lead as scope contract (`WP:LEAD`):** Organize by concept, never by source (no per-paper summary pages). Open with 1–2 paragraphs before the first `##` heading that define the concept, establish its scope, and summarize the major sections that follow; if new material doesn't fit that lead, it belongs on a different page.
- **Prose for reasoning, lists for discrete items (`WP:PROSE`, `MOS:LIST`, `MOS:EMBED`):** Write explanation and argument as connected paragraphs with topic sentences and transitions, zero filler (no *"This page discusses..."* meta-commentary, no verbatim repetition of frontmatter). Use lists (or tables) for discrete, parallel items such as components, options, parameters, benchmarks, or steps, introduced by a sentence that says what they enumerate and kept to short items. Never convert a working list to prose just to clear a warning. Keep every `index.md` a crisp, grouped map with one-line descriptions.
- **Readable prose:** Aim for one idea per sentence (~15–25 words) and 3–4 sentences per paragraph. Unpack stacked parentheticals into separate sentences instead of semicolon-stuffed clauses, and explain *what* and *why* in plain English before formulas or identifiers. Tightening prose means cutting filler and repetition, never compressing distinct ideas into telegraphic shorthand.
- **Neutral, concrete tone (`WP:NPOV`, `WP:WEASEL`):** Avoid promotional adjectives (*"state-of-the-art"*, *"powerful"*) and vague attribution (*"studies show"*). Attribute claims concretely to named authors, teams, or benchmarks, and state source disagreements neutrally.
- **Inline wikilinks at first mention (`WP:BUILD`):** Link related vault pages naturally in prose the first time they appear; keep `## See also` concise and limited to related pages not already linked in the body.
- **Summary style (`WP:SUMMARY`):** Keep canonical detail (explanations, tables, definitions) on one page and replace repeats elsewhere with a 1-sentence link. When a section grows large enough to stand on its own, spin it out into its own page and leave a 2–3 sentence summary plus a relative link.
- **No unflagged synthesis (`WP:SYNTH`):** Never combine claims from separate sources to imply a conclusion neither source states. If you record a hypothesis or inference, mark it explicitly as an inference, not a cited fact.
- **Rewrite and integrate, don't append (`WP:COATRACK`, `WP:UNDUE`):** Each fact has one home. Rewrite existing prose to weave new information in cleanly—adding a dedicated section only when it genuinely improves structure—rather than tacking on paragraphs, subsections, or `## Update` logs. Delete superseded claims, merge overlapping or stub pages, flatten sparse subfolders (1–2 pages), delete obsolete pages (Git keeps history; update incoming links and `index.md`), and keep weight proportional.

## Validator checks (`podarcis.py check`)

- **Errors (exit code 1):** `frontmatter_missing`, `frontmatter_invalid`, `missing_type`, `broken_link` (relative links and image embeds outside `files/`), `broken_anchor`, `footnote_undefined`, `footnote_unused`, `abstract_only_citation` (when `search_mode: academic`).
- **Warnings (exit code 0):**
  - Frontmatter, structure & config: `missing_index` (root or any nested folder with pages lacking `index.md`), `missing_title`, `missing_description`, `missing_lead` (`##` sections without an opening paragraph), `skipped_heading_level` (jumping heading levels, e.g. `##` to `####`), `empty_section` (heading with no prose or subsections), `stale_after_expired`, `invalid_stale_after`, `unknown_config_key` (unrecognized key in `podarcis.yaml` or `config.yaml`).
  - Citations: `footnote_no_link`, `paper_missing_coverage`, `paper_missing_pdf` (`full-text` paper footnote without a `[PDF](...)` link), `local_file_missing` (linked `files/` copy absent on this machine; `files/` is untracked), `uncited_paragraph` (prose `>= 25` words without a `[^id]` footnote or relative `.md` link, excluding lead-ins ending in `:` and an immediate follow-up paragraph after a cited paragraph in the same section), `uncited_list` (list block with `>= 3` items and `>= 25` words without a `[^id]` footnote or relative `.md` link, excluding `## See also`), `disallowed_source` (when `allowed_sources` is configured), `broken_url` (when `--check-urls` is passed).
  - Page size, prose, assets & graph health: `page_too_long` (`--max-lines 300`), `too_many_sections` (`--max-sections 6`, excluding `## See also`), `list_without_intro` (list opening a section with no introductory sentence, excluding `## See also`), `prose_list_item` (list item with ≥2 sentences or >40 words; `--max-list-item-words 40`), `long_paragraph` (prose paragraph `> 140` words; `--max-paragraph-words 140`), `folder_too_crowded` (`--max-pages-per-dir 10`), `disjoint_citations` (≥2 `##` sections each with ≥2 citations that share none), `image_missing_alt` (image embed without descriptive alt text), `figure_uncited` (mermaid block or image with no `[^id]` in its caption or preceding sentence), `figure_missing_license` (image whose caption and cited footnotes lack `original`, `internal`, `public domain`, `CC0`, or a `CC BY…` license), `orphan_asset` (unreferenced file in `assets/`), `orphan_page` (concept page with no incoming links when ≥3 concept pages exist, or any subfolder `index.md` with no incoming links from outside its folder), `dead_end_page` (no outgoing links, checked when ≥10 concept pages exist).

## Garden workflow

When asked to **garden** a vault:

1. Run `uv run scripts/podarcis.py check "<vault>"` and `uv run scripts/podarcis.py index "<vault>"`.
2. Fix all errors.
3. Inspect warnings: split `page_too_long` / `too_many_sections` / `disjoint_citations` pages using Summary style; split `folder_too_crowded` folders by moving related pages into subfolders with `podarcis.py mv <page> <subfolder>/ --section "<group>"` (it creates and links each `index.md`); add a `missing_lead` opening paragraph; add a lead-in sentence for `list_without_intro`; shorten each `prose_list_item` or move its reasoning into the surrounding prose (keep the list); split `long_paragraph` walls into shorter paragraphs or a crisp list; add citations to `uncited_list` blocks; fix `skipped_heading_level` and fill or remove `empty_section` headings; connect `orphan_page` and `dead_end_page` entries; remove `orphan_asset` files and fix `image_missing_alt` embeds; cite `figure_uncited` captions and resolve `figure_missing_license` images (state terms, or replace with an original mermaid redraw); refresh `stale_after_expired` (or fix `invalid_stale_after`) pages; add missing `paper_missing_coverage`, `paper_missing_pdf`, `footnote_no_link`, `missing_index`, `missing_title`, or `missing_description` metadata; resolve `disallowed_source` citations.
4. Audit structure and prune redundancy (beyond validator warnings): review the `index.md` tree and pages to merge overlapping or stub concepts, delete obsolete or per-source dump pages, flatten sparse subfolders, deduplicate repeated explanations/tables into one canonical page + links, tighten verbose prose (cut filler and repetition without compressing into telegraphic shorthand), and rename/reorganize folders whose taxonomy has drifted—using `podarcis.py mv` (pass `--section` to file each entry in the destination index) so incoming links and `index.md` maps follow, then re-running `podarcis.py check`.
5. Report `abstract-only` citations so the user can decide which paywalled papers warrant supplying a local PDF.

On large vaults (when subagents are available), fan out read-only subagents per top-level topic folder for step 4's semantic audit and in parallel to re-check `stale_after_expired` upstream sources; parallelize edits only across strictly disjoint local rewrites, keeping merges, renames, cross-linking, `index.md` updates, `podarcis.py check`, and Git in the main agent.
