<div align="center">

<img src="docs/assets/podarcis-logo.png" alt="Podarcis" width="140" />

# Podarcis

**Build clean, verifiable Markdown wikis with your AI agent.**

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab.svg)](https://www.python.org/)
[![Format: OKF Markdown](https://img.shields.io/badge/Format-OKF%20Markdown-34d399.svg)](SKILL.md)

<br>

![Podarcis Wiki Preview](docs/assets/wiki-preview.png)

</div>

Podarcis is an AI agent skill for building and maintaining **[Open Knowledge Format (OKF)](https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md)** Markdown wikis across personal and team vaults. Give your agent a paper, slide deck, or internal doc, and it reads the source once, synthesizes it into single-concept pages with honest citations, and verifies the whole wiki automatically.

## Why Podarcis?

- **Zero repo bloat:** Papers, slide decks, and internal docs are read ephemerally and discarded after synthesis—only clean Markdown is committed to Git.
- **Honest, verifiable citations:** Every claim links to a canonical URL or DOI footnote tagged with `(p. 4, full-text)`, `(abstract-only)`, or `(accessed YYYY-MM-DD)` so you always know what was actually read.
- **Wikipedia-style coherence:** Single-concept pages, focused summaries, and strict separation between cited facts and inferences prevent wiki rot as your knowledge base grows.
- **Plain Git + Markdown:** Works natively with Obsidian, VS Code, GitHub, and any AI agent. Teammates just `git clone` a vault and start contributing.

## Quick Start

> **Prerequisite:** Have [uv](https://docs.astral.sh/uv/) and `git` installed on your machine—your agent runs Podarcis's helper tools automatically under the hood.

**Option A — Paste this prompt into your AI agent** (installs Podarcis globally and guides you through creating or cloning your first vault):

> Follow https://raw.githubusercontent.com/XicuM/podarcis/master/references/setup.md to install Podarcis and set up my first vault.

**Option B — Install the skill first, then ask your agent to set up a vault:**

```bash
npx skills add XicuM/podarcis -g
```

Once installed, just talk to your agent in plain English:
- *"Set up a Podarcis vault"* (create a new folder or clone an existing team repo)
- *"Read this paper and add it to my wiki"*
- *"What do we know about X?"*
- *"Garden my vault"* (split overgrown pages, fix stale links, and clean up structure)

## How It Works

You never need to run Podarcis's internal scripts yourself. Whenever you ask your agent to read, update, or garden a vault, it automatically:

1. **Syncs & maps the vault** so new knowledge fits into existing concept pages instead of creating duplicates.
2. **Reads sources selectively** from PDFs, Office docs, OpenAlex, or connected MCP tools without committing bulky files to Git.
3. **Runs deterministic health checks** before finishing—catching broken relative links, missing `#anchors`, out-of-sync footnotes, orphan pages, stale docs, and overgrown articles.

![Podarcis CLI Workflow](docs/assets/cli-workflow.png)

## Your Vaults

Vaults are plain folders on disk (registered in `~/.config/podarcis/vaults.yaml`) and can be opened directly in Obsidian, VS Code, or GitHub:

```text
my-vault/
├── podarcis.yaml            # Optional per-vault rules (page size limits, internet search policy)
├── .gitignore               # Keeps untracked local paywalled PDFs out of Git
├── index.md                 # Entry map linking top-level concepts and topic folders
├── <concept>.md             # Clean snake_case concept pages with footnote citations
└── <topic>/index.md         # Recursive subfolder maps for nested concept pages
```

For Obsidian users, enabling **Core plugins → Web viewer → Open external links in Web viewer** lets you inspect DOI, Google Drive, and GitLab citations right inside the app.

## Configuration

Optional user defaults live in `~/.config/podarcis/config.yaml` (`PODARCIS_CONFIG`) and can be overridden per vault in `<vault>/podarcis.yaml` (or via CLI flags where noted):

| Key | Default | Description |
| --- | --- | --- |
| `max_lines` | `300` | Warn (`page_too_long`) when a concept page exceeds this many lines (`--max-lines`). |
| `max_sections` | `6` | Warn (`too_many_sections`) when a concept page exceeds this many `##` sections (excluding `## See also`) (`--max-sections`). |
| `max_pages_per_dir` | `10` | Warn (`folder_too_crowded`) when a folder exceeds this many direct concept pages (`--max-pages-per-dir`). |
| `search_mode` | `open` | Search policy: `none` (no web search or `openalex_cli.py`), `academic` (`openalex_cli.py` only; forbids `abstract-only` citations), or `open` (web search + `openalex_cli.py`). |
| `allowed_sources` | `[]` (any) | Restrict footnote HTTP/HTTPS URLs to listed domains, URL prefixes (e.g. `git.example.com/team/docs`), or regexes (`re:...` / `^...`); others trigger `disallowed_source`. |

## License

Podarcis is licensed under [Apache-2.0](LICENSE); third-party notices are in [NOTICE.md](NOTICE.md).
