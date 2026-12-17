# Setup recipe

Install Podarcis globally (if needed) and create, clone, or register a wiki in one command.

**Prerequisites:** `uv` ([install](https://docs.astral.sh/uv/getting-started/installation/)) and `git` ([install](https://git-scm.com/downloads)). The first `uv run` caches dependencies for offline reuse.

## Protocol

0. **Install the skill globally (skip if already installed):**
   - Check whether Podarcis is already installed in your agent's skills directory. If not, install it:
     ```bash
     npx skills add XicuM/podarcis -g
     ```
     (Or `git clone https://github.com/XicuM/podarcis.git` into your agent's skills directory.)
   - Commands below use `scripts/...` paths relative to that installed skill directory.

1. **Ask at most one question** for anything the user has not already given: the local path for the wiki, an optional Git remote URL, and the topics the wiki covers. Agents in other projects find the wiki only by matching their task against these topics, so pass them as `--description` (`wiki setup` adds the "Use when…" sentence). Pick the wiki's `<name>` yourself: one or two words from the topic or folder (`tmu`, `ml-notes`), lowercase with hyphens, without the word "wiki" (the skill is already `wiki-<name>`). Ask only if the user has a preference (`wiki rename` changes it later).

2. **Run one setup command:**
   ```bash
   uv run scripts/podarcis.py wiki setup <name> <path> [--remote <url>] [--description "<topics>"] [--read-only]
   ```
   `wiki setup` registers the wiki as the skill `~/.agents/skills/wiki-<name>/SKILL.md` (linked into `~/.claude/skills` when `~/.claude` exists) and picks what to do from `<path>` and `--remote`:

   | `<path>` | Without `--remote` | With `--remote <url>` |
   |---|---|---|
   | New or empty | Scaffolds `index.md`, `README.md`, `AGENTS.md`, and `podarcis.yaml` | Clones `<url>`; an empty remote gets the same scaffold |
   | Existing | Keeps existing files as they are | Same, and adds `<url>` as `origin` |

   - **Git:** `wiki setup` runs `git init` on writable wikis unless `<path>` is already inside a Git repo (nested wikis reuse the enclosing repo, and `--remote` refuses to alter its remote). After scaffolding a new wiki or empty remote, commit the initial scaffold files so the working tree starts clean; never push automatically (ask if a remote was connected).
   - **`--remote`:** Never pushes, is a no-op when `origin` already matches `<url>`, and can be re-run later (`wiki setup <name> <path> --remote <url>`) to connect an already registered wiki.
   - **`--read-only`:** The agent only pulls and reads the wiki; a new read-only wiki requires `--remote`.
   - **Re-running `wiki setup`** with the same name and path refreshes its skill and link and keeps its description and read-only flag. It never moves or renames a registration.

## Managing registered wikis

```bash
uv run scripts/podarcis.py wiki list                     # names, paths, descriptions; flags stale skills and old config to migrate
uv run scripts/podarcis.py wiki set <name> [--path <new-path>] [--description "<topics>"] [--read-only | --no-read-only]
uv run scripts/podarcis.py wiki rename <old> <new>
uv run scripts/podarcis.py wiki remove <name>            # unregisters; the wiki's files are kept
```

`wiki set` changes only what it is given. `wiki list` prints the refresh command when a skill is stale (it points at another Podarcis install, or Claude Code cannot see it), and the commands that migrate wikis from a `wikis:` key in a `config.yaml` written before 0.7.0.

## Optional follow-ups

- **Nightly maintenance:** If the wiki has a remote and saved sources in `AGENTS.md`, mention once that an agent can synthesize and garden it unattended every night ([nightly maintenance](nightly.md)). Do not repeat the offer if declined.
- **Obsidian:** Mention enabling **Web viewer** (*Settings → Core plugins → Web viewer → Open external links in Web viewer*) so external citations open inside Obsidian.
- **Agent configuration:** Ask before editing any global or project agent or MCP configuration file.

## Configuration

User defaults live in `~/.config/podarcis/config.yaml` (override with `PODARCIS_CONFIG`). `<wiki-path>/podarcis.yaml` overrides them per wiki and accepts only the keys below (no custom keys such as `sources:`). Setting a key in `podarcis.yaml` replaces the user value wholesale, lists included, so copy any user entries you want to keep. Edit the user config for all wikis, and `podarcis.yaml` (committed with the wiki) for one wiki or a team policy:

- `max_lines` (300), `max_sections` (6), `max_pages_per_dir` (10), `max_list_item_words` (40): structural warning thresholds for `check`.
- `subagents` (`coldread: true`, `factcheck: true`): which reviewer subagents `review` asks for. The cold read covers the new text on every edited page; the fact check covers any page with new claims or new uncited sentences. Set either to `false` (for example when the agent runs on a weak model, where reviews cost much and catch little); `review` then lists the affected pages as unreviewed. Merged key by key, so a wiki's `podarcis.yaml` can override one switch.
- `search_mode`: `none`, `academic`, or `open` (default). Because `check` cannot observe web searches, teams that need enforcement also set `allowed_sources`.
- `allowed_sources`: allowlist of citation domains (`git.example.com`), URL prefixes (`git.example.com/team/docs`), or regexes (`re:...` / `^...`).
- `types`: allowed frontmatter `type` values (exact match).
- `ignore_warnings` / `error_on_warnings`: YAML lists of warning codes to suppress or promote to errors (also supported per page in frontmatter, additive to wiki settings).

User-config-only keys (keep them out of `podarcis.yaml`, which is committed): `openalex_api_key` (fallback when `OPENALEX_API_KEY` is unset; never print or repeat it), and `check_updates` (`true` by default; disable with `false` or `PODARCIS_NO_UPDATE_CHECK=1`).
