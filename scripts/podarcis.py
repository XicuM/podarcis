# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Manage Podarcis OKF vaults: setup, list vaults, index wiki pages, and check."""

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

import yaml

VERSION = '0.1.0'
RESERVED = {'index.md', '_index.md', 'log.md', 'README.md', 'AGENTS.md'}
FENCE_RE = re.compile(r'^[ \t]*(`{3,}|~{3,})(.*)$')
FOOTNOTE_DEF_RE = re.compile(r'^\[\^([A-Za-z0-9_-]+)\]:[ \t]*(.*)$')
FOOTNOTE_REF_RE = re.compile(r'\[\^([A-Za-z0-9_-]+)\]')
LINK_RE = re.compile(r'(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)')
HEADING_RE = re.compile(r'^(#{1,6})\s+(.*?)\s*#*\s*$')
PAPER_URL_RE = re.compile(r'https?://(?:dx\.)?(?:doi\.org|openalex\.org|arxiv\.org|pubmed\.ncbi\.nlm\.nih\.gov)/', re.I)
URL_RE = re.compile(r'https?://\S+|\[[^\]]+\]\([^)]+\)')
HTTP_URL_RE = re.compile(r'https?://[^\s)>\]]+', re.I)


def default_registry() -> Path:
    return Path(os.environ.get('PODARCIS_VAULTS', '~/.config/podarcis/vaults.yaml')).expanduser()


def default_config() -> Path:
    return Path(os.environ.get('PODARCIS_CONFIG', '~/.config/podarcis/config.yaml')).expanduser()


def load_config(config_path: Path, vault: Path | None = None) -> dict[str, object]:
    """Load user defaults and optional per-vault podarcis.yaml overrides."""
    cfg: dict[str, object] = {
        'max_lines': 200,
        'max_sections': 5,
        'max_pages_per_dir': 10,
        'allow_internet_search': True,
        'allowed_domains': [],
    }
    paths = [config_path]
    if vault is not None:
        paths.append(vault / 'podarcis.yaml')
    for path in paths:
        if not path.is_file():
            continue
        raw = yaml.safe_load(path.read_text(encoding='utf-8'))
        if raw is None:
            continue
        if not isinstance(raw, dict):
            raise ValueError(f'Config at {path} must be a YAML mapping.')
        for key in ('max_lines', 'max_sections', 'max_pages_per_dir'):
            if key in raw and raw[key] is not None:
                cfg[key] = int(raw[key])
        if 'allow_internet_search' in raw and raw['allow_internet_search'] is not None:
            cfg['allow_internet_search'] = bool(raw['allow_internet_search'])
        if 'allowed_domains' in raw and raw['allowed_domains'] is not None:
            domains = raw['allowed_domains']
            if not isinstance(domains, list):
                raise ValueError(f'allowed_domains in {path} must be a YAML list.')
            cfg['allowed_domains'] = [str(d).strip().lower().lstrip('.') for d in domains if str(d).strip()]
    return cfg


def load_registry(registry_path: Path) -> dict[str, dict[str, object]]:
    """Load vault registry YAML into {name: {'path': ..., 'description': ..., 'read_only': ...}}."""
    if not registry_path.is_file():
        return {}
    raw = yaml.safe_load(registry_path.read_text(encoding='utf-8'))
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(f'Registry at {registry_path} must be a YAML mapping.')
    entries: dict[str, dict[str, object]] = {}
    for name, val in raw.items():
        if isinstance(val, str):
            entries[str(name)] = {'path': val, 'description': '', 'read_only': False}
        elif isinstance(val, dict) and isinstance(val.get('path'), str):
            entries[str(name)] = {
                'path': val['path'],
                'description': str(val.get('description') or ''),
                'read_only': bool(val.get('read_only', False)),
            }
        else:
            raise ValueError(f'Invalid registry entry for {name!r}.')
    return entries


def resolve_vault(target: str, registry_path: Path) -> Path:
    """Resolve a registered vault name or filesystem path to an expanded Path."""
    entries = load_registry(registry_path)
    if target in entries:
        return Path(entries[target]['path']).expanduser().resolve()
    return Path(target).expanduser().resolve()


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
        if any(part.startswith('.') for part in rel_parts) or rel_parts[0] == 'files':
            continue
        files.append(path)
    return sorted(files, key=lambda p: p.relative_to(root).as_posix())


def strip_fences(lines: list[str]) -> list[tuple[int, str]]:
    """Return (1-based line_number, line_text) pairs outside fenced code blocks."""
    out: list[tuple[int, str]] = []
    fence: tuple[str, int] | None = None
    for idx, line in enumerate(lines, 1):
        m = FENCE_RE.match(line)
        if m:
            marker, length, rest = m.group(1)[0], len(m.group(1)), m.group(2)
            if fence is None:
                fence = (marker, length)
                continue
            if marker == fence[0] and length >= fence[1] and not rest.strip():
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
            'read_only': bool(info['read_only']),
            'exists': path.is_dir(),
        })
    return result


def setup_cmd(
    path: Path,
    registry_path: Path,
    name: str | None = None,
    description: str | None = None,
    clone_url: str | None = None,
    init_git: bool = True,
    read_only: bool = False,
) -> dict[str, object]:
    """Create, clone, or register a Podarcis vault and update vaults.yaml."""
    vault_path = path.expanduser().resolve()
    slug = (
        name
        or re.sub(r'[^a-z0-9]+', '-', vault_path.name.lower()).strip('-')
        or 'vault'
    )
    entries = load_registry(registry_path)
    if slug in entries and Path(entries[slug]['path']).expanduser().resolve() != vault_path:
        raise ValueError(
            f'Vault name {slug!r} is already registered to {entries[slug]["path"]}; pass --name to choose another.'
        )
    existing_desc = entries.get(slug, {}).get('description', '')
    desc = description if description is not None else (existing_desc or f'{vault_path.name} wiki')

    if clone_url:
        if vault_path.exists() and any(vault_path.iterdir()):
            raise FileExistsError(
                f'Destination already exists and is not empty: {vault_path}.'
            )
        vault_path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(['git', 'clone', clone_url, str(vault_path)], check=True)
        mode = 'cloned'
    elif vault_path.exists() and any(vault_path.iterdir()):
        mode = 'registered'
    else:
        vault_path.mkdir(parents=True, exist_ok=True)
        (vault_path / 'index.md').write_text(
            f'# {vault_path.name}\n', encoding='utf-8'
        )
        (vault_path / '.gitignore').write_text('files/\n', encoding='utf-8')
        if init_git and not (vault_path / '.git').exists():
            subprocess.run(['git', 'init', '-q', str(vault_path)], check=True)
        mode = 'created'

    home = Path.home().resolve()
    stored_path = (
        '~/' + vault_path.relative_to(home).as_posix()
        if vault_path.is_relative_to(home)
        else str(vault_path)
    )
    entries[slug] = {'path': stored_path, 'description': desc, 'read_only': read_only}
    serialized = {
        k: (
            {'path': v['path'], 'description': v['description'], 'read_only': True}
            if v.get('read_only')
            else {'path': v['path'], 'description': v['description']}
        )
        for k, v in entries.items()
    }
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    registry_path.write_text(
        yaml.safe_dump(serialized, sort_keys=False, allow_unicode=True),
        encoding='utf-8',
    )
    return {
        'name': slug,
        'path': str(vault_path),
        'description': desc,
        'read_only': read_only,
        'mode': mode,
        'registry': str(registry_path),
    }


def index_cmd(vault: Path) -> list[dict[str, str]]:
    """Index all concept pages in the vault's wiki."""
    if not vault.is_dir():
        raise FileNotFoundError(f'Vault directory not found: {vault}.')
    items: list[dict[str, str]] = []
    for path in iter_markdown_files(vault):
        if path.name in RESERVED:
            continue
        meta, has_fm, body_start = read_front_matter(path)
        meta = meta or {}
        rel = path.relative_to(vault).as_posix()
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


def _probe_url(url: str, timeout: float = 5.0) -> str | None:
    """Return a short failure reason if url is unreachable or returns HTTP >= 400, else None."""
    headers = {'User-Agent': f'podarcis-check/{VERSION}'}
    for method in ('HEAD', 'GET'):
        req = urllib.request.Request(url, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout):
                return None
        except urllib.error.HTTPError as err:
            if method == 'HEAD' and err.code in (400, 403, 405, 501):
                continue
            return f'returned HTTP {err.code}'
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            reason = getattr(err, 'reason', err)
            return f'unreachable ({reason})'
    return None


def check_cmd(
    vault: Path,
    max_lines: int = 200,
    max_sections: int = 5,
    allowed_domains: list[str] | None = None,
    check_urls: bool = False,
    max_pages_per_dir: int = 10,
) -> dict[str, object]:
    """Validate OKF conformance, citations, relative links, anchors, and Wikipedia-style health."""
    if not vault.is_dir():
        raise FileNotFoundError(f'Vault directory not found: {vault}.')
    domains = [d.strip().lower().lstrip('.') for d in (allowed_domains or []) if d.strip()]
    all_md = [p for p in iter_markdown_files(vault) if p.name not in {'AGENTS.md', 'README.md'}]
    errors: list[dict[str, object]] = []
    warnings: list[dict[str, object]] = []
    abstract_only: list[dict[str, str]] = []

    required_index_dirs: set[Path] = {vault}
    for p in all_md:
        cur = p.parent
        while cur != vault and cur.is_relative_to(vault):
            required_index_dirs.add(cur)
            cur = cur.parent
    for d in sorted(required_index_dirs, key=lambda p: p.relative_to(vault).as_posix()):
        if not (d / 'index.md').is_file():
            idx_rel = (d / 'index.md').relative_to(vault).as_posix()
            msg = 'Missing wiki index.md.' if d == vault else f'Missing subfolder index.md for {d.relative_to(vault).as_posix()}/.'
            warnings.append({'code': 'missing_index', 'page': idx_rel, 'message': msg})

    # Precompute headings and body lines for all markdown files so anchor checks are O(1).
    parsed: dict[Path, tuple[dict | None, bool, int, list[str], list[tuple[int, str]], set[str]]] = {}
    for path in all_md:
        meta, has_fm, body_start = read_front_matter(path)
        lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
        body_raw = lines[body_start if has_fm else 0:]
        body = strip_fences(body_raw)
        # Adjust line numbers to 1-based file line numbers.
        offset = body_start if has_fm else 0
        body_numbered = [(offset + ln, text) for ln, text in body]
        headings = extract_headings(body_numbered)
        parsed[path] = (meta, has_fm, body_start, lines, body_numbered, headings)

    concept_paths = [p for p in all_md if p.name not in RESERVED]
    dir_counts: Counter[Path] = Counter(p.parent for p in concept_paths)
    for d in sorted(dir_counts, key=lambda p: p.relative_to(vault).as_posix()):
        count = dir_counts[d]
        if count > max_pages_per_dir:
            idx_rel = (d / 'index.md').relative_to(vault).as_posix()
            label = 'root folder' if d == vault else f'folder {d.relative_to(vault).as_posix()}/'
            warnings.append({
                'code': 'folder_too_crowded',
                'page': idx_rel,
                'message': f'{count} concept pages in {label} exceeds {max_pages_per_dir}; group related pages into subfolders with their own index.md.',
            })

    sub_index_paths = [p for p in all_md if p.name == 'index.md' and p.parent != vault]
    incoming: dict[Path, set[Path]] = {p: set() for p in (*concept_paths, *sub_index_paths)}
    outgoing: dict[Path, set[Path]] = {p: set() for p in concept_paths}
    url_occurrences: list[tuple[str, int, str, str]] = []
    today = datetime.date.today()

    for path in all_md:
        rel = path.relative_to(vault).as_posix()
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
                        if isinstance(stale_after, datetime.datetime):
                            exp = stale_after.date()
                        elif isinstance(stale_after, datetime.date):
                            exp = stale_after
                        else:
                            exp = datetime.date.fromisoformat(str(stale_after))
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

            plain = re.sub(r'`[^`]+`', '', text)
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
                    if domains:
                        for raw_url in HTTP_URL_RE.findall(fbody):
                            url = raw_url.rstrip('.,;:')
                            host = (urllib.parse.urlparse(url).hostname or '').lower()
                            if host and not any(host == d or host.endswith(f'.{d}') for d in domains):
                                warnings.append({
                                    'code': 'disallowed_domain',
                                    'page': rel,
                                    'line': ln,
                                    'message': f'Footnote [^{fid}] URL host {host!r} is not in allowed_domains.',
                                })
                    if check_urls:
                        for raw_url in HTTP_URL_RE.findall(fbody):
                            url_occurrences.append((rel, ln, fid, raw_url.rstrip('.,;:')))
            else:
                for fid in FOOTNOTE_REF_RE.findall(plain):
                    refs.add(fid)
                    if current_sec_refs is not None:
                        current_sec_refs.add(fid)

            for raw_target in LINK_RE.findall(plain):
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
                link_target = (resolved / 'index.md') if (resolved.is_dir() and (resolved / 'index.md') in incoming) else resolved
                if link_target in incoming and link_target != path:
                    incoming[link_target].add(path)
                    if path in outgoing:
                        outgoing[path].add(link_target)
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
                warnings.append({'code': 'orphan_page', 'page': p.relative_to(vault).as_posix(), 'message': 'No incoming links from other pages or index.md.'})
    for p in sub_index_paths:
        if not any(not src.is_relative_to(p.parent) for src in incoming[p]):
            warnings.append({
                'code': 'orphan_page',
                'page': p.relative_to(vault).as_posix(),
                'message': 'Subfolder index.md has no incoming links from outside its folder.',
            })
    if len(concept_paths) >= 10:
        for p in concept_paths:
            if not outgoing[p]:
                warnings.append({'code': 'dead_end_page', 'page': p.relative_to(vault).as_posix(), 'message': 'No outgoing links to other wiki pages.'})

    if check_urls and url_occurrences:
        probe_cache: dict[str, str | None] = {}
        for rel, ln, fid, url in url_occurrences:
            if url not in probe_cache:
                probe_cache[url] = _probe_url(url)
            reason = probe_cache[url]
            if reason is not None:
                warnings.append({
                    'code': 'broken_url',
                    'page': rel,
                    'line': ln,
                    'message': f'Footnote [^{fid}] URL {reason}: {url}',
                })

    return {
        'ok': len(errors) == 0,
        'errors': errors,
        'warnings': warnings,
        'stats': {'pages': len(concept_paths), 'abstract_only': abstract_only},
    }


def main() -> None:
    parser = argparse.ArgumentParser(prog='podarcis')
    parser.add_argument('--version', action='version', version=f'%(prog)s {VERSION}')
    commands = parser.add_subparsers(dest='command', required=True)

    p_vaults = commands.add_parser('vaults', help='List registered vaults')
    p_vaults.add_argument('--registry', type=Path, default=None, help='Vaults registry YAML path')

    p_setup = commands.add_parser('setup', help='Create, clone, or register a vault in one step')
    p_setup.add_argument('path', type=Path, help='Local directory for the vault')
    p_setup.add_argument('--name', default=None, help='Short vault slug (defaults to slugified folder name)')
    p_setup.add_argument('--description', default=None, help='One-line vault description')
    p_setup.add_argument('--clone', dest='clone_url', default=None, help='Git URL to clone into path')
    p_setup.add_argument('--registry', type=Path, default=None, help='Vaults registry YAML path')
    p_setup.add_argument('--no-git', action='store_true', help='Skip git init for newly created vaults')
    p_setup.add_argument(
        '--read-only',
        action='store_true',
        help='Register the vault as read-only (agent may pull and read, but not edit or push)',
    )

    p_index = commands.add_parser('index', help='List wiki concept pages')
    p_index.add_argument('vault', help='Registered vault name or path')
    p_index.add_argument('--registry', type=Path, default=None)
    p_index.add_argument('--text', action='store_true', help='Print one-line-per-page text summary')

    p_check = commands.add_parser('check', help='Validate OKF format, links, anchors, and footnotes')
    p_check.add_argument('vault', help='Registered vault name or path')
    p_check.add_argument('--registry', type=Path, default=None)
    p_check.add_argument('--config', type=Path, default=None, help='User config YAML path')
    p_check.add_argument('--max-lines', type=int, default=None)
    p_check.add_argument('--max-sections', type=int, default=None)
    p_check.add_argument('--max-pages-per-dir', type=int, default=None)
    p_check.add_argument('--check-urls', action='store_true', help='Probe footnote HTTP/HTTPS URLs and warn on failures')
    p_check.add_argument('--summary', action='store_true', help='Print compact error/warning counts')

    args = parser.parse_args()
    try:
        if args.command == 'vaults':
            reg = args.registry.expanduser() if args.registry else default_registry()
            print(json.dumps(vaults_cmd(reg), ensure_ascii=False, indent=2))
        elif args.command == 'setup':
            reg = args.registry.expanduser() if args.registry else default_registry()
            result = setup_cmd(
                args.path,
                reg,
                name=args.name,
                description=args.description,
                clone_url=args.clone_url,
                init_git=not args.no_git,
                read_only=args.read_only,
            )
            print(json.dumps(result, ensure_ascii=False, indent=2))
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
            vault_path = resolve_vault(args.vault, reg)
            cfg_path = args.config.expanduser() if args.config else default_config()
            cfg = load_config(cfg_path, vault_path)
            max_lines = args.max_lines if args.max_lines is not None else int(cfg['max_lines'])
            max_sections = args.max_sections if args.max_sections is not None else int(cfg['max_sections'])
            max_pages_per_dir = args.max_pages_per_dir if args.max_pages_per_dir is not None else int(cfg['max_pages_per_dir'])
            report = check_cmd(
                vault_path,
                max_lines,
                max_sections,
                cfg['allowed_domains'],
                check_urls=args.check_urls,
                max_pages_per_dir=max_pages_per_dir,
            )
            if args.summary:
                summary = {
                    'ok': report['ok'],
                    'pages': report['stats']['pages'],
                    'errors': len(report['errors']),
                    'warnings': len(report['warnings']),
                    'error_codes': dict(Counter(e['code'] for e in report['errors'])),
                    'warning_codes': dict(Counter(w['code'] for w in report['warnings'])),
                    'abstract_only': len(report['stats']['abstract_only']),
                }
                print(json.dumps(summary, ensure_ascii=False, indent=2))
            else:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            if not report['ok']:
                sys.exit(1)
    except Exception as error:
        parser.exit(1, f'{type(error).__name__}: {error}\n')


if __name__ == '__main__':
    main()
