---
name: podarcis-skill
description: Maintain OKF Markdown knowledge wikis across personal and team vaults using ephemeral source ingestion, Wikipedia-style editorial rules, and deterministic validation. Use when reading, updating, or gardening a Podarcis wiki vault, or setting up a new or cloned vault.
license: Apache-2.0
metadata:
  version: 0.1.0
---

# Podarcis

Podarcis is a portable skill for building and maintaining **Open Knowledge Format (OKF)** Markdown wikis across any number of local or team vaults. Sources are ingested ephemerally (via MCP or `/tmp`), synthesized into single-concept wiki pages with canonical URL citations, and verified with a deterministic CLI (`podarcis.py check`).

Requires `uv`, Python 3.11+, and `git` for remote vaults. Keep each script's adjacent `.lock` file beside it.

## Vaults and setup

Vaults can live anywhere on disk and are mapped by name in `~/.config/podarcis/vaults.yaml` (override with `PODARCIS_VAULTS`). List configured vaults at any time:

```bash
uv run "$podarcis_skill/scripts/podarcis.py" vaults
```

To create a new vault, clone a team vault, or register an existing folder, follow [the setup recipe](references/setup.md).

## Daily workflow

When working in or referencing a vault:

1. **Sync (if a Git repo with a remote):** Run `git -C "$vault" status --porcelain`. Never touch uncommitted user changes; ask before pulling if dirty. Otherwise run `git -C "$vault" pull --rebase`.
2. **Map existing knowledge:** Run `uv run "$podarcis_skill/scripts/podarcis.py" index "$vault" --text` (or `rg` inside `wiki/`) before creating or editing any page.
3. **Read sources selectively:** Inspect abstracts, headings, and relevant sections only; never cite material you did not read. See [the sources guide](references/sources.md).
4. **Integrate cleanly:** Edit `wiki/` following the OKF and Wikipedia rules below and [the vault contract](references/vault.md).
5. **Verify:** Run `uv run "$podarcis_skill/scripts/podarcis.py" check "$vault"` and fix all reported errors before finishing.
6. **Commit and push (if Git):** Stage only the files you changed, commit with a concise message, `git pull --rebase`, and `git push`.

## Sources (ephemeral by default)

Read papers and team docs (Google Drive, GitLab, Semantic Scholar, OpenAlex) via MCP or a temporary directory, synthesize into `wiki/`, and discard the temporary download. Cite canonical URLs directly in Markdown footnotes with a locator and coverage tag (`full-text`, `abstract-only`, or `accessed YYYY-MM-DD`). Use an untracked (`files/` in `.gitignore`) local folder only for paywalled or unhosted files you need to re-verify later. Full commands and selective-reading steps live in [the sources guide](references/sources.md).

## Wiki style (OKF + Wikipedia rules)

Every non-reserved `.md` file in `wiki/` follows OKF (`type`, `title`, `description` in YAML frontmatter; footnotes as the single source of truth for citations—no YAML `sources:`). Maintain long-term coherence with four rules:

- **Lead as scope contract (`WP:LEAD`):** The opening paragraph before the first `##` heading defines the single concept and summarizes the whole page. If new material doesn't fit that lead, it belongs on a different page.
- **Summary style (`WP:SUMMARY`):** When a section grows large enough to stand on its own, spin it out into its own page and leave a 2–3 sentence summary plus a relative link.
- **No unflagged synthesis (`WP:SYNTH`):** Never combine claims from separate sources to imply a conclusion neither source states. If you record a hypothesis or inference, mark it explicitly as an inference, not a cited fact.
- **Integrate, don't append (`WP:COATRACK`, `WP:UNDUE`):** Each fact has one home. Rewrite or delete superseded claims (Git keeps history); never add `## Update` logs, keep weight proportional, and state source disagreements neutrally.

See [the vault contract](references/vault.md) for the exact schema, footnote format, and standalone `AGENTS.md` template.

## Garden workflow

When asked to **garden** a vault:

1. Run `podarcis.py check "$vault"` and `podarcis.py index "$vault" --text`.
2. Fix any errors (`broken_link`, `broken_anchor`, `footnote_*`, `missing_type`).
3. Inspect warnings: split `page_too_long` / `too_many_sections` / `disjoint_citations` pages using Summary style; merge duplicate concepts; de-orphan `orphan_page`s by linking them from `index.md` or parent concepts; refresh `stale_after_expired` pages.
4. Report `abstract-only` citations so the user can decide which paywalled papers warrant supplying a local PDF.
