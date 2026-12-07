<div align="center">

# Podarcis

**Turn papers, slides, and team docs into a clean, verifiable Markdown wiki—without bloating Git.**

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab.svg)](https://www.python.org/)
[![Format: OKF Markdown](https://img.shields.io/badge/Format-OKF%20Markdown-34d399.svg)](SKILL.md)

<br>

![Podarcis Wiki Preview](docs/assets/wiki-preview.png)

</div>

Podarcis is a portable agent skill for building and maintaining **Open Knowledge Format (OKF)** Markdown wikis across personal and team vaults. Read sources once, synthesize them into single-concept pages with honest citations, and keep every vault healthy with a fast deterministic validator.

## Why Podarcis?

- **Zero repo bloat:** Papers, slide decks, and internal docs are read ephemerally via MCP or `/tmp` and discarded after synthesis—only clean Markdown in `wiki/` is committed to Git.
- **Honest, verifiable citations:** Every claim links to a canonical URL or DOI footnote tagged with `(p. 4, full-text)`, `(abstract-only)`, or `(accessed YYYY-MM-DD)` so you always know what was actually read.
- **Wikipedia-style coherence:** `WP:LEAD` scope contracts, `WP:SUMMARY` subtopic splitting, and `WP:SYNTH` guardrails prevent wiki rot as your knowledge base grows.
- **Plain Git + Markdown:** Works natively with Obsidian, VS Code, GitHub, and any AI agent. Teammates just `git clone` a vault and start contributing.

## Quick Start

**Option A — Paste this prompt into any agent** (installs Podarcis globally and guides you through creating or cloning your first vault):

> Follow https://raw.githubusercontent.com/XicuM/podarcis/master/references/setup.md to install Podarcis and set up my first vault.

**Option B — Install the skill first, then ask your agent to set up a vault:**

```bash
npx skills add XicuM/podarcis -g
```

Once installed, try asking your agent:
- *"Set up a Podarcis vault"* (new folder or clone an existing team repo)
- *"Read this paper and add it to my wiki"*
- *"What do we know about X?"* or *"Garden my vault"*

Vaults can live anywhere on disk and are registered in `~/.config/podarcis/vaults.yaml`.

## Built-in Health Checks

Podarcis includes a fast, deterministic CLI (`podarcis.py`) that maps your wiki and catches structural issues before they pile up—broken links, missing `#anchors`, out-of-sync footnotes, orphan pages, stale docs, and overgrown articles.

![Podarcis CLI Workflow](docs/assets/cli-workflow.png)

## CLI Tools

Requires [uv](https://docs.astral.sh/uv/) and Python 3.11+.

```bash
# Create, clone, or register a vault in one step
uv run scripts/podarcis.py setup ~/Documents/my-vault [--clone <url>]

# List registered vaults
uv run scripts/podarcis.py vaults

# Print a one-line-per-page map of a vault's wiki
uv run scripts/podarcis.py index <vault> --text

# Validate OKF frontmatter, relative links, #anchors, footnotes, and page health
uv run scripts/podarcis.py check <vault> [--summary]

# Extract paged/structured Markdown from PDF, DOCX, PPTX, XLSX, CSV, or TXT
uv run scripts/extract.py paper.pdf --out /tmp/paper.md

# Search and download OpenAlex works
uv run scripts/openalex_cli.py --help
```

## Development & License

Keep each script's adjacent `.lock` file beside it. Run the test suite with:

```bash
uv run --no-project --with pytest \
  --with-requirements scripts/podarcis.py \
  --with-requirements scripts/extract.py \
  --with-requirements scripts/openalex_cli.py \
  pytest -p no:cacheprovider -o pythonpath=scripts tests
```

Podarcis is licensed under [Apache-2.0](LICENSE); third-party notices are in [NOTICE.md](NOTICE.md).
