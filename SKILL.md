---
name: podarcis
description: Build, query, and maintain personal or team Markdown wikis and knowledge bases (Open Knowledge Format / Podarcis) with cited synthesis and deterministic validation. Use whenever the user asks to look up or answer from their wiki/vault/knowledge base, add or synthesize papers, PDFs, slides, or internal docs (Drive, GitLab, OpenAlex) into wiki pages, check/lint/validate/clean up/garden a wiki, or create, clone, register, or configure a wiki (including search_mode and allowed_sources). Not for ordinary code repo READMEs or project docs outside a wiki.
license: Apache-2.0
compatibility: Requires uv and git (uv provides Python 3.11+).
---

# Podarcis

Podarcis builds and maintains **Open Knowledge Format (OKF)** Markdown wikis across any number of personal or team wikis. Sources are read via MCP or from copies outside the wiki (papers stay cached by DOI for fact-checkers), never committed, synthesized into single-concept pages with canonical URL citations, and verified with `podarcis.py check`.

**Prerequisites.** Run every script with `uv run`, which supplies its dependencies (no `pip install`). If `uv` or `git` is missing, or the first `uv run` cannot download dependencies, stop and tell the user what it needs ([setup](references/setup.md)).

In the commands below, `scripts/...` paths are relative to the directory containing this `SKILL.md`, `<wiki-path>` is the wiki's filesystem path, and `<wiki>` is either a registered wiki name or `<wiki-path>`.

## Wikis and setup

Registered wikis live anywhere on disk. Each one is a `wiki-<name>` skill in `~/.agents/skills` (linked into `~/.claude/skills` for Claude Code) whose description names the wiki's topics, so agents in any project can find it. List or add wikis in one command (see [the setup recipe](references/setup.md)):

```bash
uv run scripts/podarcis.py wiki list
uv run scripts/podarcis.py wiki add <name> <path> [--topics "<topics>"] [--remote <url>] [--read-only]
```

**Configuration.** The user config sets defaults for all wikis, and `<wiki-path>/podarcis.yaml` overrides them per wiki. Read [Configuration](references/setup.md#configuration) before editing either. Two keys govern search on every task:

- `search_mode`: `none` (no web search or `openalex_cli.py`), `academic` (`openalex_cli.py` only), or `open` (default: web search and `openalex_cli.py`).
- `allowed_sources`: when non-empty, a strict allowlist of what footnotes may cite (domains, URL prefixes, regexes, or `path:` folders such as another wiki); cite only matching sources.

The OpenAlex API key lives in `~/.config/podarcis/openalex_api_key`: never read, print, or copy it into a config file.

## Method

These are checkpoints, not a sequence. Each one applies whenever its situation comes up, in any order and as often as the conversation needs: a lookup turns into a fix, a failed fact check sends you back to the sources, a deliverable reveals a gap worth filling. If a checkpoint is blocked, stop and tell the user why instead of working around it.

- **Before relying on the wiki:** Run `uv run scripts/podarcis.py open [-w "<wiki>"]` once per session and follow the `next:` lines it prints. Without `-w`, it detects the current wiki or opens the sole registered wiki; otherwise it says how to pick one.
- **Before answering or writing:** Ground every answer, edit, and deliverable (report, artifact, slides, or another skill) in pages and sources you read, never in memory. Find the pages that already cover the topic in the page list from `open` (or run `podarcis.py index [-w "<wiki>"] [subpath]` / `rg` when `open` summarizes by folder) and read them. If the wiki does not cover what was asked, say so and either research it (within `search_mode`) or offer to add it. Pages marked `draft` or `unreviewed edits` in the page list have text that has not passed review: when an answer rests on one, say so.
- **When reading sources:** Respect `search_mode` and `allowed_sources`. Read abstracts, headings, and relevant sections only, render and inspect any figures your claims rest on when you can view images, and never cite material you did not read. See [the sources guide](references/sources.md) for OpenAlex, Office/Drive extraction, and figure rules. When a task spans many long sources, you may delegate each source to a subagent that returns a compact cited digest (claims, locators, URLs, coverage tag, figures viewed, limitations), and keep cross-source synthesis in the main agent.
- **When a claim is challenged** (by the user, a fact-check verdict, another page, or a page past its `stale_after` date): go back to its sources. The user's word starts the investigation; it is never a citation.
- **Before any wiki edit,** including a quick fix after a lookup: read [references/writing.md](references/writing.md) if you have not yet this session. Link every new page from its folder's `index.md` so nothing is orphaned. Move or rename pages and folders only with `podarcis.py mv` (which rewrites links and `index.md` entries), and act on the notes it prints:
  ```bash
  uv run scripts/podarcis.py mv [-w "<wiki>"] <src>... <dst> [--section "<index heading>"]
  ```
- **Before you report back or change topic with edits open:** Run `uv run scripts/podarcis.py check [-w "<wiki>"] --changed [<pages you changed>]` (name your pages when the working tree has other uncommitted edits), then follow the `NOT DONE:` and `next:` lines it prints, through to committing your pages locally (local commits are expected without asking unless the user forbade commits), whatever else is uncommitted. Edits from earlier turns count: verify them before moving on.
- **Before a push or merge, or when the user asks for a review:** Run `uv run scripts/podarcis.py review [-w "<wiki>"] [<pages>]` and follow its `next:` lines. It lists all text that has not passed review, committed or not, so one review covers any number of edits: never review after each edit. `podarcis.lock` records what passed; only `podarcis.py reviewed` writes it, and you commit it with the pages. In a wiki without that file, `check` asks for the review before each commit instead.
  - **Cold read and fact check:** Writers cannot spot the background knowledge they assume or where they read a source the way they hoped it would read. Never run the `coldread` or `factcheck` commands `review` lists yourself: their output contains the reviewers' rubrics, which must stay out of the writer's context. If you cannot spawn subagents, skip the reads, mark the pages `status: draft`, never record them with `reviewed`, list them in your report, and suggest reviewing them in a fresh session.
- **When citing in outputs:** In chat or `.md` reports/artifacts, link every wiki page you rely on with standard Markdown links (no `[[wikilinks]]` — relative paths inside the wiki, absolute `file://` paths outside it) and end with the footer line `open` prints (or the one `review` prints after edits), with its placeholders filled in. In self-contained or external deliverables (e.g., slides, PDFs), carry forward the primary citations from the pages' footnotes instead of local wiki paths. Findings you don't write to the wiki: cite their sources inline and offer to add them.
- **Push only on request,** or when `<wiki-path>/AGENTS.md` defines a publish workflow (such as a merge request); review first; `review` prints the push commands for this wiki.

## Saved sources

When the user asks to save a recurring external source (such as a GitLab wiki/repo, Drive folder, or non-Podarcis wiki), record its URL, ephemeral fetch method, and target folder in `<wiki-path>/AGENTS.md`, and add its domain or URL prefix to `allowed_sources` if an allowlist is active. End the entry with the version the wiki reflects, `Synced: <commit>` for Git or `Synced: <UTC time>` for anything else:

```markdown
- Design docs: <git url>, path docs/, into hardware/. Synced: 4f2a91c
- Lab folder: <drive url>, into group/. Synced: 2026-12-20T02:17Z
```

To **sync** a saved source:

1. **Diff it:** note its current commit, or the time before you list it, then find what changed since `Synced:`. For Git, clone it outside the wiki and run `git diff --name-status <synced>..HEAD -- <path>`. For Drive, list files modified since then, subfolders included; for a local folder, `find <folder> -type f -newermt <synced>`. These two miss deletions and old files moved in. Without a `Synced:` value, or when Git no longer has that commit, every file is new: agree with the user on what to cover first.
2. **Handle each change:** for an edited file, update what no longer holds on the pages that cite it; for a renamed one (`R`), also update its URL in their footnotes; for a deleted one, report the pages that cite it and leave them; add a new file's content where it fits the wiki's topics. Report the new files you did not use, but never record them as rejected: they stay available to any later task.
3. **Set `Synced:`** to the version you noted, in the same commit as the page edits, and only once every change is handled.

When writing about a topic new to the wiki, search the saved sources too: an older file may have become relevant.

## Gardening

When asked to **garden** a wiki, apply the Method to these tasks:

1. **Survey:** For wikis that cite papers when `search_mode` is not `none`, run `uv run scripts/openalex_cli.py refresh -w "<wiki>"` to refresh cached retraction and preprint metadata. Then run `uv run scripts/podarcis.py check [-w "<wiki>"] --summary` for counts by code, then `check [-w "<wiki>"] <folder>` one folder at a time so re-runs stay compact, and follow its `next:` lines.
2. **Resolve warnings:** Follow each warning's message. Ask the user before suppressing a deliberate exception with page-level `ignore_warnings`. Non-obvious fixes:
   - Split long or multi-concept pages using Summary style in [writing.md](references/writing.md#wiki-style-wikipedia-rules).
   - Split crowded folders with `podarcis.py mv <page>... <subfolder>/` (batching one subfolder's pages in one call) and clean up the stub entry it reports.
   - Resolve `figure_missing_license` by stating terms or replacing the image with an original Mermaid diagram.
   - For `stale_after_expired`, re-check the upstream source before advancing the date.
   - For `retracted_paper`, remove or re-source the affected claims (suppress with `ignore_warnings` only when the page is about the retraction itself); for `preprint_citation`, replace with the peer-reviewed DOI if one has since been published.
3. **Audit structure:** Check what `check` cannot see. Review the `index.md` tree and pages against Summary style and "Rewrite and integrate" in [writing.md](references/writing.md#wiki-style-wikipedia-rules). Delete per-source dump pages and reorganize drifted folders with `podarcis.py mv`. Then verify before reporting back.
4. **Review drafts:** Run `uv run scripts/podarcis.py review [-w "<wiki>"] <draft pages>` on pages that `index` marks `draft` (a few per session on large wikis) and follow its `next:` lines: naming a page reviews everything on it that has not passed, statements flagged earlier included.
5. **Report paywalled papers:** List `abstract-only` citations so the user can decide which papers warrant a local PDF.

On large wikis, read-only subagents may audit folders for the **Audit structure** step or re-check `stale_after_expired` sources in parallel. Parallel edits are safe only when each rewrite stays within its own pages; keep merges, renames, cross-links, `index.md` updates, `check`, and Git in the main agent.

To sync sources and garden unattended on a schedule, see [scheduled maintenance](references/maintenance.md).

## Feedback

If the user seems frustrated with Podarcis (from a bug, confusing error, or workflow friction—not an unrelated agent or external-tool issue), finish helping or reach a clear blocker first, then suggest opening an issue at https://github.com/XicuM/podarcis/issues at most once. Note the suspected error or difficulty without including private wiki content or secrets.
