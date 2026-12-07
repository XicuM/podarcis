# Sources and ephemeral ingestion

Podarcis treats sources as **ephemeral validation inputs**, not permanent copies in Git. Read via MCP or extract into a temporary directory, synthesize into `wiki/`, cite canonical URLs, and remove temporary files when done.

## Academic papers (OpenAlex + PDF extraction)

Use `openalex_cli.py` to search and fetch metadata/PDFs into a fresh temp directory, then `podarcis.py extract` to convert to paged Markdown (`## Page N`):

```bash
paper_tmp=$(mktemp -d)
uv run "$podarcis_skill/scripts/openalex_cli.py" filter works \
  --search 'research question' --per-page 5 \
  --select id,display_name,publication_year,doi,type,best_oa_location

# Inspect a specific work (use actual OpenAlex W-number or https://doi.org/<doi>):
uv run "$podarcis_skill/scripts/openalex_cli.py" get works W2741809807 > "$paper_tmp/work.json"
uv run "$podarcis_skill/scripts/openalex_cli.py" download-pdf W2741809807 "$paper_tmp/paper.pdf"

# Extract paged Markdown for selective reading:
uv run "$podarcis_skill/scripts/podarcis.py" extract "$paper_tmp/paper.pdf" --out "$paper_tmp/paper.md"
```

- Always verify the extracted PDF's title/DOI against the OpenAlex record—OA links sometimes point to preprints or wrong editions.
- Remove `"$paper_tmp"` once synthesis is complete.
- `OPENALEX_API_KEY` is optional for metadata and required for OpenAlex-hosted full text; surface rate limits or paywalls rather than retrying blindly.

## Office docs, spreadsheets, and local files

`podarcis.py extract` converts `.pdf` (`## Page N`), `.pptx` (`## Slide N` + speaker notes), `.docx` (document headings + tables), `.xlsx` (`## Sheet <name>`, first 200 rows), `.csv`/`.tsv`, `.md`, and `.txt` to Markdown on stdout or `--out`:

```bash
uv run "$podarcis_skill/scripts/podarcis.py" extract slides.pptx --out /tmp/slides.md
```

- For paywalled papers or unhosted local files that you must keep for later re-verification, place the file in `<vault>/files/` (which is `.gitignore`d) and cite it with a relative link (`../files/paper.pdf`).

## Internal docs (Google Drive, GitLab, etc.)

Prefer reading internal docs directly via your configured MCP server or CLI (`glab`, Drive MCP) and citing their canonical URL (or commit-pinned permalink for GitLab files) with `(Section, accessed YYYY-MM-DD)`. Treat meeting notes and slide decks as records of decisions or summaries, not peer-reviewed findings.

## Read selectively and cite honestly

- Start with metadata, abstract, and headings (`rg -n '^#{1,6} |abstract|limitations' "$paper_tmp/paper.md"`), then read only the relevant line ranges (`sed -n '1,60p'`).
- Include methods and limitations when they affect a claim.
- **Paywall honesty:** If only the abstract was accessible, tag the footnote `(abstract-only)` and never state quantitative results or methodological details as verified full-text claims.
