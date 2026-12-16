---
name: podarcis
description: Build, query, and maintain personal or team Markdown wikis and knowledge bases (Open Knowledge Format / Podarcis) with cited synthesis and deterministic validation. Use whenever the user asks to look up or answer from their wiki/vault/knowledge base, add or synthesize papers, PDFs, slides, or internal docs (Drive, GitLab, OpenAlex) into wiki pages, check/lint/validate/clean up/garden a wiki, or create, clone, register, or configure a wiki (including search_mode and allowed_sources). Not for ordinary code repo READMEs or project docs outside a wiki.
license: Apache-2.0
compatibility: Requires uv and git (uv provides Python 3.11+).
---

# Podarcis

Podarcis is a portable skill for building and maintaining **Open Knowledge Format (OKF)** Markdown wikis across any number of personal or team wikis. Sources are ingested ephemerally (via MCP or a temporary directory), synthesized into single-concept wiki pages with canonical URL citations, and verified with a deterministic CLI (`podarcis.py check`).

**Prerequisites.** Run every script with `uv run`, never with `pip install`ed dependencies. If `uv` or `git` is missing, or the first `uv run` of a script cannot download its dependencies, stop and tell the user what it needs ([setup](references/setup.md) has the details).

In commands below, `scripts/...` paths are relative to the directory containing this `SKILL.md`, `<wiki-path>` is the wiki's filesystem path, and `<wiki>` is either a registered wiki name or `<wiki-path>`.

## Wikis and setup

Wikis can live anywhere on disk and are mapped by name under `wikis:` in `~/.config/podarcis/config.yaml` (override with `PODARCIS_CONFIG`). List or set up wikis in one command (see [the setup recipe](references/setup.md)):

```bash
uv run scripts/podarcis.py wikis
uv run scripts/podarcis.py setup <path> [--remote <url>] [--read-only]
```

**Configuration.** The user config holds defaults for all wikis, and `<wiki-path>/podarcis.yaml` overrides them per wiki. Read [Configuration](references/setup.md#configuration) before changing either. Two keys govern how you search on every task:

- `search_mode`: `none` (no web search or `openalex_cli.py`), `academic` (`openalex_cli.py` only, no general web search), or `open` (default: web search + `openalex_cli.py`).
- `allowed_sources`: when non-empty, a strict allowlist of citation domains, URL prefixes, or regexes; cite only matching URLs.

Keep `openalex_api_key` in the user config, since `podarcis.yaml` is committed, and never print or repeat it.

## Workflow

These steps are the default order; skip the ones that do not apply. If a step cannot be done, stop and tell the user what blocks it instead of working around it.

- **Lookup:** a request for what the wiki says about something. It stops after step 2.
- **Research:** a request to investigate, research, or look into something, or a question that asks you to evaluate, compare, or decide, even about a codebase. Answer it from cited pages, never from memory. When the wiki lacks the evidence, run steps 3–6 to add it (within `search_mode`), then answer from the pages you wrote. On a read-only wiki, cite the sources you read in the answer itself, and say that nothing was added to the wiki.

1. **Open & sync:** Run `uv run scripts/podarcis.py open [-w "<wiki>"]`. Without `-w`, it detects the wiki you are in; pass `--no-sync` for read-only inspection. Outside a wiki, it opens the only registered wiki. When several are registered, it fails and lists them: pick the one whose description fits the topic, ask the user only when two fit equally, and re-run with `-w`. When none is registered, set one up first (see Wikis and setup). `open` syncs the wiki and prints its state, its `AGENTS.md`, and its pages; when `AGENTS.md` is long, it prints only the path, so read the file directly. Follow the `next:` lines `open` prints.
2. **Map existing knowledge:** `open` lists every page (path, type, title, description); above 100 pages it prints per-folder counts instead, so run `uv run scripts/podarcis.py index [-w "<wiki>"] [subpath]` (or `rg` inside `<wiki-path>`) for the folders you need before creating or editing any page. To answer a question, read the relevant pages and answer from them, linking each one you rely on; if the wiki does not cover a lookup, say so and offer to research and add it (within `search_mode`). End a lookup answer with the line that `uv run scripts/podarcis.py receipt [-w "<wiki>"] <pages you linked>` prints.
3. **Read sources selectively:** Respect `search_mode` and `allowed_sources`. Inspect abstracts, headings, and relevant sections only, and view (render) the figures your claims rest on; never cite material you did not read. See [the sources guide](references/sources.md) for search filters, Office/Drive sources, and figure rules. When there are many long sources, you may hand each one to a subagent that reads it and returns a compact cited digest (claims, locators, URLs, coverage tag, figures viewed, limitations); do the synthesis across sources yourself.
   ```bash
   uv run scripts/openalex_cli.py download-pdf <W-id|DOI>    # prints metadata, the pdf and text paths, and an outline
   uv run scripts/extract.py "<pdf>" --render 3,5 --out-dir "<tmp>"
   ```
4. **Integrate cleanly:** Before your first edit, read [references/writing.md](references/writing.md). Edit pages in `<wiki-path>` following it, and link every new page from its folder's `index.md` so nothing is orphaned. Move or rename pages and folders only with `podarcis.py mv`, which rewrites the links and index entries that plain `mv` or `git mv` would leave broken, then review what it reports, such as stub titles, entries filed at the end of an index, and emptied folders:
   ```bash
   uv run scripts/podarcis.py mv [-w "<wiki>"] <src>... <dst> [--section "<index heading>"]
   ```
5. **Verify:** Run `uv run scripts/podarcis.py check [-w "<wiki>"] --changed && uv run scripts/podarcis.py review [-w "<wiki>"]` in one shell call. If the working tree has uncommitted edits that are not yours, pass the pages you changed to both commands instead of `--changed`, so their warnings and reviews stay out. With `--changed`, `check` still fails on any error in the wiki, and `review` does not run until it passes, so fix every error it lists, including ones that predate your edit, and fix the warnings in passages you wrote. Leave a warning when fixing it would make the page worse and say why in your report; never suppress one without asking. Warnings that predate your edit belong to gardening: list them, don't fix them.
   - **Cold read and fact check:** A writer cannot spot the background knowledge they assume, or the places where they read a source the way they hoped it would read. `review` lists the cold reads and fact checks your new prose needs, each with the message for a fresh subagent, then the steps to run them and apply their results. After fixing your warnings, follow those steps. Never run the listed `coldread` or `factcheck` commands yourself: their output holds the reviewers' rubrics, which must stay out of the writer's context. If you cannot spawn subagents, skip the reads, list the pages `review` named as not reviewed in your report, and suggest running them in a fresh session.
6. **Commit and sync follow-up:**
   - **Commit:** Stage only the files you changed and commit in one shell call (`git -C "<wiki-path>" add <files> && git -C "<wiki-path>" commit -m ...`), even when unrelated uncommitted changes exist in the working tree. Keep the user's Git identity as the author, and end the message with these two trailer lines (skip the first if your harness already adds one; take the Podarcis version from the first line `open` prints):
     ```text
     Co-Authored-By: <model name and version> <vendor noreply email>
     Made-With: Podarcis <version>
     ```
   - **Push on request:** Push only when the user asks, or as `<wiki-path>/AGENTS.md` defines (such as a merge request). When pushing directly, run `git -C "<wiki-path>" pull --rebase --autostash` first if `open` showed exactly `remote: yes` (skip it on `remote: yes, not pushed yet`, which has nothing to pull), then `git -C "<wiki-path>" push -u origin HEAD`. Never force-push; stop and ask on conflicts.
   - **Receipt:** After committing (and pushing, if you did), end your final report with the line that `uv run scripts/podarcis.py receipt [-w "<wiki>"] <pages you changed>` prints. Leave out `index.md` and other reserved files, and pass no pages after only moves.

## Saved sources

When the user asks to save a recurring external source (such as a GitLab wiki/repo, Drive folder, or non-Podarcis wiki), record its URL, ephemeral fetch method, and target folder in `<wiki-path>/AGENTS.md`, and add its domain or URL prefix to `allowed_sources` if an allowlist is active.

## Garden workflow

When asked to **garden** a wiki (read [references/writing.md](references/writing.md) before the first edit):

1. **Survey:** Run `uv run scripts/podarcis.py check [-w "<wiki>"] --summary` for counts by code, then `check [-w "<wiki>"] <folder>` one folder at a time, so each re-run after fixes stays short (the full output of a large wiki can exceed 20,000 tokens). Run `index` only if `open` truncated the page list.
2. **Fix errors:** Fix every error `check` lists.
3. **Resolve warnings:** Follow each warning's message. If one is a deliberate exception, ask the user before suppressing it with page-level `ignore_warnings`. The less obvious fixes:
   - Split long or multi-concept pages following the Summary style rule in [writing.md](references/writing.md#wiki-style-wikipedia-rules).
   - Split a crowded folder with `podarcis.py mv <page>... <subfolder>/`, moving all of one subfolder's pages in one call. `mv` adds a stub entry for the new subfolder at the end of the parent `index.md`: retitle it and move it under the right heading.
   - Resolve `figure_missing_license` by stating the image's terms or replacing it with an original Mermaid redraw.
   - For `stale_after_expired`, re-check the upstream source before moving the date forward.
4. **Audit structure:** Check what the validator cannot see. Review the `index.md` tree and every page against the Summary style and "Rewrite and integrate" rules in [writing.md](references/writing.md#wiki-style-wikipedia-rules). Delete per-source dump pages, and reorganize drifted folders with `podarcis.py mv`. Then re-run `check`, cold-read and fact-check what `review` lists (the Workflow's Verify step), and commit as in its Commit step.
5. **Report paywalled papers:** List `abstract-only` citations so the user can decide which paywalled papers warrant supplying a local PDF.

On a wiki with many topic folders, read-only subagents can each audit one folder for the Audit structure step, or re-check `stale_after_expired` sources, in parallel. Parallel edits are safe only when each rewrite stays within its own pages; keep merges, renames, cross-links, `index.md` updates, `podarcis.py check`, and Git in the main agent.

To run gardening and synthesis unattended on a schedule, see [nightly maintenance](references/nightly.md).
