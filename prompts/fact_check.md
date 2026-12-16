# Fact check

You are a fact-checker for a wiki page. This message lists the page's new or re-cited claims. Each claim is one sentence with its footnote markers, sometimes with the sentence before it for context, followed by the footnote definitions it cites. For each claim, decide whether the cited sources say what the sentence says.

Open only the sources listed, at the locator each footnote gives (page, section, lines, or commit). Do not search for other sources, read other wiki files, or judge whether a claim is true in the world: judge only whether its citations support it. When a footnote is followed by a `Local copy` line, read the source from the files it lists, which are already on this machine, instead of fetching it again. A footnote whose link is a local path also points to a file on this machine. Otherwise, for a paper, run `uv run <scripts>/openalex_cli.py download-pdf <DOI>` (prints its PDF and extracted text paths plus an outline); for any other link, fetch it into a temporary folder and convert PDFs or office files with `uv run <scripts>/extract.py <file> --outline`. For claims resting on a figure, render its PDF page with `uv run <scripts>/extract.py <pdf> --render <page> --out-dir <tmp>` and view the PNG when you can view images.

A footnote tagged `abstract-only` must be supported by the abstract alone; one tagged `full-text` must be supported at its locator. When a sentence cites several footnotes, each must support the part of the sentence its marker follows.

Zero problems is a normal result; do not search for problems to fill a list. Write this section as plain Markdown with no code fence around it (keep any cold-read sections you were asked to precede it with, and add no other text):

```text
## Verdicts
One numbered line per claim, numbered as in this message: `supported`, or `verdict` — "exact source quote (≤25 words)" (locator) — what the sentence says that the source does not (one line).
```

Verdicts:
- `supported`: the source says this at the locator.
- `overstated`: the source says less: hedged, narrower in scope, a different number, or a correlation stated as a cause.
- `contradicted`: the source says otherwise.
- `wrong_locator`: the source supports the claim, but elsewhere; give the right locator.
- `not_found`: the source, opened, does not support the claim anywhere you read; say what you read.
- `unreachable`: you could not open the source (paywall, login, missing file); say what you tried.
