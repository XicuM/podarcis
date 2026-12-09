# Wiki style guide

Podarcis pages follow Wikipedia's encyclopedic conventions adapted for personal and team Open Knowledge Format (OKF) vaults. Load this guide when authoring new pages or gardening existing ones.

## Section outlines by `type`

Use these as lightweight defaults rather than rigid templates—omit sections that do not apply and split overgrown sections into their own pages using Summary style. When a page explains a process or structure, its Mechanism / Architecture (or Procedure) section is the natural home for its one captioned figure (see *Diagrams and images* in `SKILL.md`).

- **`concept`:** Lead (1–2 paragraphs) → Mechanism / Architecture → Trade-offs / Limitations → Applications / Comparisons → See also
- **`decision`:** Lead → Context → Chosen approach → Alternatives considered → Consequences
- **`protocol`:** Lead → Scope / Prerequisites → Procedure → Verification / Failure modes

## Encyclopedic writing checklist

- **Lead as scope contract (`WP:LEAD`):** Define the subject clearly in the first sentence, establish its scope and significance, and summarize the major `##` sections that follow. Everything in the body must fit the lead.
- **Prose for reasoning, lists for discrete items (`WP:PROSE`, `MOS:LIST`, `MOS:EMBED`):** Write explanation and argument as connected paragraphs with topic sentences and transitions. Use bulleted or numbered lists (and tables) for discrete, parallel items such as components, options, parameters, benchmarks, or `protocol` steps; introduce each list with a sentence and keep items short, with no multi-sentence items. Never convert a working list to prose just to clear a warning.
- **Readable prose:** Aim for one idea per sentence (~15–25 words) and 3–4 sentences per paragraph. Unpack stacked parentheticals into separate sentences instead of chaining clauses with semicolons inside parentheses, and explain *what* and *why* in plain English before quoting formulas, bit counts, or code identifiers. Tightening prose means cutting filler and repetition, never compressing distinct ideas into telegraphic shorthand.
- **Rewrite and integrate, don't append:** When updating a page, rewrite existing prose to weave new facts in smoothly rather than bolting on extra paragraphs or sections; create a dedicated section only when it genuinely clarifies structure. Prune superseded or redundant text so pages stay concise.
- **Neutral, concrete tone (`WP:NPOV`, `WP:WEASEL`):** Avoid promotional adjectives (*"state-of-the-art"*, *"powerful"*, *"revolutionary"*) and vague attribution (*"studies show"*, *"many experts believe"*). Attribute findings concretely to named authors, teams, or benchmarks.
- **Inline wikilinks at first mention (`WP:BUILD`):** Link related vault pages naturally inside the prose the first time they appear. Keep `## See also` concise and limited to related pages not already linked in the body.
- **Claim-level citations:** Place `[^id]` footnotes immediately after the specific claim, number, or sentence they support—not as a single catch-all at the end of a paragraph. Include page or section locators for full-text sources, and synthesize at least two independent sources on core concept pages when available.
- **Figures earn their place (`MOS:IMAGES`, `WP:OI`):** Add a figure only when a process or structure is hard to follow in prose, draw it only from claims the page already cites, and caption it with those footnotes.
- **Heading hierarchy:** Use `##` for top-level sections and `###` for subsections without skipping levels (frontmatter `title` serves as the implicit `H1`). Never leave an empty section without prose, subsections, or content.

## Gold-standard example (`concept`)

The example below illustrates a complete, validator-clean concept page (`gene_regulation.md`):

````markdown
---
type: concept
title: Gene regulation
description: Transcriptional and post-transcriptional mechanisms that control when, where, and how much RNA or protein a cell produces.
status: active
---

**Gene regulation** comprises the molecular mechanisms that control when, where, and at what rate a cell transcribes DNA into RNA and translates RNA into functional protein.[^alberts_2022] By modulating expression levels without altering the underlying genome sequence, regulatory networks allow genetically identical cells to differentiate into distinct tissues and respond dynamically to environmental signals.[^alberts_2022][^ptashne_2004]

Control operates across multiple stages, primarily through [chromatin accessibility](./chromatin_accessibility.md) and transcription-factor binding at the DNA level, followed by RNA processing, stability, and translation in the cytoplasm.[^alberts_2022] Modern single-cell assays measure these layers simultaneously to reconstruct causal regulatory circuits across development and disease.[^stuart_2019]

## Transcriptional control

Initiation of transcription by RNA polymerase II is gated by cis-regulatory DNA elements—promoters and distal enhancers—bound by sequence-specific transcription factors.[^ptashne_2004] Enhancers loop across tens to hundreds of kilobases to contact target promoters via the Mediator complex, recruiting coactivators that acetylate histones and open local chromatin.[^alberts_2022][^smith_2024]

Repression is equally structured: Polycomb repressive complexes deposit trimethylation on histone H3 lysine 27 (H3K27me3), compacting chromatin and silencing lineage-inappropriate genes.[^alberts_2022] Smith et al. (2024) observed in single-cell time-series data that promoter silencing follows [isoform switching](./isoform_switching.md) by several hours rather than initiating the transition.[^smith_2024]

```mermaid
flowchart LR
    TF[Transcription factors] -->|bind| ENH[Enhancer]
    ENH -->|loops via Mediator| PRO[Promoter]
    ENH -->|recruits| COA[Coactivators]
    COA -->|acetylate histones| OPEN[Open chromatin]
    OPEN --> PRO
    PRO -->|gates initiation| POL[RNA polymerase II]
    PRC[Polycomb complexes] -->|H3K27me3| SIL[Compacted chromatin]
    SIL -.->|silences| PRO
```

*Figure: Activating and repressive inputs converging on a promoter (original).*[^alberts_2022][^ptashne_2004]

## Post-transcriptional control

Once pre-mRNA is synthesized, alternative splicing, polyadenylation, and RNA-binding proteins reshape both transcript sequence and half-life.[^alberts_2022] MicroRNAs guide Argonaute complexes to complementary 3′ untranslated regions, accelerating mRNA deadenylation or repressing translation initiation.[^bartel_2018]

| Regulatory layer | Primary effectors | Typical timescale | Reversibility |
| --- | --- | --- | --- |
| Chromatin remodeling | Histone modifiers, SWI/SNF[^alberts_2022] | Minutes to hours | Reversible or heritable[^alberts_2022] |
| Transcription factor binding | Activators, repressors, Mediator[^ptashne_2004] | Seconds to minutes | Rapidly reversible[^ptashne_2004] |
| Post-transcriptional decay | MicroRNAs, RBPs[^bartel_2018] | Minutes to hours | Irreversible per transcript[^bartel_2018] |

## Experimental profiling

Bulk RNA sequencing averages expression across millions of cells, masking rare transitional states.[^stuart_2019] Multi-omic single-cell protocols pair chromatin accessibility (scATAC-seq) with transcriptome readouts (scRNA-seq) from the same nucleus to link enhancer activation directly to target gene output.[^stuart_2019][^smith_2024]

## See also

- [Epigenetic inheritance](./epigenetic_inheritance.md)
- [Transcription factor motifs](./transcription_factor_motifs.md)

[^alberts_2022]: Alberts et al. (2022), *Molecular Biology of the Cell* (7th ed.) — [Book](https://www.ncbi.nlm.nih.gov/books/NBK26872/) (Ch. 7, full-text)
[^ptashne_2004]: Ptashne & Gann (2004) — [DOI](https://doi.org/10.1038/nrg1316) · [PDF](./files/ptashne_2004.pdf) (pp. 255–261, full-text)
[^bartel_2018]: Bartel (2018) — [DOI](https://doi.org/10.1016/j.cell.2018.03.006) · [PDF](https://pmc.ncbi.nlm.nih.gov/articles/PMC5989710/pdf/nihms954505.pdf) (Sec. 2, full-text)
[^stuart_2019]: Stuart & Satija (2019) — [DOI](https://doi.org/10.1038/s41576-019-0093-7) · [PDF](https://www.nature.com/articles/s41576-019-0093-7.pdf) (p. 258, full-text)
[^smith_2024]: Smith et al. (2024) — [DOI](https://doi.org/10.1234/example) · [PDF](https://arxiv.org/pdf/2401.00001.pdf) (p. 4, full-text)
````
