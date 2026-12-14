---
name: podarcis
description: Build, query, and maintain personal or team Markdown wikis and knowledge bases (Open Knowledge Format / Podarcis) with cited synthesis and deterministic validation. Use whenever the user asks to look up or answer from their wiki/vault/knowledge base, add or synthesize papers, PDFs, slides, or internal docs (Drive, GitLab, OpenAlex) into wiki pages, check/lint/validate/clean up/garden a wiki, or create, clone, register, or configure a wiki (including search_mode and allowed_sources). Not for ordinary code repo READMEs or project docs outside a wiki.
license: Apache-2.0
compatibility: Requires uv and git (uv provides Python 3.11+).
metadata:
  version: "0.4.0"
---

# Podarcis

Podarcis is a portable skill for building and maintaining **Open Knowledge Format (OKF)** Markdown wikis across any number of personal or team wikis. Sources are ingested ephemerally (via MCP or a temporary directory), synthesized into single-concept wiki pages with canonical URL citations, and verified with a deterministic CLI (`podarcis.py check`).

**Prerequisites.** Run every script with `uv run`. If `uv` or `git` is missing, stop and ask the user to install it ([uv](https://docs.astral.sh/uv/getting-started/installation/), [git](https://git-scm.com/downloads)); never `pip install` the scripts' dependencies or run them without `uv`. The first `uv run` of each script downloads its dependencies: if that fails, tell the user it needs network access (or permission to leave your sandbox) instead of retrying.

In commands below, `scripts/...` paths are relative to the directory containing this `SKILL.md`, `<wiki-path>` is the wiki's filesystem path, and `<wiki>` is either a registered wiki name or `<wiki-path>`.

## Wikis and setup

Wikis can live anywhere on disk and are mapped by name under `wikis:` in `~/.config/podarcis/config.yaml` (override with `PODARCIS_CONFIG`). List or set up wikis in one command (see [the setup recipe](references/setup.md)):

```bash
uv run scripts/podarcis.py wikis
uv run scripts/podarcis.py setup <path> [--remote <url>] [--read-only]
```

**Configuration.** User defaults live in `~/.config/podarcis/config.yaml` (override with `PODARCIS_CONFIG`); `<wiki>/podarcis.yaml` overrides them per wiki and accepts only these ten keys (never add custom keys such as `sources:`). A key set in `podarcis.yaml` replaces the user value entirely, lists included, so copy any user entries you want to keep. Edit the user config when the user asks for all wikis, and `podarcis.yaml` (committed with the wiki) when they ask for one wiki or a team policy:

- `max_lines` (300), `max_sections` (6), `max_pages_per_dir` (10), `max_paragraph_words` (140), `max_list_item_words` (40): limits that `check` warns about.
- `search_mode`: `none` (no web search or `openalex_cli.py`), `academic` (`openalex_cli.py` only, no general web search), or `open` (default: web search + `openalex_cli.py`). It governs how you search; `check` cannot see that, so teams that need enforcement also set `allowed_sources`.
- `allowed_sources`: when non-empty, a strict allowlist of citation domains (e.g., `git.example.com`), URL prefixes (e.g., `https://git.example.com/team/docs` or `git.example.com/team/docs`), or regexes (`re:...` / `^...`); `check` warns `disallowed_source` on any other footnote URL.
- `types`: when non-empty, the allowed frontmatter `type` values (exact match); `check` warns `unknown_type` on others.
- `ignore_warnings`: a YAML list of warning codes to suppress; never affects errors.
- `error_on_warnings`: a YAML list of warning codes to treat as errors (exit code 1), e.g. to block uncited prose in CI.

A page can also set `ignore_warnings` or `error_on_warnings` in its own frontmatter; those codes apply to that page only, on top of the wiki's.

The user config alone may also hold `wikis` (registered wiki paths, managed by `podarcis.py setup`), `openalex_api_key` (used by `openalex_cli.py` when `OPENALEX_API_KEY` is unset), and `check_updates` (`true` by default; set `false` or `PODARCIS_NO_UPDATE_CHECK=1` to disable the daily GitHub release check in `open`). Never write any of those to `podarcis.yaml` (it is committed; `check` refuses them), and never print or repeat `openalex_api_key`.

## Daily workflow

1. **Orient & sync:**
   - **Open:** Run `uv run scripts/podarcis.py open [-w "<wiki>"]` (omitting `-w` auto-detects from `cwd` or a single-wiki registry, or lists registered wikis on ambiguity; pass `--no-sync` for pure read-only inspection, or `--json` for structured output). It syncs via `git pull --rebase` when clean with an upstream, and shows `read_only`, Git state, `AGENTS.md`, `search_mode`, `allowed_sources`, `types`, health counts, and indexed pages (per-folder counts above 100 pages). If it reports an available Podarcis update, mention it to the user and offer to run the suggested update command (never update silently).
   - **Wiki rules:** `open` prints `<wiki-path>/AGENTS.md` inline (up to 150 lines) if present; read it separately only if `open` reports it was truncated (saved upstream sources, CLI/MCP instructions, and wiki-specific conventions override the defaults in this skill).
   - **Read-only:** For read-only questions, or any wiki with `read_only: true`, stop after opening, mapping, and reading the relevant pages. Answer from those pages, linking each one you rely on; if the wiki does not cover the question, say so and offer to research and add it (within `search_mode`). Never edit, garden, commit, or push a `read_only` wiki; tell the user if they ask to modify it.
   - **No Git:** If `open` shows `git: not installed`, stop and ask the user to install git. If a writable wiki shows `git: none`, run `uv run scripts/podarcis.py setup "<wiki-path>"` before editing.
   - **Sync:** By default `open` only runs `git pull --rebase` on a clean tree whose branch has an upstream; it never touches uncommitted user changes and skips dirty trees, wikis without a remote or upstream, and missing Git. Ask before pulling if a dirty tree blocks it. If `open` reports a `conflict`, stop and ask the user how to resolve it before doing anything else.
2. **Map existing knowledge:** `open` lists every page (path, type, title, description); above 100 pages it prints per-folder counts instead, so run `uv run scripts/podarcis.py index [-w "<wiki>"] [subpath]` (or `rg` inside `<wiki-path>`) for the folders you need before creating or editing any page. For broad queries spanning many folders or multiple wikis, delegate read-only exploration to subagents when available.
3. **Read sources selectively:** Before searching, respect `search_mode` and `allowed_sources` from `open` (see Configuration). Inspect abstracts, headings, and relevant sections only, and view (render) the figures your claims rest on; never cite material you did not read. See [the sources guide](references/sources.md) for search filters, Office/Drive sources, and figure rules. Read selectively in the main agent using parallel tool calls by default; delegate per-source fetching, extraction, title/DOI verification, and selective reading to subagents (when available) only when raw source volume would bloat the main context, returning compact cited digests (claims, locators, URLs, coverage tag, figures viewed, limitations) while keeping cross-source synthesis in the main agent.
   ```bash
   uv run scripts/openalex_cli.py download-pdf <W-id|DOI> "<tmp>/paper.pdf" \
     && uv run scripts/extract.py "<tmp>/paper.pdf" --out "<tmp>/paper.md" --outline
   uv run scripts/extract.py "<tmp>/paper.pdf" --render 3,5 --out-dir "<tmp>"
   ```
4. **Integrate cleanly:** Edit pages in `<wiki-path>` following the Wiki contract and Wiki style rules below, and link every new page from its folder's `index.md` so nothing is orphaned.
   - **Moving pages:** Move or rename pages and folders only with `podarcis.py mv` (never plain `mv`/`git mv`); `src`/`dst` are wiki-relative, and a `dst` ending in `/` means *into that folder*:
     ```bash
     uv run scripts/podarcis.py mv [-w <wiki>] <src>... <dst> [--section "<index heading>"]
     ```
     `mv` rewrites every relative link to and from the moved tree (skipping code), moves the entry's existing `index.md` line verbatim into the destination folder's `index.md` (or builds `- [Title](./page.md) — description` from frontmatter), filing it under `## <index heading>` (created if missing) or at the end, and creates missing `index.md` stubs linked from their parent. It touches nothing else in an index, so afterwards only review what it reports: stub titles, entries filed at the end, and any `emptied_folder(s)`.
5. **Verify:** Run `uv run scripts/podarcis.py check [-w "<wiki>"] --changed` and fix all reported errors and warnings on changed files before finishing. `--changed` reports errors wiki-wide (a deleted page breaks links elsewhere) but warnings only for files Git reports as changed; alternatively pass `[paths...]` to filter both, `--errors-only` to hide warnings, `--summary` for counts, or `--check-urls` to probe external URLs. Each message names its code and how to fix it. After large multi-page syntheses or refactors, optionally have a fresh read-only subagent review the `git diff` for style (`WP:LEAD`, `WP:NPOV`, `WP:SYNTH`, `WP:SUMMARY`) and citation accuracy.
6. **Commit and sync follow-up:**
   - **Commit:** Stage only the files you changed and commit in one shell call (`git -C "<wiki-path>" add <files> && git -C "<wiki-path>" commit -m ...`), even when unrelated uncommitted changes exist in the working tree. Keep the user's Git identity as the author, and end the message with these two trailer lines (skip the first if your harness already adds one):
     ```text
     Co-Authored-By: <model name and version> <vendor noreply email>
     Made-With: Podarcis
     ```
   - **Ask before pushing (default):** Never push automatically unless `<wiki-path>/AGENTS.md` defines a publish workflow (for example, pushing a branch and opening a pull/merge request; enforce MR-only workflows on the Git host with a protected `main`, not just in `AGENTS.md`). Otherwise, finish by asking whether to push; if `open` showed `remote: no`, offer instead to connect one with `uv run scripts/podarcis.py setup "<wiki-path>" --remote <url>`.
   - **Push on request:** When pushing directly, run `git -C "<wiki-path>" pull --rebase --autostash` first if `open` showed `remote: yes`, then `git -C "<wiki-path>" push -u origin HEAD`. Never force-push; stop and ask on conflicts.
   - **Leftovers:** Mention any other uncommitted or untracked files in the repo that may need to be committed.

## Saved sources

When the user asks to save a recurring external source (such as a GitLab wiki/repo, Drive folder, or non-Podarcis wiki), record its URL, ephemeral fetch method, and target folder in `<wiki>/AGENTS.md`, and add its domain or URL prefix to `allowed_sources` if an allowlist is active.

## Wiki contract

### Directory layout

```text
my-wiki/                    # Any path on disk, registered in ~/.config/podarcis/config.yaml
├── podarcis.yaml            # Marks the wiki root (created by setup); per-wiki overrides (see Configuration)
├── AGENTS.md                # Loads the podarcis skill; saved sources, wiki-specific rules, nightly tasks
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

Every folder containing wiki pages needs an `index.md` that links its pages and child folders and is itself linked from its parent `index.md`. When a folder exceeds `max_pages_per_dir` direct concept pages, group related pages into `<subtopic>/` folders.

### OKF page format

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

Gene regulation controls when, where, and how much RNA or protein a cell produces.[^smith_2024]

Preliminary single-cell assays suggest isoform switching precedes promoter silencing.[^jones_2025] See [Isoform switching](./isoform_switching.md) for details.

## Architecture decisions

The team standardized on pipeline B for 2026 runs.[^arch_doc]

[^smith_2024]: Smith et al. (2024) — [DOI](https://doi.org/10.1234/example) · [PDF](https://arxiv.org/pdf/2401.00001.pdf) (p. 4, full-text)
[^jones_2025]: Jones & Lee (2025) — [Paper](https://doi.org/10.1234/paywalled) (abstract-only)
[^arch_doc]: Q3 Pipeline Review — [GitLab](https://gitlab.example.com/group/repo/-/blob/a1b2c3d/decisions.md#pipeline-b) (commit `a1b2c3d`)
```

`type` is an open vocabulary (OKF registers no values). Reuse a type the wiki already uses (`index` shows them, `open` shows the `types` allowlist if set) and add a new lowercase one only when none fits; if `types` is set, ask the user before extending it. Every page opens with a single `# <title>` H1 matching `title` (`title_h1`), and no two pages share a title (`duplicate_title`: merge them or retitle one).

Reserved filenames (`index.md`, `_index.md`, `log.md`, `README.md`, `AGENTS.md` at any depth) need no concept frontmatter.

### Footnote citation rules

Every factual claim belongs to an inline `[^id]` footnote with a matching `[^id]:` definition (kept in 1-to-1 sync; `podarcis.py check` fails on undefined or unused footnotes). Place `[^id]` right after the specific claim or figure it supports rather than as a single catch-all at paragraph end, and synthesize ≥2 independent sources on core concept pages when available. Never cite a primary URL you did not read—when summarizing a fact already sourced elsewhere in the wiki, link to that wiki page instead.

- **Papers (`doi.org`, `openalex.org/W...`, `arxiv.org`, `pubmed.ncbi.nlm.nih.gov`):** Tag each footnote `full-text` (with a locator like `p. 4` or section name) or `abstract-only`. Never present quantitative or methodological claims from an `abstract-only` paper as verified full-text facts; when `search_mode: academic` is active, `abstract-only` citations fail validation (`abstract_only_citation`). Pair every `full-text` DOI/OpenAlex/PubMed citation with the PDF you read: the online open-access PDF (`pdf_url` from `openalex_cli.py download-pdf`, arXiv, PMC) when one exists, otherwise the local paywalled copy: `[DOI](https://doi.org/...) · [PDF](https://... or ./files/...) (p. 4, full-text)`.
- **Bibliographic metadata (`openalex.org/A...`, `I...`):** When citing OpenAlex author or institution records solely for authorship or affiliation facts, tag `(metadata-only, accessed YYYY-MM-DD)` rather than `full-text` or `abstract-only`.
- **Internal docs and code (Google Drive, GitLab, GitHub, Confluence):** For mutable docs (Google Drive, Confluence, etc.), cite a canonical URL with `(Section, accessed YYYY-MM-DD)` (or `(accessed YYYY-MM-DD)` for whole-document citations). For repository files (GitLab/GitHub), pin the URL to a commit SHA (`check` warns `unpinned_code_url` on branch/tag refs) and include the short commit SHA in the visible footnote text without `accessed YYYY-MM-DD`, e.g. `(commit `a1b2c3d`)` or `(L10–L42, commit `a1b2c3d`)`.
- **Local unhosted/paywalled files:** Link relative to the page, e.g. `[PDF](./files/smith_2024.pdf) (p. 4, full-text)`.

### Diagrams and images

Add a figure only when it gives understanding the prose cannot (0–1 per page): prefer inline ` ```mermaid `, restate only claims cited in the prose, and follow it with an italic caption citing its sources and stating its terms (`original`, `internal`, or a reuse license). Read [the style guide](references/style.md#diagrams-and-images) before adding one.

## Wiki style (Wikipedia rules)

Maintain long-term coherence and encyclopedic quality across the wiki (see [the style guide](references/style.md) for diagram/licensing rules and a complete page exemplar):

- **Lead as scope contract (`WP:LEAD`):** Organize by concept, never by source (no per-paper summary pages). Open with 1–2 paragraphs before the first `##` heading that define the concept, establish its scope, and summarize the major sections that follow; if new material doesn't fit that lead, it belongs on a different page.
- **Prose for reasoning, lists for discrete items (`WP:PROSE`, `MOS:LIST`, `MOS:EMBED`):** Write explanation and argument as connected paragraphs with topic sentences and transitions, zero filler (no *"This page discusses..."* meta-commentary, no verbatim repetition of frontmatter). Use lists (or tables) for discrete, parallel items such as components, options, parameters, benchmarks, or steps, introduced by a sentence that says what they enumerate and kept to short items. Never convert a working list to prose just to clear a warning. Keep every `index.md` a crisp, grouped map with one-line descriptions.
- **Readable prose:** Write so a listener can follow every sentence when read aloud, while staying direct and encyclopedic (no conversational filler such as *"Now let's look at..."*). Aim for one idea per sentence (~15–25 words) and 3–4 sentences per paragraph. Lead with concrete subjects and active verbs instead of nominalized chains (*"RNA polymerase starts transcription when..."*, not *"Initiation of transcription by RNA polymerase is gated by..."*). Unpack stacked parentheticals into separate sentences, spell out acronyms on first use, avoid slash-compounds and raw identifiers when plain words work, and explain *what* and *why* in plain English before formulas or tables so the prose stands on its own. Tightening prose means cutting filler and repetition, never compressing distinct ideas into telegraphic shorthand.
- **Neutral, concrete tone (`WP:NPOV`, `WP:WEASEL`):** Avoid promotional adjectives (*"state-of-the-art"*, *"powerful"*) and vague attribution (*"studies show"*); attribute claims to named authors, teams, or benchmarks, and state source disagreements neutrally.
- **Inline wikilinks at first mention (`WP:BUILD`):** Link related wiki pages naturally in prose the first time they appear; keep `## See also` concise and limited to related pages not already linked in the body. Inline links are for wiki pages only: every external URL goes in a `[^id]:` footnote (`check` warns `inline_external_link`).
- **Summary style (`WP:SUMMARY`):** Keep canonical detail (explanations, tables, definitions) on one page and replace repeats elsewhere with a 1-sentence link. When a section grows large enough to stand on its own, spin it out into its own page and leave a 2–3 sentence summary plus a relative link.
- **No unflagged synthesis (`WP:SYNTH`):** Never combine claims from separate sources to imply a conclusion neither source states. If you record a hypothesis or inference, mark it explicitly as an inference, not a cited fact.
- **Rewrite and integrate, don't append (`WP:COATRACK`, `WP:UNDUE`):** Each fact has one home. Rewrite existing prose to weave new information in cleanly—adding a dedicated section only when it genuinely improves structure—rather than tacking on paragraphs, subsections, or `## Update` logs. Delete superseded claims, merge overlapping or stub pages, flatten sparse subfolders (1–2 pages), delete obsolete pages (Git keeps history; update incoming links and `index.md`), and keep weight proportional.

**Default section outlines by `type`** (use `##` for sections and `###` for subsections without skipping levels; omit sections that do not apply):
- **`concept`:** Lead (1–2 paragraphs) → Mechanism / Architecture → Trade-offs / Limitations → Applications / Comparisons → See also
- **`decision`:** Lead → Context → Chosen approach → Alternatives considered → Consequences
- **`protocol`:** Lead → Scope / Prerequisites → Procedure → Verification / Failure modes

**Voice exemplar** (clear when read aloud, active verbs, plain English before jargon):
> **Gene regulation** is the set of mechanisms a cell uses to control when, where, and how much RNA or protein it makes.[^alberts_2022] Every cell in an organism carries the same DNA, yet muscle cells and neurons behave differently because these controls turn different genes on or off.[^alberts_2022][^ptashne_2004]
>
> To start transcription, specialized proteins called transcription factors bind short DNA switches known as promoters and enhancers.[^ptashne_2004] Enhancers can sit tens of thousands of bases away from their target gene, so the DNA loops through the Mediator protein complex to bring them into contact.[^alberts_2022][^smith_2024] Once connected, they recruit helper enzymes that loosen tightly packed chromatin and let RNA polymerase copy the gene.[^alberts_2022]

## Garden workflow

When asked to **garden** a wiki:

1. Run `uv run scripts/podarcis.py check [-w "<wiki>"]` (and `index` only if `open` truncated the page list).
2. Fix all errors.
3. Resolve every warning, not just errors, following each message; if one is a deliberate exception, ask the user before suppressing it with page-level `ignore_warnings`. Non-obvious fixes: split long or multi-concept pages using Summary style; split crowded folders with `podarcis.py mv <page>... <subfolder>/ --section "<group>"` (batching multiple pages in one call); for `prose_list_item`, shorten the item or move its reasoning into prose but keep the list; resolve `figure_missing_license` by stating terms or replacing the image with an original mermaid redraw; for `stale_after_expired`, re-check the upstream source before bumping the date.
4. Audit what the validator cannot see: review the `index.md` tree and pages against Summary style and Rewrite and integrate across the whole wiki, delete per-source dump pages, and reorganize drifted folders with `podarcis.py mv`; then re-run `check`.
5. Report `abstract-only` citations so the user can decide which paywalled papers warrant supplying a local PDF.

On large wikis (when subagents are available), fan out read-only subagents per top-level topic folder for step 4's semantic audit and in parallel to re-check `stale_after_expired` upstream sources; parallelize edits only across strictly disjoint local rewrites, keeping merges, renames, cross-linking, `index.md` updates, `podarcis.py check`, and Git in the main agent.

To run gardening and synthesis unattended on a schedule, see [nightly maintenance](references/nightly.md).
