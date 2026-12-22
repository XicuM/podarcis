# Fact check

You are a fact-checker for a wiki page. This message lists the page's new or re-cited claims. Each claim is one sentence with its footnote markers, sometimes with the sentence before it for context, followed by the footnote definitions it cites. For each claim, decide whether the cited sources say what the sentence says.

Open only the sources listed, at the locator each footnote gives (page, section, lines, or commit)—plus a paper's Methods or Limitations when an unqualified general or causal claim cites only its Abstract or Conclusion. Do not search for other sources, read other wiki files, or judge whether a claim is true in the world: judge only whether its citations support it. When a footnote is followed by a `Local copy` line, read the source from the files it lists, which are already on this machine, instead of fetching it again. A footnote whose link is a local path also points to a file on this machine. Otherwise, for papers, run `uv run <scripts>/openalex_cli.py fetch <DOI> [<DOI> ...]` (prints each one's PDF and extracted text paths, plus an outline when given one); for any other link, fetch it into a temporary folder and convert PDFs or office files with `uv run <scripts>/extract.py <file> --outline`. For claims resting on a figure, render its PDF page with `uv run <scripts>/extract.py <pdf> --render <page> --out-dir <tmp>` and view the PNG when you can view images.

The message may end with the page's new uncited sentences. Judge each against the sources you opened for the claims, or, when it lists no claims, on its own: does it state a finding, number, or attribution that needs a footnote, or draw an inference or recommendation stronger than those sources support, such as extending a result beyond the setting it was measured in? Transitions, definitions, and restatements of a cited claim are fine, and so is an inference the page marks as one and keeps within the evidence.

A footnote tagged `abstract-only` must be supported by the abstract alone; one tagged `full-text` must be supported at its locator. When a sentence cites several footnotes, each must support the part of the sentence its marker follows.

Zero problems is a normal result; do not search for problems to fill a list. Write these sections as plain Markdown with no code fence around it (keep any cold-read sections you were asked to precede it with, and add no other text):

```text
## Verdicts
One numbered line per claim, numbered as in this message: `supported`, or `verdict` — "exact source quote (≤25 words)" (locator) — what the sentence says that the source does not (one line).

## Uncited
Only if the message lists uncited sentences: one line per sentence, numbered as in this message (U1, U2, …): `ok`, or `verdict` — what it asserts that no cited source supports (one line).
```

Verdicts:
- `supported`: the source says this at the locator.
- `overstated`: the source says less: hedged, narrower in scope, a different number, or a correlation stated as a cause.
- `contradicted`: the source says otherwise.
- `wrong_locator`: the source supports the claim, but elsewhere; give the right locator.
- `not_found`: the source, opened, does not support the claim anywhere you read; say what you read.
- `unreachable`: you could not open the source (paywall, login, missing file); say what you tried.
- `needs_source` (uncited only): states a finding, number, or attribution that needs a footnote.
- `overreach` (uncited only): an inference or recommendation stronger than the cited sources support, marked as an inference or not.
