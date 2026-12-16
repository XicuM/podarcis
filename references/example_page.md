# Gold-standard page example

A complete, validator-clean `concept` page (`gene_regulation.md`) that follows every rule in [writing.md](writing.md):

````markdown
---
type: concept
title: Gene regulation
description: Transcriptional and post-transcriptional mechanisms that control when, where, and how much RNA or protein a cell produces.
status: active
---

# Gene regulation

**Gene regulation** is the set of mechanisms a cell uses to control when, where, and how much RNA or protein it makes.[^alberts_2002] Nearly every cell in an organism carries the same DNA. Muscle cells and neurons still behave differently, because these controls switch different genes on and off in each cell type.[^alberts_2002]

Regulation acts at several stages. In the nucleus, the cell controls which genes are transcribed and how their RNA is spliced. In the cytoplasm, it controls how long each messenger RNA lasts and how often it is translated into protein.[^alberts_2002] Single-cell methods can now measure [chromatin accessibility](./chromatin_accessibility.md) and gene expression in the same cell, which helps researchers link regulatory DNA to the genes it controls.[^baysoy_2023]

## Transcriptional control

Transcription starts when proteins called transcription factors bind short DNA sequences at two kinds of sites: promoters, where transcription begins, and enhancers, which boost it.[^alberts_2002] An enhancer can sit tens of thousands of bases away from its gene. The DNA between them loops so that the enhancer reaches the promoter, and the Mediator protein complex bridges the factors bound at the two sites.[^alberts_2002] The bound factors then recruit enzymes that loosen packed chromatin, so RNA polymerase can reach the gene and copy it.[^alberts_2002]

Cells also silence genes on purpose. Polycomb protein complexes chemically mark histones, the proteins that DNA wraps around. The marked chromatin stays compact and keeps genes switched off in tissues that do not need them.[^alberts_2002]

```mermaid
flowchart LR
    TF[Transcription factors] -->|bind| ENH[Enhancer]
    TF -->|bind| PRO[Promoter]
    ENH -->|DNA loop, Mediator bridge| PRO
    TF -->|recruit| ENZ[Chromatin-loosening enzymes]
    ENZ -->|open chromatin| PRO
    PRO --> POL[RNA polymerase copies the gene]
    PRC[Polycomb complexes] -->|mark histones| SIL[Compact chromatin]
    SIL -.->|silences| PRO
```

*Figure: Activating and repressive inputs converging on a promoter (original).*[^alberts_2002]

## Post-transcriptional control

A newly made RNA is first processed in the nucleus. The spliceosome cuts out introns, and alternative splicing lets one gene produce several related proteins.[^alberts_2002] Once the messenger RNA reaches the cytoplasm, microRNAs can still turn it down. Each microRNA loads into an Argonaute protein and guides it to matching sites on target messenger RNAs. The complex then shortens the RNA's tail, which leads to its breakdown, and makes its translation less efficient.[^bartel_2018]

## Regulatory layers compared

The table lists each layer of control with where in the cell it acts and which molecules carry it out.

| Regulatory layer | Where it acts | Main effectors |
| --- | --- | --- |
| Chromatin packing | Nucleus | Chromatin-loosening enzymes, Polycomb complexes[^alberts_2002] |
| Transcription initiation | Nucleus | Transcription factors, Mediator, RNA polymerase[^alberts_2002] |
| RNA splicing | Nucleus | Spliceosome[^alberts_2002] |
| RNA decay and translation | Cytoplasm | MicroRNAs, Argonaute proteins[^bartel_2018] |

## Experimental profiling

Open chromatin marks where enhancers and transcription-factor binding sites are active, so measuring chromatin accessibility maps a cell's regulatory DNA.[^baysoy_2023] Single-cell multi-omic methods measure accessibility, using the single-cell assay for transposase-accessible chromatin (scATAC-seq), together with single-cell RNA sequencing (scRNA-seq) in the same cell.[^baysoy_2023] Computational models then use how the two measurements vary together across cells to link enhancers to the genes they regulate. The same models identify the transcription factors that drive cell-fate decisions.[^baysoy_2023]

## See also

- [Epigenetic inheritance](./epigenetic_inheritance.md)
- [Transcription factor motifs](./transcription_factor_motifs.md)

[^alberts_2002]: Alberts et al. (2002), *Molecular Biology of the Cell* (4th ed.) — [Book](https://www.ncbi.nlm.nih.gov/books/NBK26872/) (Ch. 7, full-text)
[^bartel_2018]: Bartel (2018) — [DOI](https://doi.org/10.1016/j.cell.2018.03.006) · [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC6091663/) (sec. "miRNA Regulatory Mechanisms", full-text)
[^baysoy_2023]: Baysoy et al. (2023) — [DOI](https://doi.org/10.1038/s41580-023-00615-w) · [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC10242609/) (secs. "Integrating transcriptome and epigenome" and "Computational tools used for integration of multi-omics data", full-text)
````
