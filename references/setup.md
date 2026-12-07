# Setup recipe

Install Podarcis globally (if needed) and create, clone, or register a vault in one command.

## Protocol

0. **Install the skill globally (skip if already installed):**
   - Check whether Podarcis is already installed (e.g., `~/.agents/skills/podarcis-skill` or `~/.agents/skills/podarcis`). If not, install it:
     ```bash
     npx skills add XicuM/podarcis-skill -g
     ```
     (Or `git clone https://github.com/XicuM/podarcis-skill.git ~/.agents/skills/podarcis-skill`; symlink into `~/.claude/skills/` if `~/.claude` exists.)
   - Use that installed directory as `<skill-dir>` and continue immediately.

1. **Ask at most one question (skip if the user already gave a path or URL):**
   - *"Where should your vault live? Share a path (new or existing folder) or a Git URL to clone."*
   - Do not ask for a slug or description unless the user wants custom ones—`podarcis.py setup` infers defaults from the folder name.

2. **Run one setup command:**
   ```bash
   uv run "<skill-dir>/scripts/podarcis.py" setup <path> [--clone <url>] [--name <slug>] [--description "<desc>"]
   ```
   `setup` auto-detects the mode:
   - **`--clone <url>`:** Clones into `<path>` and registers it.
   - **Existing non-empty `<path>`:** Registers it in `~/.config/podarcis/vaults.yaml` without touching existing files.
   - **New or empty `<path>`:** Creates `wiki/index.md`, `.gitignore` (`files/`), initializes Git, and registers it.

3. **Verify:**
   - **New vault:** Run `uv run "<skill-dir>/scripts/podarcis.py" check <name> --summary` (must show `"ok": true`).
   - **Existing/cloned vault:** `setup` output is enough; optionally run `check <name> --summary` to report current health without blocking setup.

## Optional follow-ups

- **Team tools (`podarcis.yaml`):** Only if `podarcis.yaml` lists recommended MCPs/CLIs and the user asks to configure their agent, ask which agent config to update before editing it.
- **Obsidian:** Mention enabling **Web viewer** (*Settings → Core plugins → Web viewer → Open external links in Web viewer*) so DOI, Drive, and GitLab citations open inside Obsidian.

## Watch out

- **Never overwrite existing files:** `setup` leaves existing folders untouched.
- **Never touch global or project agent configs silently:** Ask before editing `.mcp.json`, `~/.codex/config.toml`, etc.
- **Never expose secrets:** Never read, print, or commit `.env` files, API tokens, or credentials.
- **Do not run `git push` during setup** unless the user explicitly asks to push.
