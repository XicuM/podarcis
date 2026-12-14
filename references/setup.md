# Setup recipe

Install Podarcis globally (if needed) and create, clone, or register a wiki in one command.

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
   | New or empty | Creates `index.md`, `AGENTS.md`, `.gitignore` (`files/`), and a `podarcis.yaml` marker | Clones `<url>`; an empty remote gets the same scaffold |
   | Existing | Leaves its files as they are | Same, and adds `<url>` as `origin` |

   - **Git:** Every writable wiki is versioned, so `setup` runs `git init` unless `<path>` is already inside a Git work tree. A wiki nested in a larger repo uses that repo, and `--remote` refuses it rather than change that repo's remote. When `setup` scaffolds a new wiki (or an empty remote), commit the initial scaffold files (`index.md`, `AGENTS.md`, `.gitignore`, `podarcis.yaml`) so the working tree starts clean; never push automatically (ask if a remote was connected).
   - **`--remote`** never pushes. It is a no-op when `origin` already has that URL and refuses a different one. Re-run `setup <path> --remote <url>` to connect an already registered wiki later.
   - **`--read-only`:** The agent only pulls and reads the wiki. A new read-only wiki needs `--remote`, since it could never get content otherwise.

## Optional follow-ups

- **Nightly maintenance:** If the wiki has a remote and saved sources in `AGENTS.md`, mention once that an agent can synthesize and garden it unattended every night ([nightly maintenance](nightly.md)). Do not repeat the offer if declined.
- **Obsidian:** Mention enabling **Web viewer** (*Settings → Core plugins → Web viewer → Open external links in Web viewer*) so DOI, Drive, and GitLab citations open inside Obsidian.

## Watch out

- **Never touch global or project agent configs silently:** Ask before editing global or project agent/MCP configuration files.
