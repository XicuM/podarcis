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

Podarcis is an AI agent skill for building and maintaining **[Open Knowledge Format (OKF)](https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md)** Markdown wikis across personal and team wikis. Give your agent a paper, slide deck, or internal doc, and it reads the source once, synthesizes it into single-concept pages with honest citations, and verifies the whole wiki automatically.

## Why Podarcis?

- **Zero repo bloat:** Papers, slide decks, and internal docs are read ephemerally and discarded after synthesis—only clean Markdown is committed to Git.
- **Honest, verifiable citations:** Every claim links to a canonical URL or DOI footnote tagged with `(p. 4, full-text)`, `(abstract-only)`, or `(accessed YYYY-MM-DD)` so you always know what was actually read.
- **Wikipedia-style coherence:** Single-concept pages, focused summaries, and strict separation between cited facts and inferences prevent wiki rot as your knowledge base grows.
- **Plain Git + Markdown:** Works natively with Obsidian, VS Code, GitHub, and any agent that supports skills (Claude Code, Codex, OpenCode, …). Teammates just `git clone` a wiki and start contributing.

## Quick Start

> **Prerequisite:** Have [uv](https://docs.astral.sh/uv/) and `git` installed on your machine—your agent runs Podarcis's helper tools automatically under the hood. uv provides Python, and the first use downloads the tools' dependencies, so the agent needs network access once (sandboxed agents such as Codex CLI may need it allowed).

**Option A — Paste this prompt into your AI agent** (installs Podarcis globally and guides you through creating or cloning your first wiki):

> Follow https://raw.githubusercontent.com/XicuM/podarcis/main/references/setup.md to install Podarcis and set up my first wiki.

**Option B — Install the skill first, then ask your agent to set up a wiki:**

```bash
npx skills add XicuM/podarcis -g
```

### Updating

`podarcis.py status` checks for new GitHub releases once every 24 hours (opt out with `check_updates: false` in `~/.config/podarcis/config.yaml` or `PODARCIS_NO_UPDATE_CHECK=1`). To update an existing install:

```bash
npx skills update          # if installed via npx skills
git -C <skill-dir> pull    # if installed via git clone
```

Once installed, just talk to your agent in plain English:

| Task | Example prompt | What your agent does |
| --- | --- | --- |
| **Create a wiki** | *"Set up a Podarcis wiki in ~/wikis/ml"* | Creates and registers the folder with `index.md`, `.gitignore`, and Git. |
| **Join a team wiki** | *"Clone our team wiki from git@gitlab.example.com:lab/wiki.git into ~/wikis/lab"* | Clones, registers, and reports the wiki's health. |
| **Follow a wiki read-only** | *"Add ~/wikis/lab as a read-only wiki"* | Only pulls and reads it; never edits, commits, or pushes. |
| **Add a paper** | *"Add https://doi.org/10.48550/arXiv.1706.03762 to my ml wiki, under architectures"* | Reads the relevant sections, weaves them into existing pages with `(p. N, full-text)` footnotes, runs the checks, and commits locally. |
| **Compare sources** | *"Synthesize these three papers on LoRA into one page comparing them"* | Digests each source separately (in parallel subagents if available), then writes one coherent, cited page. |
| **Track a recurring source** | *"Pull our GitLab design docs into hardware/ and remember that source"* | Syncs them into the wiki and saves the source in the wiki's `AGENTS.md` for next time. |
| **Ask your wiki** | *"What does my ml wiki say about attention scaling? Cite the pages"* | Answers only from the wiki, linking the pages it used; changes nothing. |
| **Garden** | *"Garden my ml wiki: split overgrown pages and fix broken links"* | Runs the checks, splits or merges pages, and moves them with link rewriting. |
| **Restrict sources** | *"In the lab wiki, only cite doi.org and our GitLab—no web search"* | Sets `search_mode: academic` and `allowed_sources` in `podarcis.yaml`. |
| **Maintain it nightly** | *"Set up nightly maintenance for the lab wiki"* | Configures an unattended agent that synthesizes new sources and gardens the wiki each night, opening a merge request for you to review ([guide](references/nightly.md)). |

Your agent never pushes on its own: it commits locally and asks whether to push.

## How It Works

![Podarcis Architecture](docs/assets/architecture.png)

You never need to run Podarcis's internal scripts yourself. Whenever you ask your agent to read, update, or garden a wiki, it automatically:

1. **Syncs & maps the wiki** so new knowledge fits into existing concept pages instead of creating duplicates.
2. **Reads sources selectively** from PDFs, Office docs, OpenAlex, or connected MCP tools without committing bulky files to Git.
3. **Runs deterministic health checks** before finishing—catching broken relative links, missing `#anchors`, out-of-sync footnotes, orphan pages, stale docs, and overgrown articles.

![Podarcis CLI Workflow](docs/assets/cli-workflow.png)

### Nightly Maintenance

You can also run Podarcis unattended on a schedule to synthesize new sources, refresh stale pages, and garden the wiki—opening a merge request for human review ([guide](references/nightly.md)):

![Podarcis Nightly Maintenance](docs/assets/nightly-workflow.png)

## Sources

Podarcis reads some sources itself and uses your agent's own tools for the rest:

| Source | How it is read | Setup |
| --- | --- | --- |
| Papers (DOI, arXiv, OpenAlex) | Built in: `openalex_cli.py` searches OpenAlex and downloads open-access PDFs | None. Optional [OpenAlex](https://openalex.org) API key: add `openalex_api_key: <key>` to `~/.config/podarcis/config.yaml`. |
| Local files (PDF, PPTX, DOCX, XLSX, CSV/TSV, MD, TXT) | Built in: `extract.py` | None. Figures (and scanned pages) are marked and rendered to PNG on demand, so agents that read images check them visually; there is no OCR. |
| Web pages | Your agent's web search and fetch tools | None. Allowed or blocked by `search_mode`. |
| Google Drive, GitLab, Confluence, Notion, … | Not built in: any MCP server or CLI your agent has (e.g. a Drive MCP server, `glab`) | Connect it in your agent (see its MCP docs, e.g. `claude mcp add` in Claude Code). Then ask your agent to remember the source; it saves it in the wiki's `AGENTS.md` so teammates' agents use it too. |

## Your Wikis

Wikis are plain folders on disk (registered in `~/.config/podarcis/config.yaml`) and can be opened directly in Obsidian (a wiki is a valid Obsidian vault), VS Code, or GitHub:

```text
my-wiki/
├── podarcis.yaml            # Marks a Podarcis wiki; optional per-wiki rules (page size limits, search policy)
├── AGENTS.md                # Tells agents to load the podarcis skill; holds saved sources & wiki-specific rules
├── .gitignore               # Keeps untracked local paywalled PDFs out of Git
├── index.md                 # Entry map linking top-level concepts and topic folders
├── <concept>.md             # Clean snake_case concept pages with footnote citations
└── <topic>/index.md         # Recursive subfolder maps for nested concept pages
```

For Obsidian users, enabling **Core plugins → Web viewer → Open external links in Web viewer** lets you inspect DOI, Google Drive, and GitLab citations right inside the app.

## Configuration

Optional user defaults live in `~/.config/podarcis/config.yaml` (`PODARCIS_CONFIG`) and can be overridden per wiki in `<wiki>/podarcis.yaml` (or via CLI flags where noted):

| Key | Default | Description |
| --- | --- | --- |
| `max_lines` | `300` | Warn (`page_too_long`) when a concept page exceeds this many lines (`--max-lines`). |
| `max_sections` | `6` | Warn (`too_many_sections`) when a concept page exceeds this many `##` sections (excluding `## See also`) (`--max-sections`). |
| `max_pages_per_dir` | `10` | Warn (`folder_too_crowded`) when a folder exceeds this many direct concept pages (`--max-pages-per-dir`). |
| `max_paragraph_words` | `140` | Warn (`long_paragraph`) when a paragraph exceeds this many words (`--max-paragraph-words`). |
| `max_list_item_words` | `40` | Warn (`prose_list_item`) when a list item exceeds this many words (`--max-list-item-words`). |
| `search_mode` | `open` | Search policy: `none` (no web search or `openalex_cli.py`), `academic` (`openalex_cli.py` only), or `open` (web search + `openalex_cli.py`). |
| `allowed_sources` | `[]` (any) | Restrict footnote HTTP/HTTPS URLs to listed domains, URL prefixes (e.g. `git.example.com/team/docs`), or regexes (`re:...` / `^...`); others trigger `disallowed_source`. |
| `types` | `[]` (any) | Restrict frontmatter `type` values to this list (exact match); others trigger `unknown_type`. |
| `ignore_warnings` | `[]` | YAML list of warning codes to suppress (e.g. `[orphan_page]`, or `[title_h1]` to stop requiring a `# <title>` H1 after the frontmatter); never suppresses errors. |
| `error_on_warnings` | `[]` | YAML list of warning codes to treat as errors, so `check` exits with code 1 (e.g. `[uncited_paragraph, disallowed_source]` for CI). |
| `openalex_api_key` | none | OpenAlex API key; user config only, refused in `podarcis.yaml` (see [Sources](#sources)). |
| `wikis` | `{}` | Registered wiki names mapped to local paths (and optional `description`, `read_only`); user config only, managed by `podarcis.py setup` and refused in `podarcis.yaml`. |
| `check_updates` | `true` | Check GitHub releases once every 24h during `status`; user config only, refused in `podarcis.yaml` (also disabled by `PODARCIS_NO_UPDATE_CHECK=1`). |

A page can also set `ignore_warnings` or `error_on_warnings` in its own frontmatter to apply those codes to that page only.

## Development

Run the tests with all scripts' dependencies:

```bash
uv run --with pytest --with pyyaml --with httpx --with polite-http --with pymupdf --with pymupdf4llm --with python-docx --with python-pptx --with openpyxl pytest tests
```

## License

Podarcis is licensed under [Apache-2.0](LICENSE); third-party notices are in [NOTICE.md](NOTICE.md).
