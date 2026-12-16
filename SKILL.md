---
name: podarcis
description: Build, query, and maintain personal or team Markdown wikis and knowledge bases (Open Knowledge Format / Podarcis) with cited synthesis and deterministic validation. Use whenever the user asks to look up or answer from their wiki/vault/knowledge base, add or synthesize papers, PDFs, slides, or internal docs (Drive, GitLab, OpenAlex) into wiki pages, check/lint/validate/clean up/garden a wiki, or create, clone, register, or configure a wiki (including search_mode and allowed_sources). Not for ordinary code repo READMEs or project docs outside a wiki.
license: Apache-2.0
compatibility: Requires uv and git (uv provides Python 3.11+).
metadata:
  version: "0.4.1"
---

# Podarcis

Podarcis is a portable skill for building and maintaining **Open Knowledge Format (OKF)** Markdown wikis across any number of personal or team wikis. Sources are ingested ephemerally (via MCP or a temporary directory), synthesized into single-concept wiki pages with canonical URL citations, and verified with a deterministic CLI (`podarcis.py check`).

**Prerequisites.** Run every script with `uv run`. If `uv` or `git` is missing, stop and ask the user to install it ([uv](https://docs.astral.sh/uv/getting-started/installation/), [git](https://git-scm.com/downloads)); never `pip install` the scripts' dependencies or run them without `uv`. The first `uv run` of each script downloads its dependencies: if that fails, tell the user it needs network access (or permission to leave your sandbox) instead of retrying.

In commands below, `scripts/...` paths are relative to the directory containing this `SKILL.md`, `<wiki-path>` is the wiki's filesystem path, and `<wiki>` is either a registered wiki name or `<wiki-path>`.

## Wikis and setup

Wikis can live anywhere on disk and are mapped by name under `wikis:` in `~/.config/podarcis/config.yaml` (override with `PODARCIS_CONFIG`). List or set up wikis in one command (see [the setup recipe](references/setup.md)):

```bash
uv run scripts/podarcis.py wikis
uv run scripts/podarcis.py setup <path> [--remote <url>] [--read-only]
```

**Configuration.** The user config holds defaults for all wikis, and `<wiki>/podarcis.yaml` overrides them per wiki. Read [Configuration](references/setup.md#configuration) before changing either. Two keys govern how you search on every task:

- `search_mode`: `none` (no web search or `openalex_cli.py`), `academic` (`openalex_cli.py` only, no general web search), or `open` (default: web search + `openalex_cli.py`).
- `allowed_sources`: when non-empty, a strict allowlist of citation domains, URL prefixes, or regexes; cite only matching URLs.

Never write `wikis`, `openalex_api_key` or `check_updates` to `podarcis.yaml` (it is committed; `check` refuses them), and never print or repeat `openalex_api_key`.

## Workflow

These steps are the default order; skip the ones that do not apply. A lookup (what the wiki says about something) stops after step 2. A request to investigate, research, or look into something, or a question that asks you to evaluate, compare, or decide, even about a codebase, is research: answer it from cited pages, never from memory, so when the wiki lacks the evidence, run steps 3–6 to add it (within `search_mode`) and answer from the pages you wrote. If a step cannot be done, stop and tell the user what blocks it instead of working around it.

1. **Open & sync:** Run `uv run scripts/podarcis.py open [-w "<wiki>"]` (omitting `-w` auto-detects the wiki; pass `--no-sync` for pure read-only inspection). Outside a wiki it lists the registered wikis: pick the one whose description fits the topic, and ask only when two fit equally. It syncs the wiki and prints its state, its `AGENTS.md` (read the file separately only if `open` reports it truncated), and its pages. Follow the `next:` lines `open` prints.
2. **Map existing knowledge:** `open` lists every page (path, type, title, description); above 100 pages it prints per-folder counts instead, so run `uv run scripts/podarcis.py index [-w "<wiki>"] [subpath]` (or `rg` inside `<wiki-path>`) for the folders you need before creating or editing any page. For broad queries spanning many folders or multiple wikis, delegate read-only exploration to subagents when available. To answer a question, read the relevant pages and answer from them, linking each one you rely on; if the wiki does not cover a lookup, say so and offer to research and add it (within `search_mode`). End the answer with `🦎 Podarcis <version> · answered from <n> wiki pages`, taking the version from the first line `open` prints.
3. **Read sources selectively:** Respect `search_mode` and `allowed_sources`. Inspect abstracts, headings, and relevant sections only, and view (render) the figures your claims rest on; never cite material you did not read. See [the sources guide](references/sources.md) for search filters, Office/Drive sources, and figure rules. Read selectively in the main agent using parallel tool calls by default; delegate per-source fetching, extraction, title/DOI verification, and selective reading to subagents (when available) only when raw source volume would bloat the main context, returning compact cited digests (claims, locators, URLs, coverage tag, figures viewed, limitations) while keeping cross-source synthesis in the main agent.
   ```bash
   uv run scripts/openalex_cli.py download-pdf <W-id|DOI>    # prints metadata, the pdf and text paths, and an outline
   uv run scripts/extract.py "<pdf>" --render 3,5 --out-dir "<tmp>"
   ```
4. **Integrate cleanly:** Before your first edit, read [references/writing.md](references/writing.md). Edit pages in `<wiki-path>` following it, and link every new page from its folder's `index.md` so nothing is orphaned. Move or rename pages and folders only with `podarcis.py mv` (never plain `mv`/`git mv`), then review what it reports, such as stub titles, entries filed at the end of an index, and emptied folders:
   ```bash
   uv run scripts/podarcis.py mv [-w <wiki>] <src>... <dst> [--section "<index heading>"]
   ```
5. **Verify:** Run `uv run scripts/podarcis.py check [-w "<wiki>"] --changed && uv run scripts/podarcis.py review [-w "<wiki>"]` in one shell call, fix every error, and fix the warnings in passages you wrote. Leave a warning when fixing it would make the page worse and say why in your report; never suppress one without asking. Warnings that predate your edit belong to gardening: list them, don't fix them.
   - **Cold read and fact check:** You cannot see the knowledge you assume, nor where you read a source the way you wanted to. `review` lists the cold reads and fact checks your new prose needs, each with the message for a fresh subagent, then the steps to run them and apply their results. After fixing your warnings, follow those steps. Never run the listed `coldread` or `factcheck` commands yourself, and never read `references/cold_read.md` or `references/fact_check.md`: they hold the reviewers' rubrics, which must stay out of the writer's context.
6. **Commit and sync follow-up:**
   - **Commit:** Stage only the files you changed and commit in one shell call (`git -C "<wiki-path>" add <files> && git -C "<wiki-path>" commit -m ...`), even when unrelated uncommitted changes exist in the working tree. Keep the user's Git identity as the author, and end the message with these two trailer lines (skip the first if your harness already adds one; take the Podarcis version from the first line `open` prints):
     ```text
     Co-Authored-By: <model name and version> <vendor noreply email>
     Made-With: Podarcis <version>
     ```
   - **Ask before pushing (default):** Never push automatically unless `<wiki-path>/AGENTS.md` defines a publish workflow (for example, pushing a branch and opening a pull/merge request; enforce MR-only workflows on the Git host with a protected `main`, not just in `AGENTS.md`). Otherwise, finish by asking whether to push.
   - **Push on request:** When pushing directly, run `git -C "<wiki-path>" pull --rebase --autostash` first if `open` showed `remote: yes`, then `git -C "<wiki-path>" push -u origin HEAD`. Never force-push; stop and ask on conflicts.
   - **Leftovers:** Mention any other uncommitted or untracked files in the repo that may need to be committed.
   - **Receipt:** End your final report with the `receipt:` line from your last `review` run, without the `receipt:` prefix.

## Saved sources

When the user asks to save a recurring external source (such as a GitLab wiki/repo, Drive folder, or non-Podarcis wiki), record its URL, ephemeral fetch method, and target folder in `<wiki>/AGENTS.md`, and add its domain or URL prefix to `allowed_sources` if an allowlist is active.

## Garden workflow

When asked to **garden** a wiki (read [references/writing.md](references/writing.md) before the first edit):

1. Run `uv run scripts/podarcis.py check [-w "<wiki>"] --summary` for counts by code, then `check [-w "<wiki>"] <folder>` one folder at a time, so each re-run after fixes stays short (the full output of a large wiki can exceed 20,000 tokens). Run `index` only if `open` truncated the page list.
2. Fix all errors.
3. Resolve every warning, not just errors, following each message; if one is a deliberate exception, ask the user before suppressing it with page-level `ignore_warnings`. Non-obvious fixes: split long or multi-concept pages using Summary style; split crowded folders with `podarcis.py mv <page>... <subfolder>/ --section "<group>"` (batching multiple pages in one call); for `prose_list_item`, shorten the item or move its reasoning into prose but keep the list; resolve `figure_missing_license` by stating terms or replacing the image with an original mermaid redraw; for `stale_after_expired`, re-check the upstream source before bumping the date.
4. Audit what the validator cannot see: review the `index.md` tree and pages against Summary style and Rewrite and integrate across the whole wiki, delete per-source dump pages, and reorganize drifted folders with `podarcis.py mv`; then re-run `check` and cold-read and fact-check what `review` lists (Workflow step 5).
5. Report `abstract-only` citations so the user can decide which paywalled papers warrant supplying a local PDF.

On large wikis (when subagents are available), fan out read-only subagents per top-level topic folder for step 4's semantic audit and in parallel to re-check `stale_after_expired` upstream sources; parallelize edits only across strictly disjoint local rewrites, keeping merges, renames, cross-linking, `index.md` updates, `podarcis.py check`, and Git in the main agent.

To run gardening and synthesis unattended on a schedule, see [nightly maintenance](references/nightly.md).
