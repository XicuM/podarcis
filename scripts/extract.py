# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "pymupdf>=2.0", "pymupdf4llm>=2.0",
#   "python-docx>=1.1", "python-pptx>=1.0", "openpyxl>=3.1",
# ]
# ///
"""Extract citable Markdown from PDF, office, spreadsheet, and text files."""

import argparse
import contextlib
import csv
import itertools
import re
import sys
from pathlib import Path

VERSION = '0.4.1'
TABLE_ROWS = 200


def clean(text: str) -> str:
    """Strip control characters and normalize UTF-8 text."""
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)
    return text.encode('utf-8', errors='replace').decode('utf-8').strip()


def table(rows: list[list[object]]) -> str:
    """Render rows as a Markdown table whose first row is the header."""
    cell = lambda v: '' if v is None else ' '.join(str(v).split()).replace('|', '\\|')
    rows = [[cell(v) for v in row] for row in rows]
    rows = [row for row in rows if any(row)]
    if not rows:
        return ''
    width = max(len(row) for row in rows)
    rows = [row + [''] * (width - len(row)) for row in rows]
    lines = ['| ' + ' | '.join(rows[0]) + ' |', '|' + ' --- |' * width]
    return '\n'.join(lines + ['| ' + ' | '.join(row) + ' |' for row in rows[1:]])


def rows_section(rows: list[list[object]], total: int) -> str:
    """Render up to TABLE_ROWS data rows and note truncation if needed."""
    text = table(rows[: TABLE_ROWS + 1])
    if total > TABLE_ROWS + 1:
        text += (
            f'\n\n_First {TABLE_ROWS} of {total - 1} data rows;'
            ' see the original for the rest._'
        )
    return text


def extract_pdf(path: Path) -> str:
    """Extract paged Markdown from a PDF without OCR, marking where pictures were."""
    # Converter diagnostics must not corrupt stdout.
    with contextlib.redirect_stdout(sys.stderr):
        import pymupdf4llm

        pages = pymupdf4llm.to_markdown(str(path), use_ocr=False, page_chunks=True)
    parts = []
    for page in pages:
        number = page['metadata']['page_number']
        text = page['text']
        # Pictures (raster or vector plots) leave only blank lines; mark them in place.
        for box in sorted(page.get('page_boxes') or [], key=lambda b: b['pos'][0], reverse=True):
            if box['class'] == 'picture':
                start = box['pos'][0]
                text = f'{text[:start]}\n\n[Picture omitted: view with --render {number}]\n\n{text[start:]}'
        text = re.sub(r'\n\s*\n\s*\n+', '\n\n', clean(text))
        if text:
            parts.append(f'## Page {number}\n\n{text}')
    return '\n\n'.join(parts)


def render_page(path: Path, page: int, out: Path) -> None:
    """Render one PDF page to a PNG so agents can view its figures as an image."""
    import pymupdf

    with pymupdf.open(str(path.expanduser())) as doc:
        if not 1 <= page <= doc.page_count:
            raise ValueError(f'Page {page} is outside 1-{doc.page_count}.')
        doc[page - 1].get_pixmap(dpi=150).save(str(out.expanduser()))


def extract_docx(path: Path) -> str:
    """Extract headings, lists, paragraphs, and tables from a DOCX file."""
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    document = docx.Document(str(path))
    parts = []
    for child in document.element.body.iterchildren():
        if child.tag.endswith('}tbl'):
            rows = [[c.text for c in r.cells] for r in Table(child, document).rows]
            parts.append(table(rows))
            continue
        if not child.tag.endswith('}p'):
            continue
        paragraph = Paragraph(child, document)
        text = paragraph.text.strip()
        style = paragraph.style.name if paragraph.style is not None else ''
        level = re.fullmatch(r'Heading (\d)', style)
        if not text:
            continue
        if style == 'Title' or level:
            parts.append('#' * min(int(level[1]) + 1 if level else 2, 6) + ' ' + text)
        elif style.startswith('List'):
            parts.append(f'- {text}')
        else:
            parts.append(text)
    return '\n\n'.join(p for p in parts if p)


def extract_pptx(path: Path) -> str:
    """Extract slide titles, text, tables, and speaker notes from a PPTX file."""
    import pptx
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    slides = []
    for number, slide in enumerate(pptx.Presentation(str(path)).slides, 1):
        title = slide.shapes.title.text.strip() if slide.shapes.title is not None else ''
        parts = [f'## Slide {number}'] + ([f'**{title}**'] if title else [])
        for shape in slide.shapes:
            if shape == slide.shapes.title:
                continue
            if shape.has_text_frame and shape.text_frame.text.strip():
                parts.append(shape.text_frame.text.strip())
            elif getattr(shape, 'has_table', False) and shape.has_table:
                parts.append(table([[c.text for c in r.cells] for r in shape.table.rows]))
            elif shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                parts.append('[Picture omitted]')
        if (
            slide.has_notes_slide
            and slide.notes_slide.notes_text_frame is not None
            and slide.notes_slide.notes_text_frame.text.strip()
        ):
            notes = slide.notes_slide.notes_text_frame.text.strip()
            parts.append('Speaker notes:\n\n' + notes)
        slides.append('\n\n'.join(parts))
    return '\n\n'.join(slides)


def extract_xlsx(path: Path) -> str:
    """Extract sheets as Markdown tables from an XLSX workbook."""
    import openpyxl

    book = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    sheets = []
    for sheet in book.worksheets:
        it = (list(r) for r in sheet.iter_rows(values_only=True))
        rows = list(itertools.islice(it, TABLE_ROWS + 1))
        total = len(rows) + sum(1 for _ in it)
        sheets.append(f'## Sheet {sheet.title}\n\n' + rows_section(rows, total))
    book.close()
    return '\n\n'.join(sheets)


def extract_csv(path: Path) -> str:
    """Extract a CSV or TSV file as a Markdown table."""
    with path.open(encoding='utf-8', errors='replace', newline='') as stream:
        delimiter = '\t' if path.suffix.lower() == '.tsv' else ','
        it = csv.reader(stream, delimiter=delimiter)
        rows = list(itertools.islice(it, TABLE_ROWS + 1))
        total = len(rows) + sum(1 for _ in it)
    return rows_section(rows, total)


def extract_text(path: Path) -> str:
    """Read plain text or Markdown directly."""
    return path.read_text(encoding='utf-8', errors='replace')


EXTRACTORS = {
    '.pdf': extract_pdf,
    '.docx': extract_docx,
    '.pptx': extract_pptx,
    '.xlsx': extract_xlsx,
    '.csv': extract_csv,
    '.tsv': extract_csv,
    '.md': extract_text,
    '.txt': extract_text,
}


def extract_cmd(file_path: Path) -> str:
    """Extract citable Markdown text from a PDF, office doc, spreadsheet, or text."""
    path = file_path.expanduser()
    if not path.is_file():
        raise FileNotFoundError(f'No file at {path}.')
    extractor = EXTRACTORS.get(path.suffix.lower())
    if extractor is None:
        raise ValueError(f'Unsupported file type: {path.suffix or "(none)"}.')
    text = clean(extractor(path))
    if not text:
        hint = ' If it is scanned, view its pages with --render <page>.' if path.suffix.lower() == '.pdf' else ''
        raise ValueError(f'No text could be extracted from {path.name}.{hint}')
    return text


def _parse_pages(spec: str) -> list[int]:
    """Parse a page spec like '5', '3,5,7', or '2-4' into ordered unique page numbers."""
    pages: list[int] = []
    seen: set[int] = set()
    for token in spec.split(','):
        part = token.strip()
        if not part:
            raise ValueError(f'Invalid page specification: {spec!r}.')
        if '-' in part:
            bounds = part.split('-', 1)
            if not bounds[0].isdigit() or not bounds[1].isdigit():
                raise ValueError(f'Invalid page range: {part!r}.')
            start, end = int(bounds[0]), int(bounds[1])
            if start <= 0 or end < start:
                raise ValueError(f'Invalid page range: {part!r}.')
            nums = range(start, end + 1)
        else:
            if not part.isdigit() or int(part) <= 0:
                raise ValueError(f'Invalid page number: {part!r}.')
            nums = [int(part)]
        for n in nums:
            if n not in seen:
                seen.add(n)
                pages.append(n)
    return pages


def build_outline(text: str, preview_lines: int = 30) -> str:
    """Return a compact outline with line count, top non-empty preview, headings, and figure markers."""
    lines = text.splitlines()
    preview: list[str] = []
    markers: list[str] = []
    for idx, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped and len(preview) < preview_lines:
            preview.append(stripped[:200] + ('...' if len(stripped) > 200 else ''))
        if re.match(r'^#{1,6}\s+', line) or '[Picture omitted' in line:
            markers.append(f'L{idx}: {line}')
    out = [f'Total lines: {len(lines)}', '', f'## Preview (first {len(preview)} non-empty lines)']
    out.extend(preview or ['(none)'])
    out.extend(['', '## Headings & Figures'])
    out.extend(markers or ['(none)'])
    return '\n'.join(out)


def main() -> None:
    parser = argparse.ArgumentParser(prog='extract')
    parser.add_argument('--version', action='version', version=f'%(prog)s {VERSION}')
    parser.add_argument('file', type=Path, help='File to extract')
    parser.add_argument(
        '--out', type=Path, default=None, help='Write extracted Markdown (or single-page --render PNG) to this file'
    )
    parser.add_argument(
        '--out-dir', type=Path, default=None, help='Directory for multi-page --render PNGs (writes page_<N>.png)'
    )
    parser.add_argument(
        '--render',
        type=str,
        metavar='PAGES',
        help='Render PDF page(s) (e.g. 5, 3,5, or 2-4) to --out (single page) or --out-dir',
    )
    parser.add_argument(
        '--outline',
        action='store_true',
        help='Print a compact outline (preview, headings with line numbers, picture markers) to stdout',
    )
    args = parser.parse_args()
    try:
        if args.render is not None:
            pages = _parse_pages(args.render)
            if args.out_dir is not None:
                out_dir = args.out_dir.expanduser()
                out_dir.mkdir(parents=True, exist_ok=True)
                for p in pages:
                    dest = out_dir / f'page_{p}.png'
                    render_page(args.file, p, dest)
                    print(dest)
                return
            if len(pages) == 1 and args.out is not None:
                render_page(args.file, pages[0], args.out)
                return
            if len(pages) == 1:
                parser.error('--render requires --out <file.png> or --out-dir <dir>')
            parser.error('multi-page --render requires --out-dir <dir> (single page may use --out <file.png>)')
        text = extract_cmd(args.file) + '\n'
        if args.out:
            args.out.expanduser().write_text(text, encoding='utf-8')
            if args.outline:
                sys.stdout.write(build_outline(text) + '\n')
        else:
            sys.stdout.write(build_outline(text) + '\n' if args.outline else text)
    except Exception as error:
        parser.exit(1, f'{type(error).__name__}: {error}\n')


if __name__ == '__main__':
    main()
