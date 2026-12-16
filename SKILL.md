---
name: podarcis
description: Build, query, and maintain personal or team Markdown wikis and knowledge bases (Open Knowledge Format / Podarcis) with cited synthesis and deterministic validation. Use whenever the user asks to look up or answer from their wiki/vault/knowledge base, add or synthesize papers, PDFs, slides, or internal docs (Drive, GitLab, OpenAlex) into wiki pages, check/lint/validate/clean up/garden a wiki, or create, clone, register, or configure a wiki (including search_mode and allowed_sources). Not for ordinary code repo READMEs or project docs outside a wiki.
license: Apache-2.0
compatibility: Requires uv and git (uv provides Python 3.11+).
---

# Podarcis

Podarcis builds and maintains **Open Knowledge Format (OKF)** Markdown wikis across any number of personal or team wikis. Sources are read ephemerally (via MCP or a temporary directory), synthesized into single-concept pages with canonical URL citations, and verified with `podarcis.py check`.

**Prerequisites.** Run every script with `uv run`, which supplies its dependencies (no `pip install`). If `uv` or `git` is missing, or the first `uv run` cannot download dependencies, stop and tell the user what it needs ([setup](references/setup.md)).

In the commands below, `scripts/...` paths are relative to the directory containing this `SKILL.md`, `<wiki-path>` is the wiki's filesystem path, and `<wiki>` is either a registered wiki name or `<wiki-path>`.

## Wikis and setup

Registered wikis live anywhere on disk and are mapped under `wikis:` in `~/.config/podarcis/config.yaml` (override with `PODARCIS_CONFIG`). List or set up wikis in one command (see [the setup recipe](references/setup.md)):

```bash
uv run scripts/podarcis.py wikis
uv run scripts/podarcis.py setup <path> [--remote <url>] [--read-only]
```

**Configuration.** The user config sets defaults for all wikis, and `<wiki-path>/podarcis.yaml` overrides them per wiki. Read [Configuration](references/setup.md#configuration) before editing either. Two keys govern search on every task:

- `search_mode`: `none` (no web search or `openalex_cli.py`), `academic` (`openalex_cli.py` only), or `open` (default: web search and `openalex_cli.py`).
- `allowed_sources`: when non-empty, a strict allowlist of citation domains, URL prefixes, or regexes; cite only matching URLs.

Keep `openalex_api_key` in the user config (never in the committed `podarcis.yaml`), and never print or repeat it.

## Workflow

Follow these steps in order, skipping any that do not apply. If a step is blocked, stop and tell the user why instead of working around it.

- **Lookup:** a request for what the wiki says about something. Stop after **Map existing knowledge**.
- **Research:** a request to investigate, evaluate, compare, or decide on a topic in the wiki's scope. Answer from cited wiki pages, not from memory. When the wiki lacks the evidence, continue from the **Read sources selectively** step through the **Commit** step (within `search_mode`) so the wiki grows, and answer from the pages you wrote. When the findings are too narrow or one-off to earn a page, answer with the sources you read cited inline, and offer to add them. On a read-only wiki, cite sources inline and note that nothing was added.

1. **Open & sync:** Run `uv run scripts/podarcis.py open [-w "<wiki>"]` (pass `--no-sync` for read-only inspection). Without `-w`, it detects the current wiki or opens the sole registered wiki. When several wikis are registered, it lists them: pick the one whose description fits the topic, ask only when two fit equally, and re-run with `-w`. When none is registered, set one up first. Follow the `next:` lines `open` prints.
2. **Map existing knowledge:** Before creating or editing pages, check the page list from `open` (or run `podarcis.py index [-w "<wiki>"] [subpath]` / `rg` when `open` summarizes by folder). To answer a question, read the relevant pages and link every page you rely on. If the wiki does not cover a lookup, say so and offer to research and add it (within `search_mode`). End a lookup answer with the line printed by `uv run scripts/podarcis.py receipt [-w "<wiki>"] <pages you linked>`.
3. **Read sources selectively:** Respect `search_mode` and `allowed_sources`. Read abstracts, headings, and relevant sections only, render and inspect any figures your claims rest on, and never cite material you did not read. See [the sources guide](references/sources.md) for OpenAlex, Office/Drive extraction, and figure rules. When a task spans many long sources, you may delegate each source to a subagent that returns a compact cited digest (claims, locators, URLs, coverage tag, figures viewed, limitations), and keep cross-source synthesis in the main agent.
4. **Integrate cleanly:** Before your first edit, read [references/writing.md](references/writing.md). Link every new page from its folder's `index.md` so nothing is orphaned. Move or rename pages and folders only with `podarcis.py mv` (which rewrites links and `index.md` entries), and act on the notes it prints:
   ```bash
   uv run scripts/podarcis.py mv [-w "<wiki>"] <src>... <dst> [--section "<index heading>"]
   ```
5. **Verify:** Run `uv run scripts/podarcis.py check [-w "<wiki>"] --changed && uv run scripts/podarcis.py review [-w "<wiki>"]`. If the working tree has unrelated uncommitted edits, pass the pages you changed to both commands instead of `--changed`. Fix every error `check` reports, including pre-existing ones (errors stay wiki-wide even with `--changed`, since any error fails CI), and every warning in passages you wrote. Leave a warning only when fixing it would make the page worse, explain why in your report, and ask before suppressing one. Pre-existing warnings belong to gardening: list them, don't fix them.
   - **Cold read and fact check:** Writers cannot spot the background knowledge they assume or where they read a source the way they hoped it would read. After fixing warnings, follow the steps `review` prints. Never run the listed `coldread` or `factcheck` commands yourself: their output contains the reviewers' rubrics, which must stay out of the writer's context. If you cannot spawn subagents, skip the reads, list the unreviewed pages in your report, and suggest running them in a fresh session.
6. **Commit and sync follow-up:**
   - **Commit:** Stage only the files you changed and commit them (`git -C "<wiki-path>" add <files> && git -C "<wiki-path>" commit -m ...`), even when unrelated uncommitted changes exist. Keep the user's Git identity as the author, and end the commit message with these two trailers (skip the first if your harness already adds one; take `<version>` from the first line `open` prints):
     ```text
     Co-Authored-By: <model name and version> <vendor noreply email>
     Made-With: Podarcis <version>
     ```
   - **Push on request:** Push only when the user asks, or when `<wiki-path>/AGENTS.md` defines a publish workflow (such as a merge request). Before a direct push, run `git -C "<wiki-path>" pull --rebase --autostash` if `open` showed `remote: yes` (skip it on `remote: yes, not pushed yet`), then `git -C "<wiki-path>" push -u origin HEAD`. Never force-push; stop and ask on conflicts.
   - **Receipt:** After committing (and pushing, if you did), end your final report with the line printed by `uv run scripts/podarcis.py receipt [-w "<wiki>"] <pages you changed>`. Pass no pages after move-only changes.

## Saved sources

When the user asks to save a recurring external source (such as a GitLab wiki/repo, Drive folder, or non-Podarcis wiki), record its URL, ephemeral fetch method, and target folder in `<wiki-path>/AGENTS.md`, and add its domain or URL prefix to `allowed_sources` if an allowlist is active.

## Garden workflow

When asked to **garden** a wiki (read [references/writing.md](references/writing.md) before the first edit):

1. **Survey:** Run `uv run scripts/podarcis.py check [-w "<wiki>"] --summary` for counts by code, then `check [-w "<wiki>"] <folder>` one folder at a time so re-runs stay compact.
2. **Fix errors:** Resolve every error `check` lists.
3. **Resolve warnings:** Follow each warning's message. Ask the user before suppressing a deliberate exception with page-level `ignore_warnings`. Non-obvious fixes:
   - Split long or multi-concept pages using Summary style in [writing.md](references/writing.md#wiki-style-wikipedia-rules).
   - Split crowded folders with `podarcis.py mv <page>... <subfolder>/` (batching one subfolder's pages in one call) and clean up the stub entry it reports.
   - Resolve `figure_missing_license` by stating terms or replacing the image with an original Mermaid diagram.
   - For `stale_after_expired`, re-check the upstream source before advancing the date.
4. **Audit structure:** Check what `check` cannot see. Review the `index.md` tree and pages against Summary style and "Rewrite and integrate" in [writing.md](references/writing.md#wiki-style-wikipedia-rules). Delete per-source dump pages and reorganize drifted folders with `podarcis.py mv`. Then run the Workflow's **Verify** and **Commit** steps.
5. **Report paywalled papers:** List `abstract-only` citations so the user can decide which papers warrant a local PDF.

On large wikis, read-only subagents may audit folders for the **Audit structure** step or re-check `stale_after_expired` sources in parallel. Parallel edits are safe only when each rewrite stays within its own pages; keep merges, renames, cross-links, `index.md` updates, `check`, and Git in the main agent.

To run gardening and synthesis unattended on a schedule, see [nightly maintenance](references/nightly.md).
