# Sources and ephemeral ingestion

Podarcis treats sources as **ephemeral validation inputs**, not permanent copies in Git. Read via MCP or extract into a temporary directory, synthesize into the wiki, and cite canonical URLs.

Respect `search_mode` and `allowed_sources` (see Configuration in `SKILL.md`): under `none`, use only local files (`extract.py`, `files/`) and internal sources; with an allowlist, cite only matching URLs or relative `./files/` links.

## Academic papers (OpenAlex + PDF extraction)

Use `openalex_cli.py` to search and fetch metadata/PDFs into a fresh temporary directory (`<tmp-dir>`, created via `mktemp -d`), then `extract.py` to convert to paged Markdown (`## Page N`). Pass the `<tmp-dir>` path explicitly across separate shell calls (shell variables do not persist across tool calls):

```bash
mktemp -d  # -> <tmp-dir>

uv run scripts/openalex_cli.py filter works \
  --search 'research question' --per-page 5 \
  --select id,display_name,publication_year,doi,type,best_oa_location

# Inspect a specific work (get works accepts a W-number, OpenAlex URL, or https://doi.org/<doi>):
uv run scripts/openalex_cli.py get works W2741809807 > "<tmp-dir>/work.json"

# download-pdf accepts a W-number, OpenAlex URL, or DOI; chain with extract.py --outline
# to save the full Markdown and print metadata + preview + heading/figure line numbers in one turn:
uv run scripts/openalex_cli.py download-pdf https://doi.org/10.1234/example "<tmp-dir>/paper.pdf" \
  && uv run scripts/extract.py "<tmp-dir>/paper.pdf" --out "<tmp-dir>/paper.md" --outline

# Render page(s) whose figures you cite, then view the PNG(s):
uv run scripts/extract.py "<tmp-dir>/paper.pdf" --render 3,5 --out-dir "<tmp-dir>"
```

- Always verify the extracted PDF's title/DOI against the OpenAlex record—OA links sometimes point to preprints or wrong editions.
- Cite the `pdf_url` printed by `download-pdf` alongside the DOI; if it is `null`, no public PDF exists, so keep the file under `files/` instead.
- An API key (`OPENALEX_API_KEY`, or `openalex_api_key` in `~/.config/podarcis/config.yaml`) is optional for metadata and open-access fallback `pdf_url`s, and required for OpenAlex-hosted full text (`content.openalex.org`, $0.01/request); surface rate limits or paywalls rather than retrying blindly.

## Office docs, spreadsheets, and local files

`extract.py` converts `.pdf` (`## Page N`), `.pptx` (`## Slide N` + speaker notes), `.docx` (document headings + tables), `.xlsx` (`## Sheet <name>`, first 200 data rows), `.csv`/`.tsv` (first 200 data rows), `.md`, and `.txt` to Markdown on stdout or `--out`:

```bash
uv run scripts/extract.py slides.pptx --out "<tmp-dir>/slides.md"
```

- PDF extraction runs without OCR. Pictures, including vector plots and scanned pages, appear as `[Picture omitted: view with --render N]`; see *Figures and tables* below.
- Slide pictures appear as `[Picture omitted]` and cannot be rendered; when a claim rests on one, ask the user for a PDF export of the deck.

## Internal docs (Google Drive, GitLab, etc.)

Prefer reading internal docs directly via your configured MCP server or CLI (`glab`, Drive MCP), citing a commit-pinned permalink for GitLab/GitHub files and including the short commit SHA in the visible footnote text, e.g. `(commit `a1b2c3d`)` (no `accessed YYYY-MM-DD` needed for commit-pinned snapshots). Treat meeting notes and slide decks as records of decisions or summaries, not peer-reviewed findings.

## Read selectively and cite honestly

- Start with metadata, abstract, and headings (`rg -n '^#{1,6} |abstract|limitations' "<tmp-dir>/paper.md"`), then read only the relevant line ranges (`sed -n '1,60p' "<tmp-dir>/paper.md"`).
- Include methods and limitations when they affect a claim.
- **Figures and tables:** Key results often live only in figures, and the surrounding text summarizes them loosely. Before writing a claim that rests on a figure (or on a table that extraction garbled), render its page with `extract.py --render <page>` and view the PNG; never rely on the caption or the authors' paraphrase alone. Cite the figure number (`Fig. 3, p. 5, full-text`), and give values read off a plot as approximate ("about 40%"). If you cannot view images, attribute the claim to the authors' description ("the authors report…, Fig. 3") or leave it out. Render only the pages you cite; read everything else as text.
