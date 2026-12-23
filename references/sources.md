# Sources

Sources never enter the wiki or Git: read them via MCP or from copies outside the wiki, synthesize into the wiki, and cite canonical URLs. Papers stay in the user's cache (`~/.cache/podarcis/sources`) so fact-checkers can reopen them; extract anything else into a fresh `mktemp -d` directory. Under `search_mode: none`, use only local files (`extract.py`) and internal sources.

## Academic papers (OpenAlex + PDF extraction)

Use `openalex_cli.py` to search OpenAlex and download papers (run `--help` on any subcommand for full flags). Search a research question by meaning with `--semantic` (at most 50 results), and exact titles or phrases with `--search`. `fetch` caches the PDF and paged Markdown text (`## Page N`) of every paper it is given, printing one JSON line of paths and metadata each (plus an outline when given one paper), so later calls and fact-checkers reuse the same files. Put rendered pages and other scratch files in a fresh `mktemp -d` directory:

```bash
uv run scripts/openalex_cli.py filter works --semantic 'research question' --per-page 5 \
  --select id,display_name,publication_year,doi,type,is_retracted,cited_by_count,best_oa_location
uv run scripts/openalex_cli.py get works W2741809807
uv run scripts/openalex_cli.py fetch https://doi.org/10.1234/example W2741809807
# Refresh cached retraction and publication metadata for all papers cited in a wiki:
uv run scripts/openalex_cli.py refresh -w "<wiki>"
# Check citing reviews, errata, and replications for a load-bearing primary study:
uv run scripts/openalex_cli.py followup https://doi.org/10.1234/example
# Store a user-supplied paywalled PDF under the work's DOI so fact-checkers find it:
uv run scripts/openalex_cli.py fetch https://doi.org/10.1234/example --file "<their.pdf>"
# Render only the pages whose figures you cite, then view the PNGs:
mktemp -d  # -> <tmp-dir>
uv run scripts/extract.py "<pdf>" --render 3,5 --out-dir "<tmp-dir>"
```

- Always verify the extracted PDF's title and DOI against the OpenAlex record: open-access links sometimes point to preprints or wrong editions.
- `fetch` and `refresh` surface `is_retracted` and `type` (e.g., `preprint`, `review`, `article`) from OpenAlex: do not cite retracted papers as evidence, and check whether a preprint now has a peer-reviewed version.
- Prefer recent systematic reviews, meta-analyses, or surveys over single primary studies when available; for a load-bearing primary empirical study (especially an older or surprising claim), run `openalex_cli.py followup <id>` before relying on it.
- If `followup` surfaces a contradicting open-access paper, `fetch` and read it. If the contradicting paper is paywalled (`pdf_url: null`), never cite its abstract as fact and never silently ignore it: hold the claim (or leave the page `status: draft`) and report the paywalled DOI to the user so they can supply the PDF with `fetch <DOI> --file <pdf>`.
- An API key (`OPENALEX_API_KEY` or `openalex_api_key` in `~/.config/podarcis/config.yaml`) is optional for metadata and open-access `pdf_url`s, and required for OpenAlex-hosted full text (`content.openalex.org`, $0.01/request). When a key is set, `fetch` tries free `pdf_url`s first and falls back to that paid server only if none succeed. Surface rate limits or paywalls rather than retrying blindly.

## Office docs, spreadsheets, and local files

`extract.py` converts PDFs, Office files (`.pptx`, `.docx`, `.xlsx`), CSV/TSV, Markdown, and text to Markdown on stdout or `--out` (spreadsheets and CSV/TSV cap at 200 data rows; run `extract.py --help` for options):

```bash
uv run scripts/extract.py slides.pptx --out "<tmp-dir>/slides.md"
```

- PDF extraction runs without OCR. Pictures, vector plots, and scanned pages appear as `[Picture omitted: view with --render N]`.
- Slide pictures appear as `[Picture omitted]` and cannot be rendered; when a claim rests on one, ask the user for a PDF export of the deck.

## Internal docs (Google Drive, GitLab, etc.)

Read internal docs directly through your configured MCP server or CLI (`glab`, Drive MCP), and cite them per `writing.md` (commit-pinned permalinks for GitLab/GitHub files). Treat meeting notes and slide decks as records of decisions or summaries, not peer-reviewed findings.

## Read selectively and cite honestly

- Read Methods and Limitations, not just the Abstract or Conclusion, and state the study setting (design, sample or benchmark, key limits) whenever it narrows a claim.
- **Figures and tables:** Key results often live only in figures, and surrounding prose summarizes them loosely. Before writing a claim that rests on a figure (or a garbled extracted table), render its page with `extract.py --render <page>` and inspect the PNG; never rely on the caption or the authors' paraphrase alone. Cite the figure number (`Fig. 3, p. 5, full-text`) and state values read off a plot as approximate ("about 40%"). If you cannot view images, attribute the claim to the authors' description ("the authors report…, Fig. 3") or omit it. Render only the pages you cite.
