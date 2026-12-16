# Sources and ephemeral ingestion

Podarcis treats sources as **ephemeral validation inputs**, not permanent copies in Git. Read via MCP or extract into a temporary directory, synthesize into the wiki, and cite canonical URLs.

Respect `search_mode` and `allowed_sources` (see Wikis and setup in `SKILL.md`): under `none`, use only local files (`extract.py`) and internal sources.

## Academic papers (OpenAlex + PDF extraction)

Use `openalex_cli.py` to search OpenAlex and to download papers. `download-pdf` saves each paper's PDF and its paged Markdown text (`## Page N`) in a private folder of the system temp directory, named after the paper's DOI, and reuses them on later calls, including the fact-checkers' (the Workflow's Verify step). Put other temporary files, such as rendered pages, in a fresh directory from `mktemp -d`, and pass its path explicitly across shell calls (shell variables do not persist between tool calls):

```bash
uv run scripts/openalex_cli.py filter works \
  --search 'research question' --per-page 5 \
  --select id,display_name,publication_year,doi,type,best_oa_location

# Inspect a specific work (get works accepts a W-number, OpenAlex URL, or https://doi.org/<doi>):
uv run scripts/openalex_cli.py get works W2741809807

# Download and extract (accepts a W-number, OpenAlex URL, or DOI); prints metadata, the pdf and text paths,
# and an outline with a preview and heading/figure line numbers:
uv run scripts/openalex_cli.py download-pdf https://doi.org/10.1234/example
# A paywalled paper the user supplied: store their copy under the work's name instead of downloading.
uv run scripts/openalex_cli.py download-pdf https://doi.org/10.1234/example --file "<their.pdf>"

# Render page(s) whose figures you cite, then view the PNG(s):
mktemp -d  # -> <tmp-dir>
uv run scripts/extract.py "<pdf>" --render 3,5 --out-dir "<tmp-dir>"
```

- Always verify the extracted PDF's title/DOI against the OpenAlex record—OA links sometimes point to preprints or wrong editions.
- An API key (`OPENALEX_API_KEY`, or `openalex_api_key` in `~/.config/podarcis/config.yaml`) is optional for metadata and open-access `pdf_url`s, and required for OpenAlex-hosted full text (`content.openalex.org`, $0.01/request). With a key set, `download-pdf` tries that paid server first for every paper not yet downloaded, even when a free PDF exists. Surface rate limits or paywalls rather than retrying blindly.

## Office docs, spreadsheets, and local files

`extract.py` converts `.pdf` (`## Page N`), `.pptx` (`## Slide N` + speaker notes), `.docx` (document headings + tables), `.xlsx` (`## Sheet <name>`, first 200 data rows), `.csv`/`.tsv` (first 200 data rows), `.md`, and `.txt` to Markdown on stdout or `--out`:

```bash
uv run scripts/extract.py slides.pptx --out "<tmp-dir>/slides.md"
```

- PDF extraction runs without OCR. Pictures, including vector plots and scanned pages, appear as `[Picture omitted: view with --render N]`; see *Figures and tables* below.
- Slide pictures appear as `[Picture omitted]` and cannot be rendered; when a claim rests on one, ask the user for a PDF export of the deck.

## Internal docs (Google Drive, GitLab, etc.)

Prefer reading internal docs directly via your configured MCP server or CLI (`glab`, Drive MCP), and cite them as the footnote rules in `writing.md` say (commit-pinned permalinks for GitLab/GitHub files). Treat meeting notes and slide decks as records of decisions or summaries, not peer-reviewed findings.

## Read selectively and cite honestly

- Include methods and limitations when they affect a claim.
- **Figures and tables:** Key results often live only in figures, and the surrounding text summarizes them loosely. Before writing a claim that rests on a figure (or on a table that extraction garbled), render its page with `extract.py --render <page>` and view the PNG; never rely on the caption or the authors' paraphrase alone. Cite the figure number (`Fig. 3, p. 5, full-text`), and give values read off a plot as approximate ("about 40%"). If you cannot view images, attribute the claim to the authors' description ("the authors report…, Fig. 3") or leave it out. Render only the pages you cite; read everything else as text.
