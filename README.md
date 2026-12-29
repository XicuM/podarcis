<div align="center">

<img src="docs/assets/podarcis-logo.png" alt="Podarcis" width="140" />

# Podarcis

**Build clean, verifiable Markdown wikis with your AI agent.**

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab.svg)](https://www.python.org/)
[![Format: OKF Markdown](https://img.shields.io/badge/Format-OKF%20Markdown-34d399.svg)](https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md)

<br>

![Podarcis Wiki Preview](docs/assets/wiki-preview.png)

</div>

Podarcis is an AI agent skill for building and maintaining personal and team **[Open Knowledge Format (OKF)](https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md)** Markdown wikis. Give your agent a paper, slide deck, or internal doc. It reads the source once, writes it into single-concept pages with honest citations, and verifies the whole wiki.

## Why Podarcis?

- **No repo bloat:** Papers, slide decks, and internal docs are read from copies outside the wiki, and papers stay cached there so reviewers can re-check citations. Only clean Markdown is committed to Git.
- **Honest, verifiable citations:** Every claim cites a canonical URL or DOI, tagged `(p. 4, full-text)`, `(abstract-only)`, or `(accessed YYYY-MM-DD)`, so you always know what was actually read.
- **Wikipedia-style coherence:** Single-concept pages and a clear line between cited facts and inferences keep the wiki from rotting as it grows.
- **Plain Git + Markdown:** Works natively with Obsidian, VS Code, GitHub, and any agent that supports skills (Claude Code, Codex, OpenCode, …). Teammates just `git clone` a wiki and start contributing.

## Quick Start

> **Prerequisite:** Install [uv](https://docs.astral.sh/uv/) and `git`. Your agent runs Podarcis's helper tools through uv, which provides Python and downloads their dependencies on first use. The agent therefore needs network access once; sandboxed agents such as Codex CLI may need it allowed.

**Option A — Paste this prompt into your AI agent** (installs Podarcis globally and guides you through creating or cloning your first wiki):

> Follow https://raw.githubusercontent.com/XicuM/podarcis/main/references/setup.md to install Podarcis and set up my first wiki.

**Option B — Install the skill first, then ask your agent to set up a wiki:**

```bash
npx skills add XicuM/podarcis -g
```

In Claude Code, you can install it as a plugin instead:

```
/plugin marketplace add XicuM/podarcis
/plugin install podarcis@podarcis
```

Once installed, just talk to your agent in plain English:

| Task | Example prompt | What your agent does |
| --- | --- | --- |
| **Create a wiki** | *"Set up a Podarcis wiki in ~/wikis/ml for my machine learning notes"* | Creates the folder with `index.md`, `AGENTS.md`, `podarcis.yaml`, and Git, and registers it as a [skill](#every-wiki-is-a-skill) so agents in any project can consult it. |
| **Join a team wiki** | *"Clone our team wiki from git@gitlab.example.com:lab/wiki.git into ~/wikis/lab"* | Clones, registers, and reports the wiki's health. |
| **Follow a wiki read-only** | *"Add ~/wikis/lab as a read-only wiki"* | Only pulls and reads it; never edits, commits, or pushes. |
| **Add a paper** | *"Add https://doi.org/10.48550/arXiv.1706.03762 to my ml wiki, under architectures"* | Reads the relevant sections, weaves them into existing pages with `(p. N, full-text)` footnotes, checks the result, and commits locally. |
| **Compare sources** | *"Synthesize these three papers on LoRA into one page comparing them"* | Digests each source separately (in parallel subagents if available), then writes one coherent, cited page. |
| **Track a recurring source** | *"Pull our GitLab design docs into hardware/ and remember that source"* | Syncs them into the wiki and saves the source and its version in the wiki's `AGENTS.md`, so the next sync only reads what changed. |
| **Draw a timeline** | *"Make a timeline of the milestones of our accelerator projects"* | Writes a table of dated, cited milestones with one `Track` per line of work and a `Builds on` column for what each one takes work from; `check` draws it as an SVG figure, one lane per track, and redraws it whenever the table changes. |
| **Ask your wiki** | *"What does my ml wiki say about attention scaling? Cite the pages"* | Answers only from the wiki, linking the pages it used; changes nothing. You rarely need to name the wiki: a question on its topics usually finds it. |
| **Garden** | *"Garden my ml wiki: split overgrown pages and fix broken links"* | Runs the checks, splits or merges pages, and moves them with link rewriting. |
| **Restrict sources** | *"In the lab wiki, only cite doi.org and our GitLab—no web search"* | Sets `search_mode: academic` and `allowed_sources` in `podarcis.yaml`. |
| **Review what changed** | *"Review my ml wiki"*, or any request to push it | Has fresh subagents cold-read and fact-check all text that has not passed review yet, and fixes what they flag. |
| **Maintain it on a schedule** | *"Set up scheduled maintenance for the lab wiki"* | Configures CI to run an unattended agent that brings in source changes and fixes what the checks report, then opens a merge request for you to review ([guide](references/maintenance.md)). |

### Updating

Your agent tells you once when a new release is out, and its footer notes the first session after you update (checked once a day; turn off with `check_updates: false` in `~/.config/podarcis/config.yaml`). To update:

```bash
npx skills update          # if installed via npx skills
claude plugin update podarcis@podarcis   # if installed as a Claude Code plugin
git -C <skill-dir> pull    # if installed via git clone
```

## Sources

Podarcis reads some sources itself and uses your agent's own tools for the rest:

| Source | How it is read | Setup |
| --- | --- | --- |
| Papers (DOI, arXiv, OpenAlex) | Built in: `openalex_cli.py` searches OpenAlex and downloads open-access PDFs into a local cache, keyed by DOI, that fact-checkers reuse. For a paywalled paper, give your agent the PDF and it caches it under the DOI. | None. Optional [OpenAlex](https://openalex.org) API key: save it as the only content of `~/.config/podarcis/openalex_api_key` (mode 600), or set `OPENALEX_API_KEY`. |
| Local files (PDF, PPTX, DOCX, XLSX, CSV/TSV, MD, TXT) | Built in: `extract.py` | None. Figures and scanned pages are rendered to PNG on demand, so agents that read images can check them visually. There is no OCR. |
| Web pages | Your agent's web search and fetch tools | None. Allowed or blocked by `search_mode`. |
| Google Drive, GitLab, Confluence, Notion, … | Not built in: any MCP server or CLI your agent has (e.g. a Drive MCP server, `glab`) | Connect it in your agent (see its MCP docs, e.g. `claude mcp add` in Claude Code). Then ask your agent to remember the source; it saves it in the wiki's `AGENTS.md` so teammates' agents use it too. |

## Your Wikis

A wiki is a plain folder. Open it directly in Obsidian (every wiki is a valid vault), VS Code, or GitHub:

```text
my-wiki/
├── podarcis.yaml            # Marks a Podarcis wiki; optional per-wiki rules (page size limits, search policy)
├── podarcis.lock            # Text that passed review, written by the script: commit it, never edit it
├── AGENTS.md                # Tells agents to load the podarcis skill; holds saved sources & wiki-specific rules
├── index.md                 # Entry map linking top-level concepts and topic folders
├── <concept>.md             # Clean snake_case concept pages with footnote citations
└── <topic>/index.md         # Recursive subfolder maps for nested concept pages
```

For Obsidian users, enabling **Core plugins → Web viewer → Open external links in Web viewer** lets you inspect DOI, Google Drive, and GitLab citations right inside the app.

### Every wiki is a skill

Registering a wiki makes it a skill of its own: `~/.agents/skills/wiki-<name>/SKILL.md`, linked into `~/.claude/skills` for Claude Code. Its description is built from the `topics:` in the wiki's `podarcis.yaml`, so everyone who clones a team wiki gets the same ones. For example, `topics: transformer architectures, attention, fine-tuning (LoRA), evaluation` gives:

```yaml
name: wiki-ml
description: Cited knowledge base on transformer architectures, attention, fine-tuning (LoRA), evaluation. Load it whenever a task involves any of these topics, even if the user does not mention it, and check it before answering from memory or searching the web.
```

Agents list their skills at the start of every session, so an agent working in any project, in any harness that reads skills, knows which wikis exist and what they cover. When a task touches a wiki's topics, it consults that wiki without being asked: a question about LoRA while coding can pull in your ml wiki. The skill itself is a few lines that point the agent to Podarcis and the wiki's path.

- **The topics do the routing.** Vague topics ("my notes") mean the wiki is never picked; tell your agent which topics a wiki covers when you set it up.
- **Every session sees every registered wiki's name and topics**, not its content. To keep a wiki out of other sessions, remove it (`wiki remove`, which keeps its files) and point the agent at its path when you need it.
- **Your agent manages them for you**: *"rename my ml wiki to research"*, *"the lab wiki moved to ~/work/lab"*, *"the finance wiki also covers pensions"*, or *"stop listing my personal wiki"* run `wiki rename`, `wiki set`, or `wiki remove` ([recipe](references/setup.md#managing-registered-wikis)).

## Configuration

Optional user defaults live in `~/.config/podarcis/config.yaml` (`PODARCIS_CONFIG`) and can be overridden per wiki in `<wiki>/podarcis.yaml` (or via CLI flags where noted):

| Key | Default | Description |
| --- | --- | --- |
| `max_words` | `8000` | Warn (`page_too_long`) when a concept page's readable prose (excluding headings, lists, tables, captions, code and footnotes) exceeds this many words, Wikipedia's split threshold. |
| `max_sections` | `6` | Warn (`too_many_sections`) when a concept page exceeds this many `##` sections (excluding `## See also`). |
| `max_pages_per_dir` | `10` | Warn (`folder_too_crowded`) when a folder exceeds this many direct concept pages. |
| `max_list_item_words` | `40` | Warn (`prose_list_item`) when a list item exceeds this many words. |
| `subagents` | `{coldread: true, factcheck: true}` | Reviewer subagents `podarcis.py review` asks for: a cold read of the new text on each page, and a fact check of each page with new claims or new uncited sentences. Set either to `false`, for example when the agent runs on a weak model; `review` then lists those pages as unreviewed. A wiki can override one switch and inherit the other. |
| `search_mode` | `open` | Search policy: `none` (no web search or `openalex_cli.py`), `academic` (`openalex_cli.py` only), or `open` (web search + `openalex_cli.py`). |
| `allowed_sources` | `[]` (any) | Restrict what footnotes cite to listed domains, URL prefixes (e.g. `git.example.com/team/docs`), regexes (`re:...` / `^...`), or local folders (e.g. `path:../lab-wiki`, relative to the wiki root); others trigger `disallowed_source`. |
| `topics` | none | What the wiki covers; becomes its [skill](#every-wiki-is-a-skill) description. `podarcis.yaml` only, set by `wiki add` or `wiki set --topics`. |
| `types` | `[]` (any) | Restrict frontmatter `type` values to this list (exact match); others trigger `unknown_type`. |
| `ignore_warnings` | `[]` | YAML list of warning codes to suppress (e.g. `[orphan_page]`, or `[title_h1]` to stop requiring a `# <title>` H1 after the frontmatter); never suppresses errors. |
| `error_on_warnings` | `[]` | YAML list of warning codes to treat as errors, so `check` exits with code 1 (e.g. `[uncited_paragraph, disallowed_source]` for CI, `[unreviewed_claims]` to block text no review has passed, or `[missing_type, frontmatter_missing]` to require OKF frontmatter on every page). |
| `check_updates` | `true` | Check the version on GitHub's `main` once every 24h during `open`; user config only, refused in `podarcis.yaml` (also disabled by `PODARCIS_NO_UPDATE_CHECK=1`). |
| `source_cache_mb` | `2048` | Size cap of the paper cache in `~/.cache/podarcis/sources` (`$XDG_CACHE_HOME`); `open` deletes the least recently used papers above it. Papers without a free public copy (such as PDFs you supplied) are never deleted and don't count toward it. Lower it on shared servers. User config only, refused in `podarcis.yaml`. Deleting the folder is safe. |

A page can also set `ignore_warnings` or `error_on_warnings` in its own frontmatter to apply those codes to that page only.

## How It Works

![Podarcis Architecture](docs/assets/architecture.png)

You never run Podarcis's scripts yourself. Your agent applies the skill's [method](SKILL.md#method): checkpoints that fire whenever their situation comes up, so a lookup can turn into a fix at any point. A typical edit runs:

```mermaid
flowchart TD
    U@{ shape: sl-rect, label: "User request" } --> O["1. Open and sync"]
    O --> M["2. Map relevant pages"]
    M --> Q{"Edit the wiki?"}
    Q -->|no| a(["Answer citing pages"])
    Q -->|yes| S["3. Read sources"]
    SRC@{ shape: docs, label: "Sources: papers,<br/>docs, code" } -.->|OpenAlex<br>GDrive MCP<br>Webfetch| S
    S --> I["4. Integrate"]
    I --> V["5. Check, fix errors"]
    V --> C["6. Commit pages"]
    C --> D{"Push, merge, or<br/>review asked?"}
    D -->|no| a2(["Report what awaits review"])
    D -->|yes| R@{ shape: procs, label: "7. <b>One subagent per unreviewed page</b><br/>cold read, then fact check" }
    R --> L["Record what passed,<br/>fix what was flagged"]
    L -->|fix cites a new source| R
    L --> P(["Commit and push"])
    classDef sub stroke-dasharray: 6 4
    class R sub
```

1. **Open and sync:** pulls the latest wiki (only if your working tree is clean) and loads its rules, page index, and health.
2. **Map:** finds the pages that already cover the topic, so new knowledge extends them instead of duplicating them. A question stops here: the agent answers from the wiki and links the pages it used.
3. **Read sources:** reads only the relevant sections and figures, from temporary copies that are never committed.
4. **Integrate:** rewrites or creates pages, citing every claim in a footnote.
5. **Verify:** fixes every error a deterministic check finds (broken links and anchors, out-of-sync footnotes, orphan pages).
6. **Commit:** commits only the files it changed. Later edits pile up unreviewed, and answers that rest on them say so.
7. **Review:** once, before a push or merge or when you ask. A fresh subagent, which has none of the writer's context, **cold-reads** each page with new text. It sees only the page and the descriptions of the pages it links, and reports where a reader would get lost in the new text; problems in older text are left for gardening. Then each new citation on any edited page is **fact-checked** against its source, along with each new uncited sentence, so a conclusion stronger than the sources allow cannot slip through without a footnote. The agent fixes what the reads report in one round, and gets a second fact check, of the rewritten statements only, when a fix cites a new source.

`podarcis.lock` keeps a short hash of every sentence that passed review, so nothing is read twice, whether you move, squash, or rebase it. CI can then require reviews without running any: with `error_on_warnings: [unreviewed_claims]`, `check` fails on unreviewed text outside drafts. It trusts the agent to record verdicts honestly; it catches forgotten reviews, not faked ones. New wikis start with the file. In an older wiki, ask your agent to start it (`podarcis.py reviewed --init`); until then every edit is reviewed before its commit.

### Scheduled Maintenance

You can also run Podarcis unattended on a schedule. It diffs your saved sources against the version the wiki last synced, updates the affected pages, fixes what the checks report, and reviews drafts, then opens a merge request for review ([guide](references/maintenance.md)):

```mermaid
flowchart TD
    T(["<b>Scheduler</b><br>GitHub or GitLab CI"]) --> O{"Unmerged maintenance/*<br>branch exists?"}
    O -->|yes| X(["Stop"])
    O -->|no| F["Fresh checkout of main"] --> K
    SRC@{ shape: docs, label: "Sources" } -.->|OpenAlex<br>GDrive MCP<br>Webfetch| K["Sync changed sources,<br/>fix warnings, review drafts"]
    K --> CH{"Anything<br/>changed?"} -->|no| X
    CH -->|yes| R@{ shape: procs, label: "<b>One subagent per edited page</b><br/>cold read, then fact check" }
    R --> B{"Clear and<br/>supported?"}
    B -->|no, under 3 reads| FX["Fix the articles<br/>and re-run check"]
    FX --> R
    B -->|yes, or 3rd read| E["Run check and fix errors<br/>(at most 5 rounds)"]
    E --> MR@{ shape: doc, label: "Separate job opens a<br/>merge request with a report" }
    MR --> CI["CI check job"] --> HU@{ shape: sl-rect, label: "Human reviews and merges" }
    classDef sub stroke-dasharray: 6 4
    class R sub
```

The report lists the errors `check` still finds and the issues the last cold reads and fact checks still flag. The agent never holds a token that can push or merge: a separate job opens the merge request, CI runs `check` on it, and you decide whether to merge.

## Development

Run the tests with all scripts' dependencies:

```bash
uv run --with pytest --with pyyaml --with polite-http --with pymupdf --with pymupdf4llm --with python-docx --with python-pptx --with openpyxl pytest tests
```

## License

Podarcis is licensed under [Apache-2.0](LICENSE); third-party notices are in [NOTICE.md](NOTICE.md).

---

## 🦎 Salvem ses Sargantanes!

Podarcis is named after the genus of Mediterranean wall lizards. The Ibiza wall lizard (*Podarcis pityusensis*), endemic to Ibiza and Formentera, is threatened with extinction by invasive snakes. Learn about and support its conservation at **[Protegim ses Sargantanes](https://protegimsessargantanes.org/en/home-english/)**.
