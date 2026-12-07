# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "pyyaml>=6.0", "pymupdf>=2.0", "pymupdf4llm>=2.0",
#   "python-docx>=1.1", "python-pptx>=1.0", "openpyxl>=3.1",
# ]
# ///
"""Manage Podarcis OKF vaults: list vaults, index wiki pages, check invariants, and extract sources."""

import argparse
import contextlib
import csv
import datetime
import json
import os
import re
import sys
import urllib.parse
from pathlib import Path

import yaml

VERSION = '0.1.0'
RESERVED = {'index.md', 'log.md', 'README.md', 'AGENTS.md'}
TABLE_ROWS = 200
FENCE_RE = re.compile(r'^(`{3,}|~{3,})')
FOOTNOTE_DEF_RE = re.compile(r'^\[\^([A-Za-z0-9_-]+)\]:[ \t]*(.*)$')
FOOTNOTE_REF_RE = re.compile(r'\[\^([A-Za-z0-9_-]+)\](?!:)')
LINK_RE = re.compile(r'(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)')
HEADING_RE = re.compile(r'^(#{1,6})\s+(.*?)\s*#*\s*$')
PAPER_URL_RE = re.compile(r'https?://(?:dx\.)?(?:doi\.org|openalex\.org|arxiv\.org|pubmed\.ncbi\.nlm\.nih\.gov)/', re.I)
URL_RE = re.compile(r'https?://\S+|\[[^\]]+\]\([^)]+\)')


def default_registry() -> Path:
    return Path(os.environ.get('PODARCIS_VAULTS', '~/.config/podarcis/vaults.yaml')).expanduser()


def load_registry(registry_path: Path) -> dict[str, dict[str, str]]:
    """Load vault registry YAML into {name: {'path': ..., 'description': ...}}."""
    if not registry_path.is_file():
        return {}
    raw = yaml.safe_load(registry_path.read_text(encoding='utf-8'))
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(f'Registry at {registry_path} must be a YAML mapping.')
    entries: dict[str, dict[str, str]] = {}
    for name, val in raw.items():
        if isinstance(val, str):
            entries[str(name)] = {'path': val, 'description': ''}
        elif isinstance(val, dict) and isinstance(val.get('path'), str):
            entries[str(name)] = {'path': val['path'], 'description': str(val.get('description') or '')}
        else:
            raise ValueError(f'Invalid registry entry for {name!r}.')
    return entries


def resolve_vault(target: str, registry_path: Path) -> Path:
    """Resolve a registered vault name or filesystem path to an expanded Path."""
    entries = load_registry(registry_path)
    if target in entries:
        return Path(entries[target]['path']).expanduser().resolve()
    return Path(target).expanduser().resolve()


def wiki_dir(vault: Path) -> Path:
    """Return vault/wiki if it exists, otherwise vault itself."""
    candidate = vault / 'wiki'
    return candidate if candidate.is_dir() else vault


def read_front_matter(path: Path) -> tuple[dict | None, bool, int]:
    """Stream lines only until the closing '---' to parse YAML frontmatter."""
    with path.open(encoding='utf-8', errors='replace') as stream:
        first = stream.readline()
        if first.rstrip('\r\n') != '---':
            return None, False, 0
        yaml_lines: list[str] = []
        line_no = 1
        closed = False
        for line in stream:
            line_no += 1
            if line.rstrip('\r\n') == '---':
                closed = True
                break
            yaml_lines.append(line)
        if not closed:
            return None, False, 0
    try:
        data = yaml.safe_load(''.join(yaml_lines))
    except yaml.YAMLError:
        return None, True, line_no
    if not isinstance(data, dict):
        return None, True, line_no
    return data, True, line_no


def iter_markdown_files(root: Path) -> list[Path]:
    """Return all non-hidden .md files under root, sorted by relative path."""
    files: list[Path] = []
    for path in root.rglob('*.md'):
        rel_parts = path.relative_to(root).parts
        if any(part.startswith('.') for part in rel_parts):
            continue
        files.append(path)
    return sorted(files, key=lambda p: p.relative_to(root).as_posix())


def strip_fences(lines: list[str]) -> list[tuple[int, str]]:
    """Return (1-based line_number, line_text) pairs outside fenced code blocks."""
    out: list[tuple[int, str]] = []
    fence: str | None = None
    for idx, line in enumerate(lines, 1):
        m = FENCE_RE.match(line)
        if m:
            marker = m.group(1)[0]
            if fence is None:
                fence = marker
            elif fence == marker:
                fence = None
            continue
        if fence is None:
            out.append((idx, line))
    return out


def slugify(heading: str) -> str:
    """GitHub-style heading slug."""
    text = heading.strip().lower()
    text = re.sub(r'[^\w\s-]', '', text)
    text = re.sub(r'\s+', '-', text)
    return text


def extract_headings(body_lines: list[tuple[int, str]]) -> set[str]:
    """Return all GitHub-style heading slugs in a file, including duplicate suffixes."""
    slugs: set[str] = set()
    counts: dict[str, int] = {}
    for _, line in body_lines:
        m = HEADING_RE.match(line)
        if not m:
            continue
        base = slugify(m.group(2))
        if base in counts:
            counts[base] += 1
            slugs.add(f'{base}-{counts[base]}')
        else:
            counts[base] = 0
            slugs.add(base)
    return slugs


def vaults_cmd(registry_path: Path) -> list[dict[str, object]]:
    """List registered vaults and their local existence."""
    entries = load_registry(registry_path)
    result = []
    for name, info in entries.items():
        path = Path(info['path']).expanduser()
        result.append({
            'name': name,
            'path': str(path),
            'description': info['description'],
            'exists': path.is_dir(),
            'has_wiki': (path / 'wiki').is_dir(),
        })
    return result


def index_cmd(vault: Path) -> list[dict[str, str]]:
    """Index all concept pages in the vault's wiki."""
    if not vault.is_dir():
        raise FileNotFoundError(f'Vault directory not found: {vault}.')
    wdir = wiki_dir(vault)
    items: list[dict[str, str]] = []
    for path in iter_markdown_files(wdir):
        if path.name in RESERVED:
            continue
        meta, has_fm, body_start = read_front_matter(path)
        meta = meta or {}
        rel = path.relative_to(wdir).as_posix()
        title = str(meta.get('title') or path.stem.replace('_', ' '))
        desc = str(meta.get('description') or '').strip()
        if not desc:
            lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
            for _, line in strip_fences(lines[body_start if has_fm else 0:]):
                stripped = line.strip()
                if stripped and not stripped.startswith('#') and not FOOTNOTE_DEF_RE.match(stripped):
                    desc = stripped[:160]
                    break
        items.append({
            'path': rel,
            'type': str(meta.get('type') or ''),
            'title': title,
            'description': desc,
        })
    return items


def check_cmd(
    vault: Path, max_lines: int = 200, max_sections: int = 5
) -> dict[str, object]:
    """Validate OKF conformance, citations, relative links, anchors, and Wikipedia-style health."""
    if not vault.is_dir():
        raise FileNotFoundError(f'Vault directory not found: {vault}.')
    wdir = wiki_dir(vault)
    all_md = iter_markdown_files(wdir)
    errors: list[dict[str, object]] = []
    warnings: list[dict[str, object]] = []
    abstract_only: list[dict[str, str]] = []

    if not (wdir / 'index.md').is_file():
        warnings.append({'code': 'missing_index', 'page': 'index.md', 'message': 'Missing wiki index.md.'})

    # Precompute headings and body lines for all markdown files so anchor checks are O(1).
    parsed: dict[Path, tuple[dict | None, bool, int, list[str], list[tuple[int, str]], set[str]]] = {}
    for path in all_md:
        meta, has_fm, body_start = read_front_matter(path)
        lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
        body_raw = lines[body_start if has_fm else 0:]
        body = strip_fences([(body_start if has_fm else 0) + i + 1 for i in range(len(body_raw))] if False else body_raw)
        # Adjust line numbers to 1-based file line numbers.
        offset = body_start if has_fm else 0
        body_numbered = [(offset + ln, text) for ln, text in body]
        headings = extract_headings(body_numbered)
        parsed[path] = (meta, has_fm, body_start, lines, body_numbered, headings)

    concept_paths = [p for p in all_md if p.name not in RESERVED]
    incoming: dict[Path, set[Path]] = {p: set() for p in concept_paths}
    outgoing: dict[Path, set[Path]] = {p: set() for p in concept_paths}
    today = datetime.date.today()

    for path in all_md:
        rel = path.relative_to(wdir).as_posix()
        meta, has_fm, _, lines, body_numbered, headings = parsed[path]
        is_reserved = path.name in RESERVED

        if not is_reserved:
            if not has_fm:
                errors.append({'code': 'frontmatter_missing', 'page': rel, 'message': 'Missing YAML frontmatter.'})
            elif meta is None:
                errors.append({'code': 'frontmatter_invalid', 'page': rel, 'message': 'Invalid YAML frontmatter.'})
            else:
                ptype = meta.get('type')
                if not isinstance(ptype, str) or not ptype.strip():
                    errors.append({'code': 'missing_type', 'page': rel, 'message': 'OKF frontmatter requires non-empty type.'})
                if not str(meta.get('title') or '').strip():
                    warnings.append({'code': 'missing_title', 'page': rel, 'message': 'Frontmatter lacks title.'})
                if not str(meta.get('description') or '').strip():
                    warnings.append({'code': 'missing_description', 'page': rel, 'message': 'Frontmatter lacks description.'})
                stale_after = meta.get('stale_after')
                if stale_after is not None:
                    try:
                        exp = stale_after if isinstance(stale_after, datetime.date) else datetime.date.fromisoformat(str(stale_after))
                        if exp < today:
                            warnings.append({'code': 'stale_after_expired', 'page': rel, 'message': f'stale_after {exp.isoformat()} has passed.'})
                    except ValueError:
                        warnings.append({'code': 'invalid_stale_after', 'page': rel, 'message': f'Invalid stale_after date: {stale_after}.'})

            if len(lines) > max_lines:
                warnings.append({'code': 'page_too_long', 'page': rel, 'message': f'{len(lines)} lines exceeds {max_lines}.'})

            h2_lines = [(ln, text) for ln, text in body_numbered if re.match(r'^##\s+', text)]
            if len(h2_lines) >= max_sections:
                warnings.append({'code': 'too_many_sections', 'page': rel, 'message': f'{len(h2_lines)} sections (>= {max_sections}).'})

            if h2_lines:
                first_h2 = h2_lines[0][0]
                has_lead = any(
                    text.strip() and not text.strip().startswith('#') and not FOOTNOTE_DEF_RE.match(text.strip())
                    for ln, text in body_numbered if ln < first_h2
                )
                if not has_lead:
                    warnings.append({'code': 'missing_lead', 'page': rel, 'message': 'Has ## sections without an opening lead paragraph.'})

        # Parse footnotes and relative links across body lines.
        defs: dict[str, tuple[int, str]] = {}
        refs: set[str] = set()
        section_refs: list[set[str]] = []
        current_sec_refs: set[str] | None = None

        for ln, text in body_numbered:
            if not is_reserved and re.match(r'^##\s+', text):
                current_sec_refs = set()
                section_refs.append(current_sec_refs)

            fdef = FOOTNOTE_DEF_RE.match(text)
            if fdef:
                fid, fbody = fdef.group(1), fdef.group(2)
                defs[fid] = (ln, fbody)
                if not is_reserved:
                    if not URL_RE.search(fbody):
                        warnings.append({'code': 'footnote_no_link', 'page': rel, 'line': ln, 'message': f'Footnote [^{fid}] has no link or URL.'})
                    if PAPER_URL_RE.search(fbody) and not re.search(r'\b(full-text|abstract-only)\b', fbody, re.I):
                        warnings.append({'code': 'paper_missing_coverage', 'page': rel, 'line': ln, 'message': f'Paper footnote [^{fid}] lacks full-text or abstract-only tag.'})
                    if re.search(r'\babstract-only\b', fbody, re.I):
                        abstract_only.append({'page': rel, 'id': fid})
            else:
                for fid in FOOTNOTE_REF_RE.findall(text):
                    refs.add(fid)
                    if current_sec_refs is not None:
                        current_sec_refs.add(fid)

            for raw_target in LINK_RE.findall(text):
                target = urllib.parse.unquote(raw_target)
                if re.match(r'^(?:https?://|mailto:|data:)', target, re.I):
                    continue
                if target.startswith('#'):
                    slug = target[1:]
                    if slug and slug not in headings:
                        errors.append({'code': 'broken_anchor', 'page': rel, 'line': ln, 'message': f'Broken anchor #{slug}.'})
                    continue
                file_part, _, frag = target.partition('#')
                resolved = (path.parent / file_part).resolve()
                if not resolved.exists():
                    errors.append({'code': 'broken_link', 'page': rel, 'line': ln, 'message': f'Broken link {raw_target}.'})
                    continue
                if resolved in incoming and resolved != path:
                    incoming[resolved].add(path)
                    if path in outgoing:
                        outgoing[path].add(resolved)
                if frag and resolved.suffix.lower() == '.md':
                    target_headings = parsed[resolved][5] if resolved in parsed else set()
                    if frag not in target_headings:
                        errors.append({'code': 'broken_anchor', 'page': rel, 'line': ln, 'message': f'Broken anchor {raw_target}.'})

        for fid in sorted(refs - defs.keys()):
            errors.append({'code': 'footnote_undefined', 'page': rel, 'message': f'Undefined footnote [^{fid}].'})
        for fid in sorted(defs.keys() - refs):
            errors.append({'code': 'footnote_unused', 'page': rel, 'line': defs[fid][0], 'message': f'Unused footnote [^{fid}].'})

        if not is_reserved:
            substantial = [s for s in section_refs if len(s) >= 2]
            if len(substantial) >= 2 and any(s1.isdisjoint(s2) for i, s1 in enumerate(substantial) for s2 in substantial[i + 1:]):
                warnings.append({'code': 'disjoint_citations', 'page': rel, 'message': 'Sections cite disjoint footnote sets; page may cover multiple concepts.'})

    if len(concept_paths) >= 3:
        for p in concept_paths:
            if not incoming[p]:
                warnings.append({'code': 'orphan_page', 'page': p.relative_to(wdir).as_posix(), 'message': 'No incoming links from other pages or index.md.'})
    if len(concept_paths) >= 10:
        for p in concept_paths:
            if not outgoing[p]:
                warnings.append({'code': 'dead_end_page', 'page': p.relative_to(wdir).as_posix(), 'message': 'No outgoing links to other wiki pages.'})

    return {
        'ok': len(errors) == 0,
        'errors': errors,
        'warnings': warnings,
        'stats': {'pages': len(concept_paths), 'abstract_only': abstract_only},
    }


def clean(text: str) -> str:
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
    text = table(rows[: TABLE_ROWS + 1])
    if total > TABLE_ROWS + 1:
        text += f'\n\n_First {TABLE_ROWS} of {total - 1} data rows; see the original for the rest._'
    return text


def extract_pdf(path: Path) -> str:
    # Converter diagnostics must not corrupt stdout.
    with contextlib.redirect_stdout(sys.stderr):
        import pymupdf4llm

        pages = pymupdf4llm.to_markdown(str(path), use_ocr=False, page_chunks=True)
    return '\n\n'.join(
        f'## Page {page["metadata"]["page_number"]}\n\n{clean(page["text"])}'
        for page in pages if clean(page['text'])
    )


def extract_docx(path: Path) -> str:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    document = docx.Document(str(path))
    parts = []
    for child in document.element.body.iterchildren():
        if child.tag.endswith('}tbl'):
            parts.append(table([[c.text for c in r.cells] for r in Table(child, document).rows]))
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
    import pptx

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
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
            parts.append('Speaker notes:\n\n' + slide.notes_slide.notes_text_frame.text.strip())
        slides.append('\n\n'.join(parts))
    return '\n\n'.join(slides)


def extract_xlsx(path: Path) -> str:
    import openpyxl

    book = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    sheets = []
    for sheet in book.worksheets:
        rows = [list(r) for r in sheet.iter_rows(values_only=True)]
        sheets.append(f'## Sheet {sheet.title}\n\n' + rows_section(rows, len(rows)))
    book.close()
    return '\n\n'.join(sheets)


def extract_csv(path: Path) -> str:
    with path.open(encoding='utf-8', errors='replace', newline='') as stream:
        rows = list(csv.reader(stream, delimiter='\t' if path.suffix.lower() == '.tsv' else ','))
    return rows_section(rows, len(rows))


def extract_text(path: Path) -> str:
    return path.read_text(encoding='utf-8', errors='replace')


EXTRACTORS = {
    '.pdf': extract_pdf, '.docx': extract_docx, '.pptx': extract_pptx, '.xlsx': extract_xlsx,
    '.csv': extract_csv, '.tsv': extract_csv, '.md': extract_text, '.txt': extract_text,
}


def extract_cmd(file_path: Path) -> str:
    """Extract citable Markdown text from a PDF, office document, spreadsheet, or text file."""
    path = file_path.expanduser()
    if not path.is_file():
        raise FileNotFoundError(f'No file at {path}.')
    extractor = EXTRACTORS.get(path.suffix.lower())
    if extractor is None:
        raise ValueError(f'Unsupported file type: {path.suffix or "(none)"}.')
    text = clean(extractor(path))
    if not text:
        raise ValueError(f'No text could be extracted from {path.name}.')
    return text


def main() -> None:
    parser = argparse.ArgumentParser(prog='podarcis')
    parser.add_argument('--version', action='version', version=f'%(prog)s {VERSION}')
    commands = parser.add_subparsers(dest='command', required=True)

    p_vaults = commands.add_parser('vaults', help='List registered vaults')
    p_vaults.add_argument('--registry', type=Path, default=None, help='Vaults registry YAML path')

    p_index = commands.add_parser('index', help='List wiki concept pages')
    p_index.add_argument('vault', help='Registered vault name or path')
    p_index.add_argument('--registry', type=Path, default=None)
    p_index.add_argument('--text', action='store_true', help='Print one-line-per-page text summary')

    p_check = commands.add_parser('check', help='Validate OKF format, links, anchors, and footnotes')
    p_check.add_argument('vault', help='Registered vault name or path')
    p_check.add_argument('--registry', type=Path, default=None)
    p_check.add_argument('--max-lines', type=int, default=200)
    p_check.add_argument('--max-sections', type=int, default=5)

    p_extract = commands.add_parser('extract', help='Extract citable Markdown from a file')
    p_extract.add_argument('file', type=Path)
    p_extract.add_argument('--out', type=Path, default=None, help='Write extracted Markdown to this file')

    args = parser.parse_args()
    try:
        if args.command == 'vaults':
            reg = args.registry.expanduser() if args.registry else default_registry()
            print(json.dumps(vaults_cmd(reg), ensure_ascii=False, indent=2))
        elif args.command == 'index':
            reg = args.registry.expanduser() if args.registry else default_registry()
            items = index_cmd(resolve_vault(args.vault, reg))
            if args.text:
                for item in items:
                    print(f'{item["path"]} — [{item["type"] or "?"}] {item["title"]}: {item["description"]}')
            else:
                print(json.dumps(items, ensure_ascii=False, indent=2))
        elif args.command == 'check':
            reg = args.registry.expanduser() if args.registry else default_registry()
            report = check_cmd(resolve_vault(args.vault, reg), args.max_lines, args.max_sections)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            if not report['ok']:
                sys.exit(1)
        elif args.command == 'extract':
            text = extract_cmd(args.file) + '\n'
            if args.out:
                args.out.expanduser().write_text(text, encoding='utf-8')
            else:
                sys.stdout.write(text)
    except Exception as error:
        parser.exit(1, f'{type(error).__name__}: {error}\n')


if __name__ == '__main__':
    main()
