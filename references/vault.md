# Vault contract

A Podarcis vault is a plain Git repository (or local folder) structured as an **Open Knowledge Format (OKF)** bundle. A minimal `AGENTS.md` at the repo root makes any cloned vault work out of the box with any agent, even without Podarcis installed globally.

## Directory layout

```text
my-vault/                    # Any path on disk, registered in ~/.config/podarcis/vaults.yaml
├── AGENTS.md                # Standalone vault rules (~25 lines) for any agent
├── podarcis.yaml            # Optional: vault scope + recommended MCPs/CLIs for teammates
├── .gitignore               # Ignores files/ if local paywalled PDFs are kept
├── files/                   # Optional, untracked: paywalled or unhosted PDFs only
└── wiki/
    ├── index.md             # Reserved OKF bundle map (links to top-level concepts)
    ├── log.md               # Optional reserved OKF changelog
    └── <concept>.md         # Snake_case OKF concept pages (nested folders allowed)
```

If a vault has no `wiki/` subdirectory, `podarcis.py` treats the vault root itself as the wiki directory.

## OKF page format

Every non-reserved `.md` file in `wiki/` must have YAML frontmatter with a non-empty `type`. Podarcis uses `title` and `description` (OKF's summary field) for `podarcis.py index`, and omits YAML `sources:` in favor of footnotes as the single source of truth:

```markdown
---
type: concept                # concept, protocol, decision, metric, ...
title: Gene regulation
description: Transcriptional and post-transcriptional mechanisms controlling gene expression.
status: active               # optional: active, draft, deprecated
stale_after: 2027-01-15      # optional YYYY-MM-DD for fast-moving internal docs
---

Gene regulation controls when, where, and how much RNA or protein a cell produces.[^smith_2024]

Preliminary single-cell assays suggest isoform switching precedes promoter silencing.[^jones_2025] See [Isoform switching](./isoform_switching.md) for details.

## Architecture decisions

The team standardized on pipeline B for 2026 runs.[^arch_doc]

[^smith_2024]: Smith et al. (2024) — [Paper](https://doi.org/10.1234/example) (p. 4, full-text)
[^jones_2025]: Jones & Lee (2025) — [Paper](https://doi.org/10.1234/paywalled) (abstract-only)
[^arch_doc]: Q3 Pipeline Review — [GitLab](https://gitlab.example.com/group/repo/-/blob/abc123/decisions.md#pipeline-b) (accessed 2026-10-14)
```

Reserved filenames (`index.md`, `log.md`, `README.md`, `AGENTS.md`) are exempt from concept frontmatter requirements.

## Footnote citation rules

- **Papers (DOI, OpenAlex, arXiv, PubMed):** Must include a coverage tag—`full-text` (with `#page` or section locator when applicable) or `abstract-only`. Never state quantitative or methodological claims from an abstract without flagging `[abstract-only]` or noting the limitation.
- **Internal docs (Google Drive, GitLab, Confluence):** Cite a canonical or commit-pinned URL and `(Section, accessed YYYY-MM-DD)`.
- **Local unhosted/paywalled files:** Link relative to the page, e.g. `[PDF](../files/smith_2024.pdf) (p. 4, full-text)`.
- **One source of truth:** Keep inline `[^id]` and bottom `[^id]:` definitions in 1-to-1 sync; `podarcis.py check` fails on any undefined or unused footnote.

## Editorial rules (Wikipedia-inspired)

- **Lead (`WP:LEAD`):** Write a clear opening paragraph before the first `##` heading summarizing the entire page.
- **Summary style (`WP:SUMMARY`):** When a section grows beyond ~1–2 screens or collects its own sub-citations, move it to its own `<subtopic>.md` and leave a 2–3 sentence summary + link.
- **No synthesis (`WP:SYNTH`):** Do not combine Claim A (Source 1) + Claim B (Source 2) to assert Conclusion C unless a cited source states C—or explicitly label C as an unverified working hypothesis.
- **Good article check (`WP:GA`):** Well-written, verifiable, focused (no coatracks), neutral on source disagreements, and connected (no orphans or dead ends).

## Minimal standalone `AGENTS.md` template

Copy this into new vaults so any agent opened directly in the repo behaves consistently:

```markdown
# Vault instructions

This repository is an OKF Markdown wiki under `wiki/`.

- Before creating or editing pages, search `wiki/` (or run `podarcis.py index . --text`) and read `wiki/index.md`.
- Every non-reserved page in `wiki/` needs YAML frontmatter with `type`, `title`, and `description`.
- Opening paragraph (`WP:LEAD`) defines the page's single concept; spin out large sections (`WP:SUMMARY`) with a short summary and link.
- Integrate new facts into the existing section and delete superseded text (no `## Update` sections). Never combine sources into unstated conclusions (`WP:SYNTH`).
- Cite every non-trivial claim with Markdown footnotes (`[^id]: Author (Year) — [Title](url) (locator, full-text|abstract-only)`). Never claim full-text knowledge from an abstract.
- Before committing, verify links, anchors, footnotes, and OKF metadata (`podarcis.py check .` when available).
```
