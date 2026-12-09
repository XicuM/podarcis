# Setup recipe

Install Podarcis globally (if needed) and create, clone, or register a vault in one command.

**Prerequisites:** `uv` and `git` must be installed (ask the user to install `uv` if missing; fall back to `git clone` in Step 0 if `npx` is unavailable).

## Protocol

0. **Install the skill globally (skip if already installed):**
   - Check whether Podarcis is already installed in your agent's skills directory. If not, install it:
     ```bash
     npx skills add XicuM/podarcis -g
     ```
     (Or `git clone https://github.com/XicuM/podarcis.git` into your agent's skills directory.)
   - Commands below use `scripts/...` paths relative to that installed skill directory.

1. **Ask at most one question (skip if the user already gave a path or URL):**
   - *"Where should your vault live? Share a path (new or existing folder) or a Git URL to clone."*
   - Do not ask for a slug or description unless the user wants custom ones—`podarcis.py setup` infers defaults from the folder name.

2. **Run one setup command:**
   ```bash
   uv run scripts/podarcis.py setup <path> [--clone <url>] [--name <slug>] [--description "<desc>"] [--read-only]
   ```
   `setup` auto-detects the mode:
   - **`--clone <url>`:** Clones into `<path>` and registers it.
   - **Existing non-empty `<path>`:** Registers it in `~/.config/podarcis/vaults.yaml` without touching existing files.
   - **New or empty `<path>`:** Creates `index.md` and `.gitignore` (`files/`), and registers it.
   - **Git:** Every writable vault must be versioned, so `setup` runs `git init` unless `<path>` is already inside a Git work tree (a vault nested in a larger repo uses that repo).
   - **`--read-only`:** Marks the vault as `read_only: true` in `~/.config/podarcis/vaults.yaml` so the agent only pulls and reads it.

3. **Verify:**
   - **Registration:** Run `uv run scripts/podarcis.py vaults` and confirm the new `<name>` appears.
   - **New vault:** Run `uv run scripts/podarcis.py check <name> --summary` (must exit 0 / show `OK`).
   - **Existing/cloned vault:** `setup` output is enough; optionally run `check <name> --summary` to report current health without blocking setup.

## Optional follow-ups

- **Per-vault config (`podarcis.yaml` / `AGENTS.md`):** `<vault>/podarcis.yaml` only accepts eight keys overriding `~/.config/podarcis/config.yaml`: `max_lines`, `max_sections`, `max_pages_per_dir`, `max_paragraph_words`, `max_list_item_words`, `search_mode` (`none` | `academic` | `open`), `allowed_sources`, and `ignore_warnings` (a YAML list of warning codes to suppress per vault, never affecting errors; never add custom keys like `sources:`). When `allowed_sources` is non-empty, it acts as a strict allowlist accepting domains (e.g., `doi.org`, `git.example.com`), URL prefixes (e.g., `https://git.example.com/team/docs` or `git.example.com/team/docs`), or regexes (`re:...` / `^...`). Keep instructions for team-specific CLIs or MCPs in the vault's `AGENTS.md` or `README.md`.
- **Obsidian:** Mention enabling **Web viewer** (*Settings → Core plugins → Web viewer → Open external links in Web viewer*) so DOI, Drive, and GitLab citations open inside Obsidian.

## Watch out

- **Never overwrite existing files:** `setup` leaves existing folders untouched.
- **Never touch global or project agent configs silently:** Ask before editing global or project agent/MCP configuration files.
- **Never expose secrets:** Never read, print, or commit `.env` files, API tokens, or credentials.
- **Do not run `git push` during setup** unless the user explicitly asks to push.
