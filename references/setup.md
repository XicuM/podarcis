# Setup recipe

This recipe guides an agent through installing Podarcis globally (if needed) and setting up a new vault, cloning a team vault, or registering an existing folder. It uses explicit user prompts and finishes only when deterministic checks pass.

## What it sets up

1. The global `podarcis` skill (if not already installed on the machine).
2. A local entry in `~/.config/podarcis/vaults.yaml` (or `$PODARCIS_VAULTS`) mapping a short vault name to any directory on disk.
3. A single-repo vault at that directory containing `wiki/index.md` and a standalone `AGENTS.md` (plus optional `podarcis.yaml` and `.gitignore` for `files/`).
4. Optional agent-specific MCP/CLI wiring **only** if `podarcis.yaml` recommends tools and the user asks to configure their active agent.

## Protocol

0. **Install the skill globally (skip if already installed):**
   - Check if Podarcis is already installed in `~/.agents/skills/podarcis` (or the active agent's global skills directory).
   - If not, install it with `npx skills add XicuM/podarcis-skill -g`, or clone it directly:
     ```bash
     git clone https://github.com/XicuM/podarcis-skill.git ~/.agents/skills/podarcis
     ```
     If `~/.claude` exists and the user uses Claude Code, symlink `~/.claude/skills/podarcis` to `~/.agents/skills/podarcis`.
   - Set `$podarcis_skill` to that installed directory and continue immediately to Step 1.

1. **Gather requirements (ask only what is missing):**
   - **Vault name** (short slug, e.g. `science`, `team-x`) and a 1-line **description** (so agents in other projects know when to consult it).
   - **Local path** anywhere on disk (e.g. `~/Documents/science`, `~/work/team-x`). Never force a fixed parent directory.
   - **Mode:** New vault (optionally with a Git remote URL) or clone an existing Git URL.

2. **Initialize or clone the vault:**
   - **If cloning:** Run `git clone <url> <path>`.
   - **If creating new:** Create `<path>/wiki/`, write `<path>/wiki/index.md`, write `<path>/AGENTS.md` from [the vault contract](vault.md#minimal-standalone-agentsmd-template), and add `files/` to `<path>/.gitignore`. Initialize Git if not already a repo.
   - If the vault has no `podarcis.yaml` yet and the user wants to document recommended tools for teammates, create a declarative `podarcis.yaml` (e.g. `sources: [openalex, google-drive, gitlab]`, `recommended_mcp: [semantic-scholar]`).

3. **Register the vault locally:**
   - Create or update `~/.config/podarcis/vaults.yaml` (keeping existing entries):
     ```yaml
     science:
       path: ~/Documents/science
       description: Personal scientific study and protocol wiki
     ```

4. **Optional team tool wiring:**
   - If `podarcis.yaml` lists recommended MCP servers or CLIs (e.g., `semantic-scholar`, `overleaf-suggest`, GitLab `glab`, Google Drive MCP), show the list to the user and ask **which agent(s)** they want to configure before touching any agent config file.

5. **Optional Obsidian tip:**
   - If the user reads the wiki in Obsidian, mention enabling Obsidian's built-in **Web viewer** core plugin (*Settings → Core plugins → Web viewer → Open external links in Web viewer*) so DOI, Google Drive, and GitLab citations open in a split pane inside Obsidian with existing logins.

## Watch out

- **Never overwrite an existing `AGENTS.md`:** If `<path>/AGENTS.md` already exists, leave it untouched and report that it was kept.
- **Never touch global or project agent configs silently:** Ask the user before editing `.mcp.json`, `~/.codex/config.toml`, etc.
- **Never expose secrets:** Never read, print, or commit `.env` files, API tokens, or credentials.
- **Do not run `git push` during setup** unless the user explicitly asks to push the initial commit.

## Done when

1. The `podarcis` skill is installed globally and `$podarcis_skill/scripts/podarcis.py` is runnable.
2. `uv run "$podarcis_skill/scripts/podarcis.py" vaults` lists the new/cloned vault with `"exists": true` and `"has_wiki": true`.
3. `uv run "$podarcis_skill/scripts/podarcis.py" check <vault-name>` exits `0` with `"ok": true`.
