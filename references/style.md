# Wiki style guide

Podarcis pages follow Wikipedia's encyclopedic conventions adapted for personal and team Open Knowledge Format (OKF) wikis. Load this guide when adding diagrams or images, or when you want a complete page exemplar (core prose rules and default section outlines live in `SKILL.md`).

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

**Gene regulation** is the set of mechanisms a cell uses to control when, where, and how much RNA or protein it makes.[^alberts_2022] Every cell in an organism carries the same DNA, yet muscle cells and neurons behave differently because these controls turn different genes on or off.[^alberts_2022][^ptashne_2004]

Regulation works in stages. First, the cell controls [chromatin accessibility](./chromatin_accessibility.md) and transcription-factor binding at the DNA level, and then it shapes RNA processing, lifespan, and translation in the cytoplasm.[^alberts_2022] Modern single-cell assays measure these layers together to map regulatory circuits across development and disease.[^stuart_2019]

## Transcriptional control

To start transcription, specialized proteins called transcription factors bind short DNA switches known as promoters and enhancers.[^ptashne_2004] Enhancers can sit tens of thousands of bases away from their target gene, so the DNA loops through the Mediator protein complex to bring them into contact.[^alberts_2022][^smith_2024] Once connected, they recruit helper enzymes that loosen tightly packed chromatin and let RNA polymerase copy the gene.[^alberts_2022]

Cells repress genes just as deliberately. Polycomb protein complexes add a chemical tag called H3K27me3 to histone proteins, which packs DNA tightly and silences genes a tissue does not need.[^alberts_2022] Smith et al. (2024) tracked single cells over time and found that promoter silencing follows [isoform switching](./isoform_switching.md) by several hours instead of triggering the change.[^smith_2024]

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

Once a cell copies a gene into precursor messenger RNA, splicing and RNA-binding proteins edit the sequence and control how long the transcript lasts.[^alberts_2022] MicroRNAs guide Argonaute proteins to matching regions near the end of an RNA molecule, either speeding up its breakdown or blocking protein synthesis.[^bartel_2018]

| Regulatory layer | Primary effectors | Typical timescale | Reversibility |
| --- | --- | --- | --- |
| Chromatin remodeling | Histone modifiers, SWI/SNF[^alberts_2022] | Minutes to hours | Reversible or heritable[^alberts_2022] |
| Transcription factor binding | Activators, repressors, Mediator[^ptashne_2004] | Seconds to minutes | Rapidly reversible[^ptashne_2004] |
| Post-transcriptional decay | MicroRNAs, RNA-binding proteins[^bartel_2018] | Minutes to hours | Irreversible per transcript[^bartel_2018] |

## Experimental profiling

Bulk RNA sequencing averages signals across millions of cells, hiding brief transitional states.[^stuart_2019] Multi-omic single-cell methods pair single-cell chromatin accessibility profiling (scATAC-seq) with single-cell RNA sequencing (scRNA-seq) from the same nucleus, linking active enhancers directly to the genes they drive.[^stuart_2019][^smith_2024]

## See also

- [Epigenetic inheritance](./epigenetic_inheritance.md)
- [Transcription factor motifs](./transcription_factor_motifs.md)

[^alberts_2022]: Alberts et al. (2022), *Molecular Biology of the Cell* (7th ed.) — [Book](https://www.ncbi.nlm.nih.gov/books/NBK26872/) (Ch. 7, full-text)
[^ptashne_2004]: Ptashne & Gann (2004) — [DOI](https://doi.org/10.1038/nrg1316) · [PDF](./files/ptashne_2004.pdf) (pp. 255–261, full-text)
[^bartel_2018]: Bartel (2018) — [DOI](https://doi.org/10.1016/j.cell.2018.03.006) · [PDF](https://pmc.ncbi.nlm.nih.gov/articles/PMC5989710/pdf/nihms954505.pdf) (Sec. 2, full-text)
[^stuart_2019]: Stuart & Satija (2019) — [DOI](https://doi.org/10.1038/s41576-019-0093-7) · [PDF](https://www.nature.com/articles/s41576-019-0093-7.pdf) (p. 258, full-text)
[^smith_2024]: Smith et al. (2024) — [DOI](https://doi.org/10.1234/example) · [PDF](https://arxiv.org/pdf/2401.00001.pdf) (p. 4, full-text)
````
