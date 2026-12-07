# Podarcis

A portable skill for building and maintaining **Open Knowledge Format (OKF)** Markdown wikis across any number of personal and team vaults. Podarcis keeps vaults lightweight—pure Markdown in `wiki/`, ephemeral source ingestion via MCP or `/tmp`, Wikipedia-inspired editorial rules, and a fast deterministic validator.

## Quick start

**Option A — Paste this prompt into any agent** (installs Podarcis globally and guides you through setting up or cloning your first vault):

> Follow https://raw.githubusercontent.com/XicuM/podarcis-skill/master/references/setup.md to install Podarcis and set up my first vault.

**Option B — Install the skill first, then ask your agent to set up a vault:**

```bash
npx skills add XicuM/podarcis-skill -g
```

Then ask your agent: *"Set up a Podarcis vault"* (new or cloned from a team repo). Vaults can live anywhere on disk and are registered in `~/.config/podarcis/vaults.yaml`. Each vault is a single plain Git repo (pure Markdown in `wiki/`), so teammates can `git clone` a team vault and use it immediately with any agent.

## CLI tools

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

## Design principles

- **OKF-native (`SKILL.md`):** Non-reserved pages in `wiki/` use YAML frontmatter with `type`, `title`, and `description`; Markdown footnotes are the single source of truth for citations.
- **Ephemeral sources (`references/sources.md`):** Read papers and internal docs via MCP or `/tmp`, cite canonical URLs with `(locator, full-text|abstract-only|accessed YYYY-MM-DD)`, and keep raw binaries out of Git.
- **Wikipedia-style coherence:** `WP:LEAD` scope contracts, `WP:SUMMARY` subtopic splitting, `WP:SYNTH` protection against unflagged cross-source leaps, and `podarcis.py check` warnings for orphans, dead ends, and disjoint citation clusters.

## Development

Keep each script's adjacent `.lock` file beside it.

```bash
uv run --no-project --with pytest \
  --with-requirements scripts/podarcis.py \
  --with-requirements scripts/extract.py \
  --with-requirements scripts/openalex_cli.py \
  pytest -p no:cacheprovider -o pythonpath=scripts tests
```

Podarcis is [Apache-2.0](LICENSE); third-party notices are in [NOTICE.md](NOTICE.md).
