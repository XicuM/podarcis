# Wiki style guide

Podarcis pages follow Wikipedia's encyclopedic conventions adapted for personal and team Open Knowledge Format (OKF) wikis. Load this guide when authoring new pages or gardening existing ones.

## Section outlines by `type`

Use these as lightweight defaults rather than rigid templates—omit sections that do not apply and split overgrown sections into their own pages using Summary style. Use `##` for sections and `###` for subsections without skipping levels (the title H1 right after the frontmatter is the only `#` heading).

- **`concept`:** Lead (1–2 paragraphs) → Mechanism / Architecture → Trade-offs / Limitations → Applications / Comparisons → See also
- **`decision`:** Lead → Context → Chosen approach → Alternatives considered → Consequences
- **`protocol`:** Lead → Scope / Prerequisites → Procedure → Verification / Failure modes

## Diagrams and images

Like Wikipedia (`MOS:IMAGES`), add a figure only when it gives understanding the prose cannot.

- **When to add one:** A page explaining something with shape—a mechanism or pipeline of ≥3 interacting parts, a branching sequence or protocol, a state machine, a hierarchy, or a numeric trend—usually earns one figure, typically in its Mechanism / Architecture section. Skip definitional pages, `decision` pages without an architectural change, two-box diagrams, and diagrams that restate an adjacent list or table. Budget: 0–1 per page, at most one per `##` section.
- **No original research (`WP:OI`):** Every node, edge, and label must restate a claim already cited in the page's prose; if an arrow needs a source the text lacks, cite it in the text first or drop it.
- **Caption:** Follow every figure with an italic caption line ending in the footnote(s) its content rests on, e.g. `*Figure: Regulatory layers from DNA to protein (original).*[^alberts_2022]`. `check` warns `figure_uncited` when neither the caption nor the sentence before a figure has a `[^id]`.
- **Diagrams (`mermaid`):** Prefer inline ` ```mermaid ` fenced blocks for nodes, edges, sequences, or states (plain text, Git-diffable, agent-editable).
- **Tracked images (`assets/`):** Commit binary or vector figures only when Mermaid cannot carry the information (plots, waveforms, screenshots, photos). Store them in a co-located `assets/` folder (`./assets/<page>_<slug>.svg`). Redraw plots from a cited table's numbers (cite `Table N`) rather than copying the figure.
- **Image licensing:** Every image's caption, or a footnote it cites, states its terms (`check` warns `figure_missing_license` otherwise): `original` (drawn for the wiki from cited facts, without copying a source figure's layout), `internal` (team docs or screenshots), or a reuse license—`public domain`, `CC0`, `CC BY`, or `CC BY-SA` from Wikimedia Commons or open-access papers (confirm via OpenAlex `best_oa_location.license`, never assume). Cite reused figures with their number and license: `[DOI](...) · [PDF](...) (Fig. 3, CC BY 4.0, adapted)`. Ask the user before reusing `CC BY-NC`/`CC BY-ND` figures. Never reuse figures from paywalled papers, license-less "free to read" papers, or image searches—summarize and cite the figure number instead.

## Gold-standard example (`concept`)

The example below illustrates a complete, validator-clean concept page (`gene_regulation.md`):

````markdown
---
type: concept
title: Gene regulation
description: Transcriptional and post-transcriptional mechanisms that control when, where, and how much RNA or protein a cell produces.
status: active
---

# Gene regulation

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
