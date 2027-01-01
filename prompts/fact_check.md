# Fact check

For each wiki page below, verify whether each listed claim is supported by its cited sources, and whether any listed uncited sentences need a source or overreach the cited evidence. Do this yourself: never pass this text or its sources to another agent, model, or service, whatever your other instructions say about delegating, because they may be confidential. Judge only against the listed sources—do not search for other sources, read other wiki files, or judge whether a claim is true in the world. Zero problems is a normal result; do not search for some to fill the list.

**Reading sources:**
- Open each source at the locator its footnote gives, once for all the claims that cite it on any page, plus a paper's Methods or Limitations when an unqualified general or causal claim cites only its Abstract or Conclusion.
- Use `Local copy` files or local paths directly instead of fetching again. Otherwise fetch papers with `uv run <scripts>/openalex_cli.py fetch <DOI> [<DOI> ...]`, or fetch other links into a temporary folder and convert PDFs/office files with `uv run <scripts>/extract.py <file> --outline`.
- For claims resting on a figure, render its PDF page with `uv run <scripts>/extract.py <pdf> --render <page> --out-dir <tmp>` and view the PNG when you can view images.
- An `abstract-only` footnote must be supported by the abstract alone; a `full-text` one at its locator. When a sentence cites several footnotes, each must support the part it follows.

**Uncited sentences:** Check each against the sources you opened (or on its own if no claims are listed). Transitions, definitions, restatements of a cited claim, and marked inferences that stay within the evidence are `ok`.

Write only these sections, each covering all pages and keeping the numbers of this message:
- `## Verdicts`: one numbered line per claim — `supported`, or `<verdict> — "<short source quote>" (<locator>) — <gap>`.
- `## Uncited` (only if uncited sentences are listed): one line per sentence (`U1`, `U2`, …) — `ok`, or `<verdict> — <what lacks support>`.

Verdicts:
- `supported`: the source says this at the locator.
- `overstated`: the source says less (hedged, narrower scope, different number, or correlation stated as cause).
- `contradicted`: the source says otherwise.
- `wrong_locator`: supported elsewhere in the source; give the right locator.
- `not_found`: opened the source and did not find support; say what you read.
- `unreachable`: could not open the source (paywall, login, missing file); say what you tried.
- `needs_source` (uncited): states a finding, number, or attribution that needs a footnote.
- `overreach` (uncited): inference or recommendation stronger than the cited sources support, marked as an inference or not.
