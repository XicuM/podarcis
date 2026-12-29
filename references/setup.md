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

1. **Ask at most one question** for anything the user has not already given: the local path for the wiki, an optional Git remote URL, and the topics the wiki covers. Agents in other projects find the wiki only by matching their task against these topics, so pass them as `--topics`, a short list such as `transformer architectures, attention, fine-tuning, evaluation` (`wiki add` saves them as `topics:` in the wiki's `podarcis.yaml` and builds the skill description from them). Skip `--topics` when the wiki's `podarcis.yaml` already has them, as a cloned team wiki usually does; a read-only wiki always takes them from there. Pick the wiki's `<name>` yourself: one or two words from the topic or folder (`tmu`, `ml-notes`), lowercase with hyphens, without the word "wiki" (the skill is already `wiki-<name>`). Ask only if the user has a preference (`wiki rename` changes it later).

2. **Run one setup command:**
   ```bash
   uv run scripts/podarcis.py wiki add <name> <path> [--topics "<topics>"] [--remote <url>] [--read-only]
   ```
   `wiki add` registers the wiki as the skill `~/.agents/skills/wiki-<name>/SKILL.md` (linked into `~/.claude/skills` when `~/.claude` exists) and picks what to do from `<path>` and `--remote`:

   | `<path>` | Without `--remote` | With `--remote <url>` |
   |---|---|---|
   | New or empty | Scaffolds `index.md`, `README.md`, `AGENTS.md`, `podarcis.yaml`, and `podarcis.lock` | Clones `<url>`; an empty remote gets the same scaffold |
   | Existing | Keeps existing files as they are | Same, and adds `<url>` as `origin` |

   - **Git:** `wiki add` runs `git init` on writable wikis unless `<path>` is already inside a Git repo (nested wikis reuse the enclosing repo, and `--remote` refuses to alter its remote). After scaffolding a new wiki or empty remote, commit the initial scaffold files so the working tree starts clean; never push automatically (ask if a remote was connected).
   - **`--remote`:** Never pushes, and keeps an `origin` that already matches `<url>`. To connect a remote to a wiki later, use `git -C <path> remote add origin <url>`.
   - **`--read-only`:** The agent only pulls and reads the wiki; a new read-only wiki requires `--remote`.
   - **Once only:** `wiki add` refuses a name or path that is already registered; change a registered wiki with `wiki set` or `wiki rename`.

## Managing registered wikis

```bash
uv run scripts/podarcis.py wiki list                     # names, paths, topics; flags stale skills
uv run scripts/podarcis.py wiki set <name> [--path <new-path>] [--topics "<topics>"] [--read-only | --no-read-only]
uv run scripts/podarcis.py wiki rename <old> <new>
uv run scripts/podarcis.py wiki remove <name>            # unregisters; the wiki's files are kept
```

`wiki set` changes only what it is given (`--topics` edits the wiki's `podarcis.yaml`: commit it; a read-only wiki's topics are its maintainers' to change); with no options it rewrites the skill. `open` also rewrites it whenever the topics in `podarcis.yaml` changed, for example after a pull. `wiki list` prints that refresh command when a skill is stale: written by another Podarcis install or an older description, or not visible to Claude Code.

## Optional follow-ups

- **Source policy:** On a newly scaffolded wiki, mention once that it defaults to `search_mode: open` (web + academic papers) and can be restricted in `podarcis.yaml` to `academic` (papers only, rejecting `abstract-only` and `retracted_paper` citations) or `none` / `allowed_sources` (internal or local sources only).
- **Scheduled maintenance:** If the wiki has a remote and saved sources in `AGENTS.md`, mention once that an agent can sync them and garden the wiki unattended on a schedule ([scheduled maintenance](maintenance.md)). Do not repeat the offer if declined.
- **Obsidian:** Mention enabling **Web viewer** (*Settings → Core plugins → Web viewer → Open external links in Web viewer*) so external citations open inside Obsidian.
- **Agent configuration:** Ask before editing any global or project agent or MCP configuration file.

## Configuration

User defaults live in `~/.config/podarcis/config.yaml` (override with `PODARCIS_CONFIG`). `<wiki-path>/podarcis.yaml` overrides them per wiki and accepts only the keys below (no custom keys such as `sources:`). Setting a key in `podarcis.yaml` replaces the user value wholesale, lists included, so copy any user entries you want to keep. Edit the user config for all wikis, and `podarcis.yaml` (committed with the wiki) for one wiki or a team policy:

- `max_words` (8000, readable prose as Wikipedia counts it), `max_sections` (6), `max_pages_per_dir` (10), `max_list_item_words` (40): structural warning thresholds for `check`.
- `subagents` (`coldread: true`, `factcheck: true`): which reviewer subagents `review` asks for. The cold read covers the new text on every edited page; the fact check covers any page with new claims or new uncited sentences. Reads that are off are not recorded in `podarcis.lock`, so switching one on later asks for it on all text it missed. Set either to `false` (for example when the agent runs on a weak model, where reviews cost much and catch little); `review` then lists the affected pages as unreviewed. Merged key by key, so a wiki's `podarcis.yaml` can override one switch.
- `search_mode`: `none`, `academic`, or `open` (default). Under `academic`, `check` rejects `abstract-only` and `retracted_paper` citations. Because `check` cannot observe web searches, teams that need enforcement also set `allowed_sources`.
- `allowed_sources`: allowlist of what footnotes may cite: domains (`git.example.com`), URL prefixes (`git.example.com/team/docs`), regexes (`re:...` / `^...`), and local folders relative to the wiki root (`path:../lab-wiki`; `path:.` for the wiki's own pages). URLs must match a domain, prefix, or regex; local links are restricted only once a `path:` entry is listed. Body links and a footnote's `[PDF](...)` link (a copy of the cited work) are never restricted.
- `topics`: what the wiki covers, as a string or list; becomes its skill description (set with `wiki add` or `wiki set --topics`). Only in `podarcis.yaml`.
- `types`: allowed frontmatter `type` values (exact match).
- `ignore_warnings` / `error_on_warnings`: YAML lists of warning codes to suppress or promote to errors (also supported per page in frontmatter, additive to wiki settings; e.g., `error_on_warnings: [preprint_citation]` for strict wikis, or `ignore_warnings: [preprint_citation]` where preprints are standard).

User-config-only keys (keep them out of `podarcis.yaml`, which is committed): `check_updates` (`true` by default; disable with `false` or `PODARCIS_NO_UPDATE_CHECK=1`) and `source_cache_mb` (size cap of the freely downloadable papers in the cache, `2048` by default).
