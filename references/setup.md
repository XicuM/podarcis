# Setup recipe

Install Podarcis globally (if needed) and create, clone, or register a wiki in one command.

**Prerequisites:** Requires `uv` ([install](https://docs.astral.sh/uv/getting-started/installation/)) and `git` ([install](https://git-scm.com/downloads)) (`uv` provides Python 3.11+). If either is missing, stop and ask the user to install it; never `pip install` dependencies or run scripts without `uv`. The first `uv run` of a script downloads and caches its dependencies (subsequent runs reuse the cache offline); if the first run fails due to network or sandbox restrictions, ask the user for network access instead of retrying.

## Protocol

0. **Install the skill globally (skip if already installed):**
   - Check whether Podarcis is already installed in your agent's skills directory. If not, install it:
     ```bash
     npx skills add XicuM/podarcis -g
     ```
     (Or `git clone https://github.com/XicuM/podarcis.git` into your agent's skills directory.)
   - Commands below use `scripts/...` paths relative to that installed skill directory.

1. **Ask at most one question, covering only what the user has not already given:**
   - *"Where should your wiki live (a path, new or existing), and do you have a Git URL for its remote (optional, to push and share it)?"*
   - If the user gave only a path and it has no remote yet (`git -C <path> remote`), ask just: *"Do you want to connect it to a Git remote? Paste the URL, or skip."*
   - Do not ask for a slug or description unless the user wants custom ones—`podarcis.py setup` infers defaults from the folder name.

2. **Run one setup command:**
   ```bash
   uv run scripts/podarcis.py setup <path> [--remote <url>] [--name <slug>] [--description "<desc>"] [--read-only]
   ```
   It registers the wiki in `~/.config/podarcis/config.yaml` and picks what to do from `<path>` and `--remote`:

   | `<path>` | Without `--remote` | With `--remote <url>` |
   |---|---|---|
   | New or empty | Creates `index.md`, `README.md`, `AGENTS.md`, and a `podarcis.yaml` marker | Clones `<url>`; an empty remote gets the same scaffold |
   | Existing | Leaves its files as they are | Same, and adds `<url>` as `origin` |

   - **Git:** Every writable wiki is versioned, so `setup` runs `git init` unless `<path>` is already inside a Git work tree. A wiki nested in a larger repo uses that repo, and `--remote` refuses it rather than change that repo's remote. When `setup` scaffolds a new wiki (or an empty remote), commit the initial scaffold files (`index.md`, `README.md`, `AGENTS.md`, `podarcis.yaml`) so the working tree starts clean; never push automatically (ask if a remote was connected).
   - **`--remote`** never pushes. It is a no-op when `origin` already has that URL and refuses a different one. Re-run `setup <path> --remote <url>` to connect an already registered wiki later.
   - **`--read-only`:** The agent only pulls and reads the wiki. A new read-only wiki needs `--remote`, since it could never get content otherwise.

## Optional follow-ups

- **Nightly maintenance:** If the wiki has a remote and saved sources in `AGENTS.md`, mention once that an agent can synthesize and garden it unattended every night ([nightly maintenance](nightly.md)). Do not repeat the offer if declined.
- **Obsidian:** Mention enabling **Web viewer** (*Settings → Core plugins → Web viewer → Open external links in Web viewer*) so DOI, Drive, and GitLab citations open inside Obsidian.

## Watch out

- **Never touch global or project agent configs silently:** Ask before editing global or project agent/MCP configuration files.

## Configuration

User defaults live in `~/.config/podarcis/config.yaml` (override with `PODARCIS_CONFIG`). `<wiki>/podarcis.yaml` overrides them per wiki and accepts only the eleven keys below (never add custom keys such as `sources:`). A key set in `podarcis.yaml` replaces the user value entirely, lists included, so copy any user entries you want to keep. Edit the user config when the user asks for all wikis, and `podarcis.yaml` (committed with the wiki) when they ask for one wiki or a team policy:

- `max_lines` (300), `max_sections` (6), `max_pages_per_dir` (10), `max_paragraph_words` (140), `max_list_item_words` (40): limits that `check` warns about.
- `coldread_min_words` (40): the words of new prose a page needs before `review` asks for a cold read (see Workflow step 5 in `SKILL.md`); `0` cold-reads every page with any new prose. `review` compares the wiki with the last commit sentence by sentence, so text that only moved does not count. It never cold-reads `index.md` or other reserved files, nor glossaries. It asks for a fact check, after the cold read, when a page has a new or re-cited claim (a footnoted sentence whose text or footnote changed) whose footnote has a link.
- `search_mode`: `none` (no web search or `openalex_cli.py`), `academic` (`openalex_cli.py` only, no general web search), or `open` (default: web search + `openalex_cli.py`). It governs how you search; `check` cannot see that, so teams that need enforcement also set `allowed_sources`.
- `allowed_sources`: when non-empty, a strict allowlist of citation domains (e.g., `git.example.com`), URL prefixes (e.g., `https://git.example.com/team/docs` or `git.example.com/team/docs`), or regexes (`re:...` / `^...`); `check` warns `disallowed_source` on any other footnote URL.
- `types`: when non-empty, the allowed frontmatter `type` values (exact match); `check` warns `unknown_type` on others.
- `ignore_warnings`: a YAML list of warning codes to suppress; never affects errors.
- `error_on_warnings`: a YAML list of warning codes to treat as errors (exit code 1), e.g. to block uncited prose in CI.

A page can also set `ignore_warnings` or `error_on_warnings` in its own frontmatter; those codes apply to that page only, on top of the wiki's.

The user config alone may also hold `wikis` (registered wiki paths, managed by `podarcis.py setup`), `openalex_api_key` (used by `openalex_cli.py` when `OPENALEX_API_KEY` is unset), and `check_updates` (`true` by default; set `false` or `PODARCIS_NO_UPDATE_CHECK=1` to disable the daily GitHub release check in `open`). Never write any of those to `podarcis.yaml` (it is committed; `check` refuses them), and never print or repeat `openalex_api_key`.
