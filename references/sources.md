# Sources and ephemeral ingestion

Podarcis treats sources as **ephemeral validation inputs**, not permanent copies in Git. Read via MCP or extract into a temporary directory, synthesize into the vault, cite canonical URLs, and remove temporary files when done.

Before searching, check `<vault>/podarcis.yaml` (and `~/.config/podarcis/config.yaml`): if `allow_internet_search: false`, skip web search and `openalex_cli.py`, and use only local files (`extract.py` / `files/`) or internal sources. If `allowed_domains` is set, cite only URLs from those hosts (or relative `./files/...` links).

## Academic papers (OpenAlex + PDF extraction)

Use `openalex_cli.py` to search and fetch metadata/PDFs into a fresh temporary directory (`<tmp-dir>`, created via `mktemp -d`), then `extract.py` to convert to paged Markdown (`## Page N`). Pass the `<tmp-dir>` path explicitly across separate shell calls (shell variables do not persist across tool calls):

```bash
mktemp -d  # -> <tmp-dir>

uv run scripts/openalex_cli.py filter works \
  --search 'research question' --per-page 5 \
  --select id,display_name,publication_year,doi,type,best_oa_location

# Inspect a specific work (get works accepts a W-number, OpenAlex URL, or https://doi.org/<doi>):
uv run scripts/openalex_cli.py get works W2741809807 > "<tmp-dir>/work.json"

# download-pdf strictly requires an OpenAlex W-number (W...):
uv run scripts/openalex_cli.py download-pdf W2741809807 "<tmp-dir>/paper.pdf"

# Extract paged Markdown for selective reading:
uv run scripts/extract.py "<tmp-dir>/paper.pdf" --out "<tmp-dir>/paper.md"
```

- Always verify the extracted PDF's title/DOI against the OpenAlex record—OA links sometimes point to preprints or wrong editions.
- Remove `<tmp-dir>` once synthesis is complete.
- `OPENALEX_API_KEY` is optional for metadata and open-access fallback `pdf_url`s, and required for OpenAlex-hosted full text (`content.openalex.org`, $0.01/request); surface rate limits or paywalls rather than retrying blindly.

## Office docs, spreadsheets, and local files

`extract.py` converts `.pdf` (`## Page N`), `.pptx` (`## Slide N` + speaker notes), `.docx` (document headings + tables), `.xlsx` (`## Sheet <name>`, first 200 data rows), `.csv`/`.tsv` (first 200 data rows), `.md`, and `.txt` to Markdown on stdout or `--out`:

```bash
uv run scripts/extract.py slides.pptx --out "<tmp-dir>/slides.md"
```

- PDF extraction runs without OCR (`use_ocr=False`), so scanned/image-only PDFs fail with no extractable text.
- Remove `<tmp-dir>` once synthesis is complete.
- For paywalled papers or unhosted local files that you must keep for later re-verification, place the file in `<vault-path>/files/` (which is `.gitignore`d) and cite it with a relative link (`./files/paper.pdf`), optionally paired with the canonical DOI (`[DOI](https://doi.org/...) · [PDF](./files/paper.pdf)`). Similarly, for open-access papers, you can pair `[DOI](https://doi.org/...) · [PDF](<oa-pdf-url>)` in the footnote so readers get both a permanent identifier and one-click PDF access.

## Internal docs (Google Drive, GitLab, etc.)

Prefer reading internal docs directly via your configured MCP server or CLI (`glab`, Drive MCP) and citing their canonical URL (or commit-pinned permalink for GitLab files) with `(Section, accessed YYYY-MM-DD)`. Treat meeting notes and slide decks as records of decisions or summaries, not peer-reviewed findings.

## Read selectively and cite honestly

- Start with metadata, abstract, and headings (`rg -n '^#{1,6} |abstract|limitations' "<tmp-dir>/paper.md"`), then read only the relevant line ranges (`sed -n '1,60p' "<tmp-dir>/paper.md"`).
- Include methods and limitations when they affect a claim.
- **Paywall honesty:** If only the abstract was accessible, tag the footnote `(abstract-only)` and never state quantitative results or methodological details as verified full-text claims.
