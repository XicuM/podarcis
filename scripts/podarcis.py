# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Manage Podarcis OKF wikis: setup, list wikis, index wiki pages, and check."""

import argparse
import datetime
import hashlib
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

import yaml

import timeline

VERSION = '0.12.0'
# An update installs main, so the VERSION on main is the latest release, and its commits say what changed.
LATEST_SCRIPT_URL = 'https://raw.githubusercontent.com/XicuM/podarcis/main/scripts/podarcis.py'
CHANGES_URL = 'https://github.com/XicuM/podarcis/commits/main'
UPDATE_CHECK_TTL = 86400
UPDATE_CHECK_TIMEOUT = 1.5
OPEN_INDEX_LIMIT = 100
OPEN_AGENTS_MD_LIMIT = 150
# A wiki skill's description: agents decide whether to load the wiki by matching their task against it.
WIKI_DESCRIPTION = (
    'Cited knowledge base on {topics}. Load it whenever a task involves any of these topics, even if the user does not '
    'mention it, and check it before answering from memory or searching the web.'
)
SEMVER_RE = re.compile(r'^v?(\d+)\.(\d+)\.(\d+)$')
VERSION_LINE_RE = re.compile(r"^VERSION = '(\d+\.\d+\.\d+)'$", re.MULTILINE)
LOCK_NAME = 'podarcis.lock'
MAX_REVIEWERS = 10  # more than this many in one review needs the user's word
LOCK_HEADER = '# Text that passed review, written by podarcis.py. Commit this file; do not edit it.\n'
RESERVED = {'index.md', '_index.md', 'log.md', 'README.md', 'AGENTS.md'}
KNOWN_CONFIG_KEYS = frozenset({
    'max_words',
    'max_sections',
    'max_pages_per_dir',
    'max_list_item_words',
    'subagents',
    'search_mode',
    'allowed_sources',
    'types',
    'ignore_warnings',
    'error_on_warnings',
    'check_updates',
    'source_cache_mb',
    'topics',
})
SEARCH_MODES = frozenset({'none', 'academic', 'open'})
# Source documents, which Podarcis reads from outside the wiki and never commits (images stay: pages use them).
SOURCE_SUFFIXES = frozenset({'.pdf', '.epub', '.doc', '.docx', '.ppt', '.pptx', '.xls', '.xlsx', '.odt', '.odp', '.ods'})
FENCE_RE = re.compile(r'^[ \t]*(`{3,}|~{3,})(.*)$')
FOOTNOTE_DEF_RE = re.compile(r'^\[\^([A-Za-z0-9_-]+)\]:[ \t]*(.*)$')
FOOTNOTE_REF_RE = re.compile(r'\[\^([A-Za-z0-9_-]+)\]')
LINK_RE = re.compile(r'(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)')
IMAGE_RE = re.compile(r'!\[([^\]]*)\]\(([^)\s]+)(?:\s+"[^"]*")?\)')
HEADING_RE = re.compile(r'^(#{1,6})\s+(.*?)\s*#*\s*$')
LIST_ITEM_RE = re.compile(r'^\s*(?:[-*+]|\d+\.)\s+')
SEE_ALSO_RE = re.compile(r'^##\s+see\s+also\s*$', re.I)
PAPER_URL_RE = re.compile(r'https?://(?:dx\.)?(?:doi\.org/|openalex\.org/(?:works/)?w\d+|arxiv\.org/|pubmed\.ncbi\.nlm\.nih\.gov/)', re.I)
LANDING_URL_RE = re.compile(r'https?://(?:dx\.)?(?:doi\.org/|openalex\.org/(?:works/)?w\d+|pubmed\.ncbi\.nlm\.nih\.gov/)', re.I)
PREPRINT_URL_RE = re.compile(
    r'https?://(?:(?:dx\.)?doi\.org/(?:10\.48550/arxiv\.|10\.1101/)|(?:www\.)?(?:arxiv|biorxiv|medrxiv)\.org/)',
    re.I,
)
URL_RE = re.compile(r'https?://\S+|\[[^\]]+\]\([^)]+\)')
HTTP_URL_RE = re.compile(r'https?://[^\s)>\]]+', re.I)
PDF_LINK_RE = re.compile(r'\[PDF\]\((https?://[^\s)>\]]+)\)', re.I)
CODE_BLOB_URL_RE = re.compile(
    r'https?://(?:'
    r'[^/\s]+/[^\s?#]+?/-/(?:blob|tree|raw)/'
    r'|(?:www\.)?(?:github\.com|gitlab\.com)/[^/\s]+/[^/\s]+/(?:blob|tree|raw)/'
    r')([^/?#\s]+)',
    re.I,
)
COMMIT_SHA_RE = re.compile(r'^[0-9a-f]{7,64}$', re.I)
STATUS_RE = re.compile(r'^status:[ \t]*["\']?([\w-]+)', re.M)
REL_MD_LINK_RE = re.compile(r'\[[^\]]+\]\((?:\./|\.\./|[a-zA-Z0-9_/-]+\.md)')
FIGURE_TERMS_RE = re.compile(r'\b(?:original|internal|public[ -]domain|CC0|CC[ -]BY)\b', re.I)
# A sentence ends at . ! or ? (plus any footnote markers) before a capitalized start; common abbreviations do not end one.
SENTENCE_END_RE = re.compile(
    r'(?<!\be\.g)(?<!\bi\.e)(?<!\bet al)(?<!\bvs)(?<!\bcf)(?<!\bFig)(?<!\bEq)(?<!\bpp)(?<!\bp)(?<!\bNo)'
    r'[.!?]["”)]?(?:\[\^[A-Za-z0-9_-]+\])*(?=\s+[A-Z0-9"“*_\[`])'
)


def default_config() -> Path:
    return Path(os.environ.get('PODARCIS_CONFIG', '~/.config/podarcis/config.yaml')).expanduser()


def load_config(
    config_path: Path,
    wiki: Path | None = None,
    warnings: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    """Load user defaults and optional per-wiki podarcis.yaml overrides."""
    cfg: dict[str, object] = {
        'max_words': 8000,
        'max_sections': 6,
        'max_pages_per_dir': 10,
        'max_list_item_words': 40,
        # Reviewer subagents that `review` asks for: a cold read of each new page, a fact check of each page with new
        # claims or new uncited sentences. Weak models gain little from them; switch them off per user or per wiki.
        'subagents': {'coldread': True, 'factcheck': True},
        'search_mode': 'open',
        'allowed_sources': [],
        'types': [],
        'ignore_warnings': [],
        'error_on_warnings': [],
        'check_updates': True,
        'source_cache_mb': 2048,
    }
    paths = [config_path]
    if wiki is not None:
        paths.append(wiki / 'podarcis.yaml')
    for path in paths:
        if not path.is_file():
            continue
        raw = yaml.safe_load(path.read_text(encoding='utf-8'))
        if raw is None:
            continue
        if not isinstance(raw, dict):
            raise ValueError(f'Config at {path} must be a YAML mapping.')
        if warnings is not None:
            label = 'podarcis.yaml' if wiki is not None and path == wiki / 'podarcis.yaml' else str(path)
            for key in raw:
                if key not in KNOWN_CONFIG_KEYS:
                    warnings.append({
                        'code': 'unknown_config_key',
                        'page': label,
                        'message': f'Unknown config key {key!r} in {label}.',
                    })
        for key in ('max_words', 'max_sections', 'max_pages_per_dir', 'max_list_item_words'):
            if key in raw and raw[key] is not None:
                cfg[key] = int(raw[key])
        if 'search_mode' in raw and raw['search_mode'] is not None:
            mode = str(raw['search_mode']).strip().lower()
            if mode not in SEARCH_MODES:
                raise ValueError(f'search_mode in {path} must be one of: none, academic, open.')
            cfg['search_mode'] = mode
        if 'allowed_sources' in raw and raw['allowed_sources'] is not None:
            sources = raw['allowed_sources']
            if not isinstance(sources, list):
                raise ValueError(f'allowed_sources in {path} must be a YAML list.')
            cleaned: list[str] = []
            for item in sources:
                val = str(item).strip()
                if not val:
                    continue
                if val.startswith('re:') or val.startswith('^'):
                    pat = val[3:] if val.startswith('re:') else val
                    try:
                        re.compile(pat)
                    except re.error as err:
                        raise ValueError(f'Invalid regex in allowed_sources at {path}: {val!r} ({err})') from err
                elif val.startswith('path:') and wiki is not None and not (wiki / val[5:].strip()).is_dir():
                    # A mistyped folder would reject every local citation, so stop here instead.
                    raise ValueError(f'allowed_sources entry {val!r} at {path} is not a folder relative to the wiki root.')
                cleaned.append(val)
            cfg['allowed_sources'] = cleaned
        if raw.get('topics') is not None and path == config_path:
            raise ValueError(f'topics must not be in {path}; set them per wiki in its podarcis.yaml.')
        if 'check_updates' in raw and raw['check_updates'] is not None:
            if wiki is not None and path == wiki / 'podarcis.yaml':
                raise ValueError(f'check_updates must not be in {path}; set it in {config_path}.')
            if not isinstance(raw['check_updates'], bool):
                raise ValueError(f'check_updates in {path} must be a boolean (true/false).')
            cfg['check_updates'] = raw['check_updates']
        if raw.get('source_cache_mb') is not None:  # the cache belongs to the machine, not to a wiki
            if wiki is not None and path == wiki / 'podarcis.yaml':
                raise ValueError(f'source_cache_mb must not be in {path}; set it in {config_path}.')
            if isinstance(raw['source_cache_mb'], bool) or not isinstance(raw['source_cache_mb'], int) or raw['source_cache_mb'] < 0:
                raise ValueError(f'source_cache_mb in {path} must be a whole number of megabytes (0 or more).')
            cfg['source_cache_mb'] = raw['source_cache_mb']
        if raw.get('subagents') is not None:  # merged key by key, so a wiki can override one switch
            sub = raw['subagents']
            if not isinstance(sub, dict) or not set(sub) <= {'coldread', 'factcheck'} or not all(isinstance(v, bool) for v in sub.values()):
                raise ValueError(f'subagents in {path} must map coldread and/or factcheck to true or false.')
            cfg['subagents'] = {**cfg['subagents'], **sub}
        for key in ('types', 'ignore_warnings', 'error_on_warnings'):
            if key in raw and raw[key] is not None:
                if not isinstance(raw[key], list):
                    raise ValueError(f'{key} in {path} must be a YAML list.')
                cfg[key] = [str(item).strip() for item in raw[key] if str(item).strip()]
    return cfg


def load_registry() -> dict[str, dict[str, object]]:
    """Registered wikis are the wiki-<name> skill stubs in ~/.agents/skills whose metadata carries a podarcis-path."""
    entries: dict[str, dict[str, object]] = {}
    for stub in sorted((Path.home() / '.agents' / 'skills').glob('wiki-*/SKILL.md')):
        fm = read_front_matter(stub)[0] or {}
        meta = fm.get('metadata')
        if isinstance(meta, dict) and isinstance(meta.get('podarcis-path'), str):
            entries[stub.parent.name.removeprefix('wiki-')] = {
                'path': meta['podarcis-path'],
                'topics': _wiki_topics(Path(meta['podarcis-path']).expanduser()).rstrip('.'),
                'description': str(fm.get('description') or ''),
                'read_only': str(meta.get('podarcis-read-only', '')).lower() == 'true',
                'skill': stub,
            }
    return entries


def resolve_wiki(target: str | None, paths: list[str] | tuple[()] = ()) -> Path:
    """Resolve a registered wiki name or path, else the wiki the cwd, then a path argument (read from the cwd), lies in, else the sole registered wiki."""
    entries = load_registry()
    if target is not None:
        if target in entries:
            return Path(entries[target]['path']).expanduser().resolve()
        return Path(target).expanduser().resolve()

    cwd = Path.cwd().resolve()
    roots = [Path(info['path']).expanduser().resolve() for info in entries.values()]
    for vp in roots:
        if cwd.is_relative_to(vp):
            return vp
    if (cwd / 'podarcis.yaml').is_file():
        return cwd
    for raw in paths:
        p = (cwd / Path(raw).expanduser()).resolve()
        for vp in roots:
            if p.is_relative_to(vp):
                return vp
    if len(entries) == 1:
        only = next(iter(entries.values()))
        return Path(only['path']).expanduser().resolve()
    if len(entries) > 1:
        listed = ', '.join(
            f'{name} ({entries[name]["topics"]})' if entries[name]['topics'] else name
            for name in sorted(entries)
        )
        raise ValueError(
            f'Specify a wiki with -w (or run inside a wiki). Registered wikis: {listed}. '
            'Pick the one whose topics fit the task, asking the user only when two fit equally.'
        )
    raise ValueError(
        f'Specify a wiki name or path (or run inside a wiki). No wiki is registered: set one up first with '
        f'uv run "{Path(__file__).resolve()}" wiki add <name> <path> --topics "<topics>" [--remote <url>].'
    )


class StrictLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate mapping keys, as Obsidian does."""

    def construct_mapping(self, node, deep=False):
        seen = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=True)
            if key in seen:
                raise yaml.YAMLError(f'duplicate key {key!r}')
            seen.add(key)
        return super().construct_mapping(node, deep)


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
        data = yaml.load(''.join(yaml_lines), Loader=StrictLoader)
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


def wiki_list_cmd() -> list[dict[str, object]]:
    """List registered wikis, whether each exists, and whether its skill needs a refresh by `wiki set <name>`."""
    script = str(Path(__file__).resolve())
    claude_skills = Path.home() / '.claude' / 'skills'
    result = []
    for name, info in load_registry().items():
        path = Path(info['path']).expanduser()
        stub = info['skill']
        link = claude_skills / stub.parent.name
        result.append({
            'name': name,
            'path': str(path),
            'topics': info['topics'],
            'read_only': bool(info['read_only']),
            'exists': path.is_dir(),
            # Stale: written by another podarcis install (e.g. an old plugin version) or an older description
            # template, or invisible to Claude Code. `wiki set <name>` rewrites it.
            'stale': script not in stub.read_text(encoding='utf-8')
            or info['description'] != WIKI_DESCRIPTION.format(topics=info['topics'])
            or (claude_skills.parent.is_dir() and link.resolve() != stub.parent.resolve()),
        })
    return result


def _wiki_topics(wiki: Path) -> str:
    """The topics a wiki declares in its podarcis.yaml (shared with everyone who clones it), or ''."""
    try:
        raw = yaml.safe_load((wiki / 'podarcis.yaml').read_text(encoding='utf-8'))
    except (OSError, yaml.YAMLError):
        return ''
    topics = raw.get('topics') if isinstance(raw, dict) else None
    return ', '.join(map(str, topics)) if isinstance(topics, list) else str(topics or '').strip()


def _save_wiki_topics(wiki: Path, topics: str) -> None:
    """Set topics: in the wiki's podarcis.yaml line by line, so its comments and other keys stay as they are."""
    path = wiki / 'podarcis.yaml'
    lines = path.read_text(encoding='utf-8').splitlines(keepends=True) if path.is_file() else []
    start = next((i for i, line in enumerate(lines) if re.match(r'topics\s*:', line)), None)
    new = yaml.safe_dump({'topics': topics}, allow_unicode=True, width=10_000)
    if start is None:
        if lines and not lines[-1].endswith('\n'):
            lines[-1] += '\n'
        lines.append(new)
    else:
        end = start + 1
        while end < len(lines) and lines[end][:1] in (' ', '\t', '-'):
            end += 1
        lines[start:end] = [new]
    path.write_text(''.join(lines), encoding='utf-8')


def _check_wiki_name(name: str) -> None:
    """The name becomes the wiki-<name> skill, so it follows the Agent Skills name rules."""
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', name) or len(name) > 59:
        raise ValueError(f'Invalid wiki name {name!r}: use up to 59 lowercase letters, digits, and single hyphens (e.g. ml-notes).')


def _write_wiki_skill(name: str, wiki_path: Path, read_only: bool) -> Path:
    """Write the wiki-<name> skill that registers a wiki, and link it into ~/.claude/skills for Claude Code.

    Its description is built from the topics in the wiki's podarcis.yaml, so everyone who clones the wiki shares them.
    """
    topics = _wiki_topics(wiki_path).strip().rstrip('.')
    if not topics:
        raise ValueError('Give the topics the wiki covers with --topics: agents find the wiki by matching tasks against them.')
    home = Path.home().resolve()
    stored_path = '~/' + wiki_path.relative_to(home).as_posix() if wiki_path.is_relative_to(home) else str(wiki_path)
    meta = {'podarcis-path': stored_path, **({'podarcis-read-only': 'true'} if read_only else {})}
    stub_dir = Path.home() / '.agents' / 'skills' / f'wiki-{name}'
    front = yaml.safe_dump(
        {'name': stub_dir.name, 'description': WIKI_DESCRIPTION.format(topics=topics), 'metadata': meta},
        sort_keys=False, allow_unicode=True, width=10_000,
    )
    script = Path(__file__).resolve()
    stub_dir.mkdir(parents=True, exist_ok=True)
    (stub_dir / 'SKILL.md').write_text(
        f'---\n{front}---\n\n'
        'This is a Podarcis wiki. Cite the pages you rely on. In one turn, make both of these calls in parallel:\n\n'
        f'1. Read `{script.parent.parent / "SKILL.md"}`.\n'
        f'2. Run `uv run "{script}" open -w "{wiki_path}"`.\n\n'
        f'Then follow that SKILL.md, passing `-w "{wiki_path}"` to every podarcis command, '
        'and the `next:` lines that `open` prints.\n',
        encoding='utf-8',
    )
    # Claude Code reads ~/.claude/skills, not ~/.agents/skills.
    claude_link = Path.home() / '.claude' / 'skills' / stub_dir.name
    if claude_link.parent.parent.is_dir():
        claude_link.parent.mkdir(exist_ok=True)
        if claude_link.is_symlink():
            claude_link.unlink()
        if not claude_link.exists():
            claude_link.symlink_to(os.path.relpath(stub_dir, claude_link.parent))
    return stub_dir / 'SKILL.md'


def _registered(name: str) -> dict[str, object]:
    entries = load_registry()
    if name not in entries:
        raise ValueError(f'No wiki named {name!r}; registered: {", ".join(sorted(entries)) or "none"}.')
    return entries[name]


def wiki_set_cmd(
    name: str, path: Path | None = None, topics: str | None = None, read_only: bool | None = None,
) -> dict[str, object]:
    """Change a registered wiki's path, topics, or read-only flag, keeping the rest; with none, refresh its skill."""
    info = _registered(name)
    wiki_path = Path(info['path']).expanduser().resolve()
    if path is not None:
        wiki_path = path.expanduser().resolve()
        if not wiki_path.is_dir():
            raise FileNotFoundError(f'{wiki_path} is not a folder; move the wiki there first.')
        other = next((n for n, i in load_registry().items()
                      if n != name and Path(i['path']).expanduser().resolve() == wiki_path), None)
        if other:
            raise ValueError(f'{wiki_path} is already registered as {other!r}.')
    ro = bool(info['read_only']) if read_only is None else read_only
    if topics is not None:
        if not topics.strip():
            raise ValueError('Topics cannot be empty.')
        if ro:
            raise ValueError(f'{name!r} is read-only: its topics come from its podarcis.yaml, which its maintainers edit.')
        _save_wiki_topics(wiki_path, topics)
    skill = _write_wiki_skill(name, wiki_path, ro)
    return {'name': name, 'path': str(wiki_path), 'read_only': ro, 'skill': str(skill),
            'podarcis_yaml_changed': topics is not None}


def wiki_rename_cmd(old: str, new: str) -> dict[str, object]:
    """Rename a registered wiki: its skill moves from wiki-<old> to wiki-<new>, keeping everything else."""
    info = _registered(old)
    _check_wiki_name(new)
    if (Path.home() / '.agents' / 'skills' / f'wiki-{new}').exists():
        raise ValueError(f'A skill named wiki-{new} already exists; choose another name.')
    skill = _write_wiki_skill(new, Path(info['path']).expanduser().resolve(), bool(info['read_only']))
    wiki_remove_cmd(old)
    return {'old': old, 'name': new, 'skill': str(skill)}


def wiki_remove_cmd(name: str) -> dict[str, object]:
    """Unregister a wiki: delete its skill and Claude Code link. The wiki's own files are never touched."""
    info = _registered(name)
    stub_dir = Path(info['skill']).parent
    claude_link = Path.home() / '.claude' / 'skills' / stub_dir.name
    if claude_link.is_symlink():
        claude_link.unlink()
    shutil.rmtree(stub_dir)
    return {'name': name, 'path': str(Path(info['path']).expanduser())}


def wiki_add_cmd(
    name: str,
    path: Path,
    topics: str | None = None,
    read_only: bool = False,
    remote_url: str | None = None,
) -> dict[str, object]:
    """Create, clone, or register a Podarcis wiki as a wiki-<name> skill."""
    if shutil.which('git') is None:
        raise RuntimeError('git is not installed; ask the user to install it (https://git-scm.com/downloads), then add the wiki again.')
    wiki_path = path.expanduser().resolve()
    existing = wiki_path.exists() and any(wiki_path.iterdir())
    if read_only and not existing and not remote_url:
        raise ValueError('A new read-only wiki needs --remote <url> to clone; it could never get content otherwise.')
    add_origin = False
    if remote_url and existing:
        # An existing folder keeps its files: attach the remote instead of cloning.
        git_dir = lambda *a: subprocess.run(
            ['git', '-C', str(wiki_path), *a], capture_output=True, text=True, check=False
        ).stdout.strip()
        top = git_dir('rev-parse', '--show-toplevel')
        if top and Path(top).resolve() != wiki_path:
            raise ValueError(f'{wiki_path} is inside the Git repo {top}; set that repo\'s remote with git remote.')
        origin = git_dir('remote', 'get-url', 'origin') if top else ''
        if origin and origin != remote_url:
            raise ValueError(f'{wiki_path} already has origin {origin}; change it with git remote set-url.')
        if not top and read_only:
            raise ValueError(f'{wiki_path} is not a Git repo; a read-only wiki cannot get a remote.')
        add_origin = not origin
    # Every check runs before anything is cloned or created. A wiki is added once: `wiki set` changes it later.
    _check_wiki_name(name)
    if topics is not None and not topics.strip():
        raise ValueError('Topics cannot be empty.')
    if topics is not None and read_only:
        raise ValueError('A read-only wiki takes its topics from its podarcis.yaml, which its maintainers edit; drop --topics.')
    # A clone's topics are known only after cloning; any other folder must have them now, given or in podarcis.yaml.
    if topics is None and not (remote_url and not existing) and not _wiki_topics(wiki_path):
        if read_only:
            raise ValueError(f'{wiki_path} declares no topics in its podarcis.yaml; a read-only wiki cannot get them here. Ask its maintainers to add them, or use it unregistered with -w <path>.')
        raise ValueError('Give the topics the wiki covers with --topics: agents find the wiki by matching tasks against them.')
    entries = load_registry()
    if name in entries:
        raise ValueError(f'{name!r} is already registered to {entries[name]["path"]}; change it with `wiki set {name}`.')
    other = next((n for n, i in entries.items() if Path(i['path']).expanduser().resolve() == wiki_path), None)
    if other:
        raise ValueError(f'{wiki_path} is already registered as {other!r}; rename it with `wiki rename {other} {name}`.')
    if (Path.home() / '.agents' / 'skills' / f'wiki-{name}').exists():
        raise ValueError(f'A skill named wiki-{name} already exists and is not a Podarcis wiki; choose another name.')

    if remote_url and not existing:
        wiki_path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(['git', 'clone', remote_url, str(wiki_path)], check=True)
        mode = 'cloned'
    elif existing:
        mode = 'registered'
    else:
        wiki_path.mkdir(parents=True, exist_ok=True)
        mode = 'created'
    # Scaffold new wikis, including a clone of an empty remote (only .git inside).
    if mode != 'registered' and all(p.name == '.git' for p in wiki_path.iterdir()):
        (wiki_path / 'index.md').write_text(
            f'---\nokf_version: "0.3"\n---\n\n# {wiki_path.name}\n', encoding='utf-8'
        )
        (wiki_path / LOCK_NAME).write_text(LOCK_HEADER, encoding='utf-8')
        (wiki_path / 'podarcis.yaml').write_text(
            '# Podarcis wiki: https://github.com/XicuM/podarcis\n'
            '# Per-wiki settings (see the Configuration section of its README).\n',
            encoding='utf-8',
        )
        (wiki_path / 'README.md').write_text(
            f'# {wiki_path.name}\n\n'
            '[![Maintained with Podarcis](https://img.shields.io/badge/maintained%20with-Podarcis-34d399.svg)]'
            '(https://github.com/XicuM/podarcis)\n\n'
            'A Markdown knowledge base whose pages cite their sources. Start at [the index](index.md).\n\n'
            'Your AI agent reads sources, writes pages, and checks them with '
            '[Podarcis](https://github.com/XicuM/podarcis); install it and ask your agent about this wiki.\n',
            encoding='utf-8',
        )
        # Written once and then owned by the wiki, so it only points to the skill: how Podarcis works lives in
        # SKILL.md, which updates with Podarcis, and never in a file that every old wiki keeps a copy of.
        (wiki_path / 'AGENTS.md').write_text(
            'This is a Podarcis wiki: Markdown pages that cite their sources. '
            'Before reading, editing, or checking pages, load the `podarcis` skill and follow it. '
            'If it is not installed, ask the user to install it from https://github.com/XicuM/podarcis.\n\n'
            '<!-- Rules for this wiki go below (saved sources, conventions, off-limits folders); '
            "they override the skill's defaults. -->\n",
            encoding='utf-8',
        )

    # Every writable wiki is versioned so agent edits can be reviewed and undone.
    # A wiki nested inside an existing repo is already versioned: never nest a repo.
    git_initialized = not read_only and _git_info(wiki_path) is None
    if git_initialized:
        subprocess.run(['git', 'init', '-q', str(wiki_path)], check=True)
    if add_origin:
        subprocess.run(['git', '-C', str(wiki_path), 'remote', 'add', 'origin', remote_url], check=True)
    git = _git_info(wiki_path)

    if topics is not None:
        _save_wiki_topics(wiki_path, topics)
    elif read_only and not _wiki_topics(wiki_path):
        raise ValueError(f'{wiki_path} declares no topics in its podarcis.yaml; it was cloned but not registered. Ask its maintainers to add them, or use it unregistered with -w <path>.')
    skill = _write_wiki_skill(name, wiki_path, read_only)
    return {
        'name': name,
        'path': str(wiki_path),
        'read_only': read_only,
        'mode': mode,
        'git_initialized': git_initialized,
        'has_remote': bool(git and git['has_remote']),
        'skill': str(skill),
        'podarcis_yaml_changed': topics is not None,
    }


def index_line(item: dict[str, str]) -> str:
    """One page in the index: path, type (and status unless stable, and whether it has edits no review has passed), title, and description."""
    tag = ' · '.join(x for x in (item['type'] or '?', item['status'] if item['status'] != 'stable' else '',
                              'unreviewed edits' if item.get('unreviewed') else '') if x)
    return f'{item["path"]} — [{tag}] {item["title"]}: {item["description"]}'


def index_cmd(
    wiki: Path, subpath: str | None = None, pending: dict[str, dict[str, object]] | None = None,
) -> list[dict[str, str]]:
    """Index concept pages in the wiki, optionally filtered to a relative subpath, marking those with edits in pending
    (from pending_reviews, read here when not given)."""
    if not wiki.is_dir():
        raise FileNotFoundError(f'Wiki directory not found: {wiki}.')
    sub = Path(subpath).expanduser() if subpath else None
    if sub and sub.is_absolute():  # the wiki root itself lists every page
        norm = '' if sub.resolve() == wiki.resolve() else sub.resolve().relative_to(wiki.resolve()).as_posix()
    else:
        norm = subpath.strip().lstrip('./').rstrip('/') if subpath else ''
    items: list[dict[str, str]] = []
    if pending is None:
        pending = pending_reviews(wiki)
    for path in iter_markdown_files(wiki):
        if path.name in RESERVED:
            continue
        rel = path.relative_to(wiki).as_posix()
        if norm and rel != norm and not rel.startswith(norm + '/'):
            continue
        meta, has_fm, body_start = read_front_matter(path)
        meta = meta or {}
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
            'status': str(meta.get('status') or ''),
            'title': title,
            'description': desc,
            **({'unreviewed': True} if rel in pending and not pending[rel]['draft'] else {}),
        })
    return items


def read_glossary(path: Path) -> tuple[list[dict[str, object]], list[tuple[int, str]]] | None:
    """Parse a consolidated glossary file into (entries, format issues); None if the page is not one.

    Format: frontmatter with `def-type: consolidated`, then blocks of `# Term`, an optional `*alias, alias*` line,
    and the definition, separated by `---` lines; footnote definitions go after a final `%%END%%` line.
    """
    meta, has_fm, body_start = read_front_matter(path)
    if not has_fm or not isinstance(meta, dict) or meta.get('def-type') != 'consolidated':
        return None
    lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
    entries: list[dict[str, object]] = []
    issues: list[tuple[int, str]] = []
    entry: dict[str, object] | None = None
    prose = {i for i, _ in strip_fences(lines[body_start:])}
    for i, line in enumerate(lines[body_start:], 1):
        ln = body_start + i
        if i not in prose:
            if entry is not None:
                entry['lines'].append(line)
            continue
        stripped = line.strip()
        if stripped == '%%END%%':
            break
        if stripped == '---':
            entry = None
            continue
        heading = HEADING_RE.match(line)
        if heading and len(heading.group(1)) == 1:
            entry = {'term': heading.group(2).strip(), 'aliases': [], 'line': ln, 'lines': [line]}
            entries.append(entry)
            continue
        if FOOTNOTE_DEF_RE.match(line):
            issues.append((ln, 'Footnote definition before %%END%%; move it after the %%END%% line at the end of the file.'))
        elif heading:
            issues.append((ln, 'Sub-heading inside a definition; the plugin reads only "# Term" blocks.'))
        elif stripped.startswith('|'):
            issues.append((ln, 'Table inside a definition; the plugin cannot render it in a hover.'))
        elif entry is None and stripped:
            issues.append((ln, 'Text outside a "# Term" block; start each definition with "# Term" and separate blocks with "---".'))
        if entry is None:
            continue
        alias = re.fullmatch(r'\*([^*]+)\*', stripped)
        if alias and not entry['aliases'] and not any(l.strip() for l in entry['lines'][1:]):
            entry['aliases'] = [a.strip() for a in alias.group(1).split(',') if a.strip()]
        entry['lines'].append(line)
    return entries, issues


def sources_dir() -> Path:
    """Return the user's cache of downloaded sources, shared by a writer and its fact-checkers.

    It lives in the user's cache folder, outside every wiki, and is created readable only by its owner: it can hold
    paywalled PDFs the user supplied. `prune_sources` keeps it under `source_cache_mb`.
    """
    xdg = os.environ.get('XDG_CACHE_HOME', '')
    path = (Path(xdg) if os.path.isabs(xdg) else Path.home() / '.cache') / 'podarcis' / 'sources'  # XDG: ignore a relative value
    if not path.is_dir():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.mkdir(mode=0o700, exist_ok=True)
    return path


def prune_sources(max_bytes: int) -> list[str]:
    """Delete the least recently used papers from sources_dir() until its free papers take at most max_bytes; return their names.

    A paper's files share its name (`<key>.pdf`, `.md`, `.json`), and alias names are hard links to them, so space is
    counted once per file and freed when its last name goes. A paper whose record has no `pdf_url` has no free public
    copy (the user supplied it, or the paid content server served it), so it is never deleted and does not count
    against max_bytes: otherwise, once such papers alone exceeded it, every prune would empty the free ones.
    """
    files = [f for f in sources_dir().iterdir() if f.is_file()]
    stats = {f: f.stat() for f in files}
    names: dict[str, list[Path]] = {}
    for f in files:
        names.setdefault(f.stem, []).append(f)
    keep: set[int] = set()
    for f in files:
        if f.suffix == '.json':
            try:
                if (
                    json.loads(f.read_text(encoding='utf-8')).get('pdf_url') is None
                    and (sources_dir() / f'{f.stem}.pdf').is_file()
                ):
                    keep.update(stats[g].st_ino for g in names[f.stem])
            except (OSError, ValueError, AttributeError):
                pass
    links = Counter(st.st_ino for st in stats.values())
    size = {st.st_ino: st.st_size for st in stats.values()}
    total = sum(n for ino, n in size.items() if ino not in keep)
    removed: list[str] = []
    for name, group in sorted(names.items(), key=lambda kv: max(stats[f].st_mtime for f in kv[1])):
        if total <= max_bytes:
            break
        if any(stats[f].st_ino in keep for f in group):
            continue
        for f in group:
            f.unlink(missing_ok=True)
            ino = stats[f].st_ino
            links[ino] -= 1
            if not links[ino]:
                total -= size[ino]
        removed.append(name)
    return removed


def source_key(ref: str) -> str | None:
    """Name a paper's files in sources_dir() after its DOI (arXiv ids map to arXiv's DOI) or OpenAlex work id."""
    ref = ref.strip().lower().rstrip('.,;:/')
    if m := re.search(r'arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})', ref):
        key = f'10.48550/arxiv.{m.group(1)}'
    elif m := re.search(r'(?:^|doi\.org/)(10\.\d{4,9}/[^\s?#]+)', ref):
        key = m.group(1)
    elif m := re.search(r'(?:^|openalex\.org/(?:works/)?)(w\d+)$', ref):
        key = m.group(1)
    else:
        return None
    return re.sub(r'[^a-z0-9.-]+', '_', key)


def coldread_cmd(wiki: Path, page: str, factcheck: bool = True, flagged: bool = False) -> str:
    """Build a cold reader's brief: its instructions, the linked pages' titles and descriptions, the glossary entries the page uses, and the page without footnotes.

    When factcheck is set and the page has new or re-cited claims with a linked source, the brief ends by handing the
    same subagent its fact check, to run only after it has written its cold read, so one subagent reviews the page.
    """
    wiki = wiki.resolve()
    path = Path(page).expanduser()
    path = (path if path.is_absolute() else wiki / path).resolve()
    if not path.is_file() or not path.is_relative_to(wiki):
        raise FileNotFoundError(f'Page not found in wiki: {page}.')
    rel = path.relative_to(wiki).as_posix()

    linked: list[Path] = []
    for _, line in strip_fences(path.read_text(encoding='utf-8', errors='replace').splitlines()):
        if FOOTNOTE_DEF_RE.match(line):
            continue
        for raw in LINK_RE.findall(line):
            target = urllib.parse.unquote(raw).partition('#')[0]
            if not target or re.match(r'^[a-z][a-z0-9+.-]*:', target, re.I):
                continue
            resolved = ((wiki / target.lstrip('/')) if target.startswith('/') else (path.parent / target)).resolve()
            if resolved.is_dir():
                resolved = resolved / 'index.md'
            if resolved.suffix.lower() != '.md' or resolved == path or resolved in linked:
                continue
            if not resolved.is_file():
                raise FileNotFoundError(f'Broken link {raw} in {rel}; run check and fix errors first.')
            linked.append(resolved)

    linked_lines: list[str] = []
    for target in linked:
        meta = read_front_matter(target)[0] or {}
        title = str(meta.get('title') or '')
        if not title:
            for _, line in strip_fences(target.read_text(encoding='utf-8', errors='replace').splitlines()):
                m = HEADING_RE.match(line)
                if m and len(m.group(1)) == 1:
                    title = m.group(2)
                    break
        title = title or target.stem.replace('_', ' ')
        desc = str(meta.get('description') or '').strip()
        linked_lines.append(f'- {title} — {desc}' if desc else f'- {title}')

    # The reader sees prose only: frontmatter, footnote markers, and footnote definitions are stripped.
    lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
    _, has_fm, body_start = read_front_matter(path)
    if has_fm:
        lines = lines[body_start:]
    prose = {i for i, _ in strip_fences(lines)}
    page_text = '\n'.join(
        FOOTNOTE_REF_RE.sub('', line) if i in prose else line
        for i, line in enumerate(lines, 1)
        if i not in prose or not FOOTNOTE_DEF_RE.match(line)
    ).strip()

    # Like the hover plugin, show a glossary entry only when its term or an alias (or their plural) is on the page.
    glossary_texts: list[str] = []
    for source in iter_markdown_files(wiki):
        parsed_glossary = read_glossary(source) if source != path else None
        for entry in parsed_glossary[0] if parsed_glossary else []:
            names = [entry['term'], *entry['aliases']]
            if any(re.search(rf'(?<!\w){re.escape(n)}(?:s|es)?(?!\w)', page_text, re.I) for n in names):
                glossary_texts.append(FOOTNOTE_REF_RE.sub('', '\n'.join(entry['lines'])).strip())

    instructions = (Path(__file__).resolve().parent.parent / 'prompts' / 'cold_read.md').read_text(encoding='utf-8')
    parts = [instructions.strip(), '--- LINKED PAGES ---', '\n'.join(linked_lines) or 'None.']
    if glossary_texts:
        parts += ['--- GLOSSARY ---', '\n\n'.join(glossary_texts)]
    try:
        change = _review_changes(wiki).get(rel, {})
    except ValueError:  # not a Git work tree: no last commit to find new claims against
        change = {}
    parts += [f'--- PAGE: {rel} ---', page_text]
    if change.get('new') and not change.get('whole'):  # on an edited page the writer owns only its new text
        parts += ['--- NEW OR CHANGED TEXT ---', '\n'.join(f'- {s["text"]}' for s in change['new'])]
    parts.append('--- END ---')
    if factcheck and any(_checkable(change, flagged)):
        parts.append(
            'Next: this page also has claims to fact-check. Write your cold-read sections first. Only after that, run '
            f'`uv run "{Path(__file__).resolve()}" factcheck{" --flagged" if flagged else ""} -w "{wiki}" "{rel}"` and follow its output. '
            'Your final message is your cold-read sections exactly as you first wrote them, then the fact check\'s '
            'Verdicts and Uncited sections.'
        )
    return '\n\n'.join(parts) + '\n'


def _sentences(text: str, page: str) -> tuple[list[dict[str, object]], dict[str, str]]:
    """Split a page's prose into sentences and collect its footnote definitions.

    Paragraphs, list items, and table rows are units; frontmatter, headings, code, and glossary separators are skipped.
    Each sentence keeps its footnote ids, its text with link targets and footnote markers dropped (`text`, for
    comparison) or with markers kept (`marked`, for display), and the sentence before it (a table row gets its header
    row). Relative links in footnote definitions become wiki-root links (`](/assets/fig.png)`, given the wiki-relative
    `page`), so moving a page leaves its footnotes unchanged.
    """
    lines = text.splitlines()
    stripped = [line.strip() for line in lines]
    if stripped[:1] == ['---'] and '---' in stripped[1:]:
        lines = lines[stripped.index('---', 1) + 1:]
    units: list[tuple[str, str]] = []
    defs: dict[str, str] = {}
    para: list[str] = []
    header = ''
    prev = 0
    for idx, line in [*strip_fences(lines), (len(lines) + 2, '')]:
        s = line.strip()
        fdef = FOOTNOTE_DEF_RE.match(line)
        skip = not s or s in ('---', '%%END%%') or HEADING_RE.match(line)
        if para and (idx != prev + 1 or fdef or skip or s.startswith('|') or LIST_ITEM_RE.match(line)):
            units.append((' '.join(para), ''))
            para = []
        if not s.startswith('|'):
            header = ''
        elif not header or idx != prev + 1:
            header = s
        elif not re.fullmatch(r'[|:\-\s]+', s):
            units.append((s, header))
        prev = idx
        if fdef:
            defs[fdef.group(1)] = re.sub(
                r'\]\((\.{1,2}/[^)\s]+)\)',
                lambda m: f'](/{posixpath.normpath(posixpath.join(posixpath.dirname(page), m.group(1)))})',
                ' '.join(fdef.group(2).split()),
            )
        elif not skip and not s.startswith('|'):
            para.append(LIST_ITEM_RE.sub('', s.lstrip('> ')))

    sentences: list[dict[str, object]] = []
    for unit, before in units:
        start = 0
        before = ' '.join(FOOTNOTE_REF_RE.sub('', before).split())
        for end in [*(m.end() for m in SENTENCE_END_RE.finditer(unit)), len(unit)]:
            raw, start = unit[start:end], end
            marked = ' '.join(re.sub(r'!?\[([^\]]*)\]\([^)]*\)', r'\1', raw).split())
            plain = ' '.join(FOOTNOTE_REF_RE.sub('', marked).split())
            if plain:
                sentences.append({'text': plain, 'marked': marked, 'refs': FOOTNOTE_REF_RE.findall(raw), 'before': before})
                before = plain
    return sentences, defs


def _text_id(text: str) -> str:
    """The id of a sentence as a reader sees it: recorded once it has been cold-read."""
    return hashlib.sha256(f't\0{text}'.encode()).hexdigest()[:8]


def _claim_id(text: str, sources: tuple[str, ...]) -> str:
    """The id of a sentence with its footnote definitions (none when uncited): recorded once it has been fact-checked."""
    return hashlib.sha256('\0'.join(('c', text, *sources)).encode()).hexdigest()[:8]


def _page_ids(text: str, page: str) -> list[str]:
    """Every text and claim id on a page, in reading order."""
    sentences, defs = _sentences(text, page)
    return list(dict.fromkeys(
        i for s in sentences for i in (_text_id(s['text']), _claim_id(s['text'], tuple(defs.get(r, '') for r in s['refs'])))
    ))


def _read_lock(wiki: Path) -> tuple[dict[str, list[str]], set[str], set[str]] | None:
    """Read podarcis.lock as (ids per page, reviewed ids, flagged ids), or None when the wiki has none.

    Each line is `<page>: <id> <id> !<id>`; `!` marks a claim a fact check flagged and nobody has fixed. Ids count
    wiki-wide, so moved text stays reviewed. In a merge conflict both sides count, since each side's text did pass
    review, and a claim either side flags stays flagged.
    """
    try:
        text = (wiki / LOCK_NAME).read_text(encoding='utf-8')
    except FileNotFoundError:
        return None
    pages: dict[str, list[str]] = {}
    for line in text.splitlines():
        page, sep, ids = line.rpartition(': ')
        if sep and not line.startswith('#'):
            pages.setdefault(page, []).extend(i for i in ids.split() if re.fullmatch(r'!?[0-9a-f]{8}', i))
    every = {i for ids in pages.values() for i in ids}
    flagged = {i[1:] for i in every if i.startswith('!')}
    return pages, {i for i in every if not i.startswith('!')} - flagged, flagged


def _write_lock(wiki: Path, reviewed: set[str], flagged: set[str], rewrite: set[str]) -> None:
    """Write podarcis.lock from the pages as they are now. Pages not in rewrite keep the ids they had, so recording one
    page does not drop text that another page's unfinished edit has removed for the moment."""
    old = (_read_lock(wiki) or ({}, set(), set()))[0]
    lines = []
    for path in iter_markdown_files(wiki):
        if path.name in RESERVED:
            continue
        rel = path.relative_to(wiki).as_posix()
        ids = _page_ids(path.read_text(encoding='utf-8', errors='replace'), rel)
        if rel not in rewrite:
            ids = list(dict.fromkeys([*(i.lstrip('!') for i in old.get(rel, [])), *ids]))
        marked = [f'!{i}' if i in flagged else i for i in ids if i in flagged or i in reviewed]
        if marked:
            lines.append(f'{rel}: {" ".join(marked)}\n')
    tmp = wiki / f'.{LOCK_NAME}.tmp'
    tmp.write_text(LOCK_HEADER + ''.join(sorted(lines)), encoding='utf-8')
    tmp.replace(wiki / LOCK_NAME)


def _page_status(text: str) -> str:
    m = STATUS_RE.search(text.split('\n---', 1)[0]) if text.startswith('---') else None
    return m.group(1) if m else ''


def _head_texts(wiki: Path) -> dict[str, str]:
    """The text of every non-reserved page at the last commit."""
    git = lambda *a, **kw: subprocess.run(['git', '-C', str(wiki), *a], capture_output=True, check=False, **kw)
    prefix = git('rev-parse', '--show-prefix', text=True)
    if prefix.returncode != 0:
        raise ValueError(f'review needs a Git work tree; {wiki} is not one.')
    names = [
        n for n in git('ls-tree', '-r', '-z', '--name-only', 'HEAD', text=True).stdout.split('\0')
        if n.endswith('.md') and Path(n).name not in RESERVED
        and not any(part.startswith('.') for part in Path(n).parts)
    ]
    texts: dict[str, str] = {}
    out = git('cat-file', '--batch', input=''.join(f'HEAD:{prefix.stdout.strip()}{n}\n' for n in names).encode()).stdout
    pos = 0
    for name in names:
        header_end = out.index(b'\n', pos)
        size = int(out[pos:header_end].split()[2])
        texts[name] = out[header_end + 1:header_end + 1 + size].decode('utf-8', 'replace')
        pos = header_end + size + 2
    return texts


def _review_changes(wiki: Path) -> dict[str, dict[str, object]]:
    """Find the text on every non-reserved page that has not passed review, sentence by sentence and wiki-wide, so moved
    text is not new. What passed review is what podarcis.lock records or, in a wiki without one, the last commit.

    Returns per page the words in new sentences, the cited sentences (claims) whose text or footnote definitions are
    new, the new sentences (new), and the uncited ones not fact-checked yet (uncited). Claims and uncited sentences carry
    their id and whether an earlier fact check flagged them. Each claim source carries its key: the footnote's first link
    target or bare URL, or None when it has neither (a fact-checker could not open it). `whole` names why the whole page
    is reviewed, or is None when only an edit is: with a lock, 'page' when most of its text is new.

    Without a lock, a page is a 'new page' when its path is not in the last commit and most of its prose is new. A draft
    (`status: draft` now, or at the last commit and promoted since) has never passed review, so all of its prose counts
    as new ('draft'), unless it was already a draft at the last commit and is edited without being promoted
    (`stays_draft`): then only the edit is compared, and the page waits for a whole review. `changed` says whether the
    file differs from the last commit; with a lock, commits do not matter and it is always True.
    """
    lock = _read_lock(wiki)
    head_texts = _head_texts(wiki) if lock is None else {}
    reviewed = lock[1] if lock else {i for name, text in head_texts.items() for i in _page_ids(text, name)}
    flagged = lock[2] if lock else set()

    changes: dict[str, dict[str, object]] = {}
    for path in iter_markdown_files(wiki):
        if path.name in RESERVED:
            continue
        rel = path.relative_to(wiki).as_posix()
        text = path.read_text(encoding='utf-8', errors='replace')
        sentences, defs = _sentences(text, rel)
        is_draft = _page_status(text) == 'draft'
        changed, stays_draft, draft = True, False, False
        if lock is None:
            changed = head_texts.get(rel) != text
            was_draft = _page_status(head_texts.get(rel, '')) == 'draft'
            stays_draft = was_draft and is_draft and changed
            draft = (was_draft or is_draft) and not stays_draft
        seen = set() if draft else reviewed
        claims: dict[str, dict[str, object]] = {}  # by id: a sentence repeated on the page is checked once
        uncited: dict[str, dict[str, object]] = {}
        for s in sentences:
            sources = tuple(defs.get(r, '') for r in s['refs'])
            cid = _claim_id(s['text'], sources)
            if cid in seen:
                continue
            item = {**s, 'id': cid, 'flagged': cid in flagged}
            if not s['refs']:
                uncited.setdefault(cid, item)
                continue
            keys = [re.search(r'\]\(([^)\s]+)\)', d) or HTTP_URL_RE.search(d) for d in sources]
            claims.setdefault(cid, {**item, 'sources': [
                {'ref': r, 'text': d, 'key': k and k.group(k.lastindex or 0)} for r, d, k in zip(s['refs'], sources, keys)
            ]})
        new = [s for s in sentences if _text_id(s['text']) not in seen]
        new_words = sum(len(t.split()) for t in {s['text'] for s in new})
        mostly_new = new_words * 2 > sum(len(s['text'].split()) for s in sentences)
        if lock:
            whole = 'page' if mostly_new else None
        else:
            whole = 'new page' if rel not in head_texts and mostly_new else 'draft' if draft else None
        changes[rel] = {
            'whole': whole,
            'changed': changed,
            'draft': is_draft,
            'stays_draft': stays_draft,
            'new_words': new_words,
            'new': new,
            'claims': list(claims.values()),
            'uncited': list(uncited.values()),
            'glossary': read_glossary(path) is not None,
        }
    return changes


def _checkable(change: dict[str, object], flagged: bool = False) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """The claims with a source to open and the uncited sentences a fact check of this page covers. Those an earlier fact
    check flagged are left out unless flagged is set: checking the same text again would only repeat the verdict."""
    claims = [c for c in change.get('claims', []) if any(s['key'] for s in c['sources']) and (flagged or not c['flagged'])]
    # Glossary definitions cite nothing by design.
    uncited = [] if change.get('glossary') else [u for u in change.get('uncited', []) if flagged or not u['flagged']]
    return claims, uncited


def pending_reviews(wiki: Path, coldread: bool = True, factcheck: bool = True) -> dict[str, dict[str, object]]:
    """Per page with text that has not passed review: the words to cold-read, the statements to fact-check, and those a
    fact check flagged, counting only the reads that are switched on. Empty in a wiki without podarcis.lock."""
    pending: dict[str, dict[str, object]] = {}
    if not (wiki / LOCK_NAME).is_file():
        return pending
    for page, change in _review_changes(wiki).items():
        claims, uncited = _checkable(change, flagged=True)
        items = [*claims, *uncited] if factcheck else []
        counts = {
            'words': change['new_words'] if coldread and not change['glossary'] else 0,
            'statements': sum(not i['flagged'] for i in items),
            'flagged': sum(i['flagged'] for i in items),
        }
        if any(counts.values()):
            pending[page] = {**counts, 'draft': change['draft']}
    return pending


def _pending_text(p: dict[str, object]) -> str:
    n = lambda k, w: f'{k} {w}{"s" if k != 1 else ""}'
    return ', '.join(x for x in (
        p['words'] and f'{n(p["words"], "word")} not cold-read',
        p['statements'] and f'{n(p["statements"], "statement")} not fact-checked',
        p['flagged'] and f'{n(p["flagged"], "statement")} flagged by a fact check and not fixed',
    ) if x)


def init_lock_cmd(wiki: Path) -> dict[str, object]:
    """Start podarcis.lock in an existing wiki: text committed on pages that are not drafts counts as reviewed."""
    wiki = wiki.resolve()
    if (wiki / LOCK_NAME).exists():
        raise ValueError(f'{wiki / LOCK_NAME} already exists.')
    if _lock_deleted(wiki):
        raise ValueError(f'{LOCK_NAME} was deleted from this wiki; restore it from Git instead of starting a new one, '
                         'which would count unreviewed text as reviewed.')
    reviewed = {i for name, text in _head_texts(wiki).items() if _page_status(text) != 'draft' for i in _page_ids(text, name)}
    _write_lock(wiki, reviewed, set(), set())
    ignored = subprocess.run(['git', '-C', str(wiki), 'check-ignore', '-q', LOCK_NAME], capture_output=True, check=False)
    return {'pending': pending_reviews(wiki), 'ignored': ignored.returncode == 0}


def _lock_deleted(wiki: Path) -> bool:
    """Whether Git history has a podarcis.lock that is gone (a shallow clone sees only its own commits)."""
    if (wiki / LOCK_NAME).exists() or shutil.which('git') is None:
        return False
    log = subprocess.run(['git', '-C', str(wiki), 'log', '-1', '--format=%H', '--', LOCK_NAME],
                         capture_output=True, text=True, check=False)
    return log.returncode == 0 and bool(log.stdout.strip())


def reviewed_cmd(
    wiki: Path, pages: list[str], flagged: list[str] | None = None, cleared: list[str] | None = None,
    coldread: bool = True, factcheck: bool = True,
) -> dict[str, dict[str, object]]:
    """Record in podarcis.lock that the text now on these pages passed review, except the flagged claim ids.

    A flagged claim stays flagged, however often its page is recorded, until its text changes or cleared names it. Only
    the reads that are switched on are recorded. Without pages it only rewrites the file, which resolves a merge
    conflict in it. Returns what is still pending on each page given.
    """
    wiki = wiki.resolve()
    lock = _read_lock(wiki)
    if lock is None:
        raise ValueError(f'{wiki} has no {LOCK_NAME}; start it with `reviewed --init`.')
    _, done, open_ids = lock
    flagged, cleared = set(flagged or []), set(cleared or [])
    texts: set[str] = set()
    claims: set[str] = set()
    for page in pages:
        path = wiki / page
        if not path.is_file() or path.suffix != '.md' or path.name in RESERVED:
            raise ValueError(f'{page} is not a concept page of this wiki; name the pages you had reviewed.')
        sentences, defs = _sentences(path.read_text(encoding='utf-8', errors='replace'), page)
        texts |= {_text_id(s['text']) for s in sentences}
        claims |= {_claim_id(s['text'], tuple(defs.get(r, '') for r in s['refs'])) for s in sentences}
    unknown = (flagged | cleared) - claims
    if unknown:
        raise ValueError(f'No statement on {", ".join(pages) or "any page given"} has the id {", ".join(sorted(unknown))}. '
                         'Record verdicts before you edit the page: an edited sentence gets a new id.')
    if factcheck:
        open_ids = (open_ids - cleared) | flagged
        done = (done | claims) - open_ids
    if coldread:
        done |= texts
    _write_lock(wiki, done, open_ids, set(pages))
    pending = pending_reviews(wiki, coldread, factcheck)
    return {page: pending.get(page, {}) for page in pages}


REVIEW_STEPS = """\
Next:
1. Spawn one fresh subagent (not a fork of you; it must not edit the wiki) per page above, never a separate one for a fact check that page's message already hands on, all in parallel, each given only its message (the quoted line) verbatim. Never run those commands yourself, and ask each reviewer for its results only, never for the command's output: that output holds the reviewers' rubrics, which must stay out of the writer's context.
2. Each subagent returns a cold read (a teach-back and concrete suggestions to improve clarity, structure, or conciseness), a fact check (one verdict per claim), or both. In one pass, apply the cold-read suggestions that improve clarity without violating the wiki's conventions or adding uncited facts, and fix every fact-check verdict other than `supported`, never deleting a cited fact that holds or adding an uncited one: weaken an `overstated` claim to what the source says, correct a `wrong_locator`, remove or re-source a `contradicted` or `not_found` one, cite or remove a `needs_source` sentence, and narrow an `overreach` one to what the evidence supports, marked as an inference, or remove it. Fix the page if the teach-back misstates its point; leave `unreachable` claims and any `Outside this edit` notes for your report.
3. Re-run `check` on the pages you fixed. One round of fixes is enough, unless you cited a new source or rewrote a flagged claim beyond what its verdict asked: then spawn one more fresh reviewer for that page with the message "Run `uv run <this script> factcheck -w <wiki> <page>` and follow its output."
4. Settle the frontmatter `status` of each listed page not marked `(stays draft)`: `stable` (or no `status` line, which means the same) when no fact-check issue (`unreachable` claims included) or cold-read misreading is left open, else `draft`. Claims not fact-checked because their footnote has no link, `Outside this edit` notes, and cold-read suggestions skipped to respect wiki conventions do not count as open. Mark any page you could not review `draft`.
5. In your final report, list each page left `draft` with what stays open on it, and any claims not fact-checked.
6. Commit, as below.
"""

LOCK_REVIEW_STEPS = """\
Next:
1. Spawn one fresh subagent (not a fork of you; it must not edit the wiki) per page above, never a separate one for a fact check that page's message already hands on, all in parallel, each given only its message (the quoted line) verbatim. Never run those commands yourself, and ask each reviewer for its results only, never for the command's output: that output holds the reviewers' rubrics, which must stay out of the writer's context.
2. As soon as a page's reviewer returns, and before you edit that page, record its verdicts: `{reviewed} <page> --flagged <id>,<id>` with the ids of every verdict other than `supported` or `ok` (leave `--flagged` out when there are none). Everything not flagged then counts as reviewed and is not read again. Never record a page no reviewer has read; one listed only for claims whose footnote has no link needs no reviewer.
3. Fix the page in one pass: apply the cold-read suggestions that improve clarity without violating the wiki's conventions or adding uncited facts, and fix every flagged statement, never deleting a cited fact that holds or adding an uncited one: weaken an `overstated` claim to what the source says, correct a `wrong_locator`, remove or re-source a `contradicted` or `not_found` one, cite or remove a `needs_source` sentence, and narrow an `overreach` one to what the evidence supports, marked as an inference, or remove it. Fix the page if the teach-back misstates its point; leave `unreachable` claims and any `Outside this edit` notes for your report.
4. Run `check` on the pages you fixed. If every fix stays within what its verdict asked, record the page again with `{reviewed} <page>`; statements you left alone stay flagged. If you cited a new source or rewrote a claim beyond its verdict, first spawn one more fresh reviewer for that page with the message "Run `{factcheck} <page>` and follow its output.", which covers only the rewritten statements, and record its verdicts as in step 2.
5. Settle each page's frontmatter `status`: `stable` (or no `status` line, which means the same) when `reviewed` says nothing is left on it and no cold-read misreading is open, else `draft`.
6. In your final report, list each page left `draft` with what stays open on it, and any claims not fact-checked.
7. Commit, as below.
"""

COMMIT_STEP = f"""\
next: commit only the files you changed locally (local commits are part of the Podarcis workflow; do not wait to be asked unless the user forbade commits), even if other uncommitted edits exist (`git -C <wiki-path> add <files> && git -C <wiki-path> commit && git -C <wiki-path> status -sb`), keeping the user's Git identity as the author and ending the message with these trailers:
  Co-Authored-By: <your model's identity>
  Made-With: Podarcis {VERSION} 🦎
"""


def review_cmd(
    wiki: Path, paths: list[str] | None = None, coldread: bool = True, factcheck: bool = True,
) -> list[dict[str, object]]:
    """List the cold reads and fact checks that uncommitted edits need, each with the message to send its subagent.

    Any page with new prose (never a reserved page or a glossary) is cold-read, on an edited page only for its new
    text; any page with a new or re-cited claim that links its
    source, or a new uncited sentence outside a glossary, is fact-checked: by the same subagent after its cold read, or alone. Claims
    whose footnotes have no link cannot be opened, so they are listed as unchecked. coldread and factcheck switch the
    two reads off (config `subagents`); pages left unreviewed that way are listed as disabled. With paths, only pages
    at or under them are listed, so uncommitted edits that are not yours stay out of the review; drafts there are listed
    for a whole review even when unchanged, which is how a draft gets reviewed for promotion.

    With podarcis.lock, committed text that has not passed review counts as well. Naming a page also checks again the
    statements an earlier fact check flagged; without paths, drafts that are already pushed are listed as backlog only.
    """
    wiki = wiki.resolve()
    locked = (wiki / LOCK_NAME).is_file()
    unpushed = _git_unpushed(wiki) if locked and not paths else None
    script = Path(__file__).resolve()
    tasks: list[dict[str, object]] = []
    for page, change in _review_changes(wiki).items():
        if not change['changed'] and not paths:
            continue
        claims, uncited = _checkable(change, flagged=bool(paths))
        checkable = len(claims)
        unlinked = sum(not any(s['key'] for s in c['sources']) for c in change['claims'])
        wants_cold = bool(change['new_words']) and not change['glossary']
        wants_fact = bool(claims or uncited)
        if unpushed is not None and change['draft'] and page not in unpushed:
            if wants_cold or wants_fact:
                tasks.append({'page': page, 'task': 'backlog'})
            continue
        cold, fact = wants_cold and coldread, wants_fact and factcheck
        again = ' --flagged' if fact and any(i['flagged'] for i in (*claims, *uncited)) else ''
        run = lambda cmd: f'Run `uv run "{script}" {cmd}{again} -w "{wiki}" "{page}"` and follow its output.'
        if cold:  # the cold-read brief hands on the fact check unless it is switched off
            tasks.append({'page': page, 'task': 'coldread', 'whole': change['whole'], 'stays_draft': change['stays_draft'], 'new_words': change['new_words'], 'claims': checkable if fact else 0,
                          'uncited': len(uncited) if fact else 0, 'message': run('coldread' if fact else 'coldread --no-factcheck')})
        elif fact:
            tasks.append({'page': page, 'task': 'factcheck', 'stays_draft': change['stays_draft'], 'claims': checkable, 'uncited': len(uncited), 'message': run('factcheck')})
        if (wants_cold and not coldread) or (wants_fact and not factcheck):
            tasks.append({'page': page, 'task': 'disabled', 'reads': [r for r, w, on in (('cold read', wants_cold, coldread), ('fact check', wants_fact, factcheck)) if w and not on]})
        if unlinked:
            tasks.append({'page': page, 'task': 'unchecked', 'claims': unlinked})
    if paths:
        tasks = _filter_report({'errors': [], 'warnings': tasks, 'stats': {}}, wiki, paths)['warnings']
    return tasks


FOOTER_HOWTO = 'fill in the counts (e.g. "3 pages, 1 source"; drop a zero count) and paste it as the last line'
GIT_HOWTO = 'Git counts go stale: before reusing the line in a later answer, take them again from `git -C <wiki-path> status -sb`, or drop Git'


def footer_line(
    name: str, errors: int = 0, updated_from: str | None = None, git: dict | None = None, committing: bool = False,
    unreviewed: int = 0,
) -> str:
    """The branded line that ends an answer; the agent fills in the pages and sources it consulted.

    With committing, a commit comes before the answer, so the agent also fills in the git counts, from the status after it.
    """
    if git and committing:
        counts = ['<n> uncommitted', '<n> to push'] if git['has_upstream'] else ['<n> uncommitted']
    else:
        counts = [f'{git[k]} {label}' for k, label in (('dirty_count', 'uncommitted'), ('ahead', 'to push')) if git[k]] if git else []
    state = f' · Git: {", ".join(counts)}' if counts else ''
    review = f' · Unreviewed: {unreviewed} page{"s" if unreviewed != 1 else ""}' if unreviewed else ''
    status = f' · Status: {errors} check error{"s" if errors != 1 else ""}' if errors else ''
    updated = f' (updated from {updated_from}, [what\'s new]({CHANGES_URL}))' if updated_from else ''
    return f'> 🦎  _**Podarcis {VERSION}**{updated} | {name} · Consulted: <pages>, <sources>{state}{review}{status}_'


def factcheck_cmd(wiki: Path, page: str, flagged: bool = False) -> str:
    """Build a fact-checker's brief: its instructions, the page's new or re-cited claims that cite a linked source, and its
    new uncited sentences, so an inference that outruns the cited evidence cannot pass by carrying no footnote. With flagged, it also lists again
    the statements an earlier fact check flagged."""
    wiki = wiki.resolve()
    path = Path(page).expanduser()
    path = (path if path.is_absolute() else wiki / path).resolve()
    if not path.is_file() or not path.is_relative_to(wiki):
        raise FileNotFoundError(f'Page not found in wiki: {page}.')
    rel = path.relative_to(wiki).as_posix()
    change = _review_changes(wiki).get(rel, {})
    claims, new_uncited = _checkable(change, flagged)
    if not claims and not new_uncited:
        raise ValueError(f'{rel} has no new claims with a linked source or new uncited sentences since its last review.')

    items: list[str] = []
    for claim in claims:
        lines = [f'{claim["id"]}. "{claim["marked"]}"']
        if claim['before']:
            lines.append(f'   Preceded by: "{claim["before"]}"')
        for s in claim['sources']:
            text = re.sub(
                r'\]\((/[^)\s]+)\)',
                lambda m: m.group(0) if Path(m.group(1)).exists() else f']({wiki}{m.group(1)})',
                s['text'],
            )  # local files: wiki-root links to absolute paths, preserving existing filesystem paths
            lines.append(f'   [^{s["ref"]}]: {text or "(missing definition)"}')
            urls = re.findall(r'\]\(([^)\s]+)\)', s['text']) + HTTP_URL_RE.findall(s['text'])
            keys = dict.fromkeys(k for k in map(source_key, urls) if k)
            for k in keys:
                found = [str(f) for f in (sources_dir() / f'{k}.md', sources_dir() / f'{k}.pdf') if f.is_file()]
                if found:
                    for ext in ('pdf', 'md', 'json'):  # mark the paper as used, so prune_sources keeps it longest
                        if (sources_dir() / f'{k}.{ext}').is_file():
                            os.utime(sources_dir() / f'{k}.{ext}')
                    lines.append(f'   Local copy: {", ".join(found)}')
                    break
        items.append('\n'.join(lines))

    scripts = Path(__file__).resolve().parent
    instructions = (scripts.parent / 'prompts' / 'fact_check.md').read_text(encoding='utf-8').replace('<scripts>', str(scripts))
    meta = read_front_matter(path)[0] or {}
    title = str(meta.get('title') or path.stem.replace('_', ' '))
    uncited = [
        f'{s["id"]}. "{s["marked"]}"' + (f'\n   Preceded by: "{s["before"]}"' if s['before'] else '')
        for s in new_uncited
    ]
    if uncited:
        items += ['--- UNCITED NEW SENTENCES ---', *uncited]
    return '\n\n'.join([instructions.strip(), f'--- CLAIMS: {title} ({rel}) ---', *items, '--- END ---']) + '\n'


def mv_cmd(wiki: Path, src: str | list[str], dst: str, section: str | None = None) -> dict[str, object]:
    """Move one or more pages/folders, rewrite relative links wiki-wide, and move index.md entries.

    Relative src/dst are wiki-relative. When multiple sources are given, dst must be an existing
    directory or end with '/'. Only moved entries' index lines are touched: they keep their curated
    text, leave old index.md files, and land in the destination index.md (under `## <section>`
    when given, else at the end). Missing index.md files are created.
    """
    wiki = wiki.resolve()
    srcs = [src] if isinstance(src, str) else list(src)
    if not srcs:
        raise ValueError('mv requires at least one source.')
    batch = len(srcs) > 1
    dst_base = (wiki / dst).resolve()
    if batch and not (dst_base.is_dir() or dst.endswith('/')):
        raise ValueError('Moving multiple items requires a destination folder ending in / or an existing directory.')

    moves: list[tuple[Path, Path]] = []
    seen_srcs: list[Path] = []
    seen_dsts: set[Path] = set()
    for s in srcs:
        src_p = (wiki / s).resolve()
        if src_p == wiki or not src_p.is_relative_to(wiki) or not src_p.exists():
            raise FileNotFoundError(f'No page or folder {s} in wiki {wiki}.')
        if src_p.is_file() and (src_p.suffix != '.md' or src_p.name in RESERVED):
            raise ValueError('mv moves concept pages (.md) or folders; to move an index.md, move its folder.')
        if any(src_p == prev or src_p.is_relative_to(prev) or prev.is_relative_to(src_p) for prev in seen_srcs):
            raise ValueError(f'Duplicate or nested source in batch move: {s}.')
        seen_srcs.append(src_p)
        dst_p = dst_base / src_p.name if (batch or dst_base.is_dir() or dst.endswith('/')) else dst_base
        if not dst_p.is_relative_to(wiki) or dst_p.is_relative_to(src_p):
            raise ValueError(f'Destination {dst} must be inside the wiki and outside {s}.')
        if dst_p.exists():
            raise FileExistsError(f'Destination already exists: {dst_p.relative_to(wiki).as_posix()}.')
        if dst_p in seen_dsts:
            raise FileExistsError(f'Destination collision in batch move: {dst_p.relative_to(wiki).as_posix()}.')
        if src_p.is_file() and dst_p.suffix != '.md':
            raise ValueError('A moved page must keep the .md extension.')
        seen_dsts.add(dst_p)
        moves.append((src_p, dst_p))

    rel = lambda p: p.relative_to(wiki).as_posix()

    def new_path(p: Path) -> Path:
        for sp, dp in moves:
            if p.is_relative_to(sp):
                return dp / p.relative_to(sp)
        return p

    def rewrite(text: str, old_dir: Path, new_dir: Path) -> tuple[str, int]:
        count = 0

        def sub(m: re.Match) -> str:
            nonlocal count
            raw = m.group(2)
            target = urllib.parse.unquote(raw)
            if re.match(r'^(?:[a-z][a-z0-9+.-]*:|#)', target, re.I):
                return m.group(0)
            file_part, hash_, frag = target.partition('#')
            if file_part.startswith('/'):
                old_abs = (wiki / file_part.lstrip('/')).resolve()
                if not old_abs.is_relative_to(wiki) or new_path(old_abs) == old_abs:
                    return m.group(0)
                new = '/' + new_path(old_abs).relative_to(wiki).as_posix() + ('/' if file_part.endswith('/') else '') + hash_ + frag
                count += 1
                return m.group(1) + (urllib.parse.quote(new, safe='/#') if raw != target else new)
            old_abs = (old_dir / file_part).resolve()
            new_rel = os.path.relpath(new_path(old_abs), new_dir)
            if os.path.normpath(new_rel) == os.path.normpath(file_part):
                return m.group(0)
            if not new_rel.startswith('../'):
                new_rel = './' + new_rel
            if file_part.endswith('/'):
                new_rel += '/'
            new = new_rel + hash_ + frag
            count += 1
            return m.group(1) + (urllib.parse.quote(new, safe='/#') if raw != target else new)

        parts = re.split(r'(`[^`]*`)', text)
        for i in range(0, len(parts), 2):
            parts[i] = re.sub(r'(\]\()([^)\s]+)', sub, parts[i])
        return ''.join(parts), count

    # 1. Take moved entries' lines out of their old folder's index.md (rewritten for their new home).
    index_info: dict[str, object] = {}
    removed_from: list[str] = []
    entries_to_add: list[tuple[Path, str]] = []
    for src_p, dst_p in moves:
        entry_line = None
        old_parent, new_parent = src_p.parent, dst_p.parent
        if new_parent != old_parent:
            old_index = old_parent / 'index.md'
            if old_index.is_file():
                lines = old_index.read_text(encoding='utf-8').splitlines(keepends=True)
                for i, line in enumerate(lines):
                    targets = {(old_parent / urllib.parse.unquote(t)).resolve() for t in re.findall(r'\]\(([^)\s#]+)', line)}
                    if LIST_ITEM_RE.match(line) and targets & {src_p, src_p / 'index.md'}:
                        entry_line = rewrite(line, old_parent, new_parent)[0]
                        del lines[i]
                        old_index.write_text(''.join(lines), encoding='utf-8')
                        if rel(old_index) not in removed_from:
                            removed_from.append(rel(old_index))
                        break
            if entry_line is None:
                if src_p.is_dir():
                    head = next((l[2:].strip() for l in (src_p / 'index.md').read_text(encoding='utf-8').splitlines()
                                 if l.startswith('# ')), None) if (src_p / 'index.md').is_file() else None
                    entry_line = f'- [{head or dst_p.name.replace("_", " ").capitalize()}](./{dst_p.name}/index.md)\n'
                else:
                    meta = read_front_matter(src_p)[0] or {}
                    desc = str(meta.get('description') or '').strip()
                    title = str(meta.get('title') or '').strip() or dst_p.stem.replace('_', ' ').capitalize()
                    entry_line = f'- [{title}](./{dst_p.name})' + (f' — {desc}' if desc else '') + '\n'
            entries_to_add.append((new_parent, entry_line))

    # 2. Rewrite links in every page (links into moved trees, across moved trees, and out of them).
    links: dict[str, int] = {}
    for f in iter_markdown_files(wiki):
        lines = f.read_text(encoding='utf-8').splitlines(keepends=True)
        old_dir, new_dir = f.parent, new_path(f).parent
        total = 0
        for idx, _ in strip_fences(lines):
            lines[idx - 1], n = rewrite(lines[idx - 1], old_dir, new_dir)
            total += n
        if total:
            f.write_text(''.join(lines), encoding='utf-8')
            links[rel(new_path(f))] = total

    # 3. Move, then file entries into the destination index.md (creating index stubs as needed).
    for src_p, dst_p in moves:
        dst_p.parent.mkdir(parents=True, exist_ok=True)
        src_p.rename(dst_p)
    created: list[str] = []

    def insert(idx: Path, line: str, heading: str | None) -> None:
        lines = idx.read_text(encoding='utf-8').splitlines(keepends=True)
        if lines and not lines[-1].endswith('\n'):
            lines[-1] += '\n'
        pos = len(lines)
        if heading:
            start = next((i for i, l in enumerate(lines)
                          if (m := HEADING_RE.match(l)) and m.group(2).strip().lower() == heading.strip().lower()), None)
            if start is None:
                while lines and not lines[-1].strip():
                    lines.pop()
                lines += ['\n', f'## {heading}\n']
                pos = len(lines)
            else:
                level = len(HEADING_RE.match(lines[start]).group(1))
                pos = next((i for i in range(start + 1, len(lines))
                            if (m := HEADING_RE.match(lines[i])) and len(m.group(1)) <= level), len(lines))
        while pos > 0 and not lines[pos - 1].strip():
            pos -= 1
        block = [line]
        if pos > 0 and not LIST_ITEM_RE.match(lines[pos - 1]):
            block.insert(0, '\n')
        if pos < len(lines) and lines[pos].strip():
            block.append('\n')
        lines[pos:pos] = block
        idx.write_text(''.join(lines), encoding='utf-8')

    def ensure_index(d: Path) -> Path:
        idx = d / 'index.md'
        if not idx.exists():
            title = d.name.replace('_', ' ').capitalize()
            idx.write_text(f'# {title}\n', encoding='utf-8')
            created.append(rel(idx))
            if d != wiki:
                insert(ensure_index(d.parent), f'- [{title}](./{d.name}/index.md)\n', None)
        return idx

    added_lines: list[str] = []
    added_index: Path | None = None
    for new_parent, entry_line in entries_to_add:
        added_index = ensure_index(new_parent)
        insert(added_index, entry_line, section)
        added_lines.append(entry_line.strip())

    if created:
        index_info['created'] = created
    if batch:
        if removed_from:
            index_info['removed_from'] = removed_from
        if added_index is not None:
            index_info.update({'added_to': rel(added_index), 'lines': added_lines, 'section': section})
        result: dict[str, object] = {
            'moved': [f'{rel(s)} -> {rel(d)}' for s, d in moves],
            'links_rewritten': links,
            'index': index_info,
        }
        emptied = []
        for src_p, _ in moves:
            old_parent = src_p.parent
            if old_parent != wiki and old_parent.is_dir() and not any(
                p.name != 'index.md' for p in old_parent.iterdir() if p.suffix == '.md' or p.is_dir()
            ):
                ep = rel(old_parent)
                if ep not in emptied:
                    emptied.append(ep)
        if emptied:
            result['emptied_folders'] = emptied
        return result

    if removed_from:
        index_info['removed_from'] = removed_from[0]
    if added_index is not None:
        index_info.update({'added_to': rel(added_index), 'line': added_lines[0], 'section': section})
    result = {'moved': f'{rel(moves[0][0])} -> {rel(moves[0][1])}', 'links_rewritten': links, 'index': index_info}
    old_parent = moves[0][0].parent
    if old_parent != wiki and old_parent.is_dir() and not any(
        p.name != 'index.md' for p in old_parent.iterdir() if p.suffix == '.md' or p.is_dir()
    ):
        result['emptied_folder'] = rel(old_parent)
    return result


def _git_info(wiki: Path) -> dict[str, object] | None:
    """Return compact git state for a wiki, or None if it is not inside a git work tree."""
    try:
        top = subprocess.run(
            ['git', '-C', str(wiki), 'rev-parse', '--show-toplevel'],
            capture_output=True, text=True, check=False,
        )
        if top.returncode != 0:
            return None
        head = subprocess.run(
            ['git', '-C', str(wiki), 'rev-parse', '--abbrev-ref', 'HEAD'],
            capture_output=True, text=True, check=False,
        )
        if head.returncode == 0:
            branch = head.stdout.strip()
        else:
            sym = subprocess.run(
                ['git', '-C', str(wiki), 'symbolic-ref', '--short', 'HEAD'],
                capture_output=True, text=True, check=True,
            )
            branch = sym.stdout.strip()
        porcelain = subprocess.run(
            ['git', '-C', str(wiki), 'status', '--porcelain'],
            capture_output=True, text=True, check=True,
        ).stdout.splitlines()
        remotes = subprocess.run(
            ['git', '-C', str(wiki), 'remote'],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        # The remote branch exists only after a first push (or a non-empty clone); without it this fails.
        ahead = subprocess.run(
            ['git', '-C', str(wiki), 'rev-list', '--count', '@{u}..HEAD'],
            capture_output=True, text=True, check=False,
        )
    except (subprocess.CalledProcessError, OSError):
        return None
    return {
        'branch': branch,
        'dirty': len(porcelain) > 0,
        'dirty_count': len(porcelain),
        'has_remote': bool(remotes),
        'has_upstream': ahead.returncode == 0,
        'ahead': int(ahead.stdout or 0),
    }


def _git_pull_rebase(wiki: Path, git_info: dict | None, git_installed: bool) -> dict[str, object]:
    """Pull with rebase only for a clean work tree with an upstream; never touch uncommitted changes."""
    if not git_installed or git_info is None:
        return {'action': 'skipped', 'reason': 'no_git'}
    if git_info['dirty']:
        return {'action': 'skipped', 'reason': 'dirty'}
    if not git_info['has_remote']:
        return {'action': 'skipped', 'reason': 'no_remote'}
    if not git_info['has_upstream']:
        return {'action': 'skipped', 'reason': 'no_upstream'}
    res = subprocess.run(
        ['git', '-C', str(wiki), 'pull', '--rebase'],
        capture_output=True, text=True, check=False,
    )
    if res.returncode == 0:
        return {'action': 'pulled', 'detail': (res.stdout or res.stderr).strip()}
    # Only a rebase left in progress is a conflict; a fetch that fails (offline, sandbox, no VPN) leaves the local copy usable.
    git_dir = Path(subprocess.run(['git', '-C', str(wiki), 'rev-parse', '--absolute-git-dir'],
                                  capture_output=True, text=True, check=False).stdout.strip() or wiki / '.git')
    in_rebase = any((git_dir / name).exists() for name in ('rebase-merge', 'rebase-apply'))
    return {'action': 'conflict' if in_rebase else 'failed', 'detail': (res.stderr or res.stdout).strip()}


def _summarize_report(report: dict[str, object]) -> dict[str, object]:
    errors = report['errors']
    warnings = report['warnings']
    stats = report['stats']
    return {
        'ok': report['ok'],
        'pages': stats['pages'],
        'errors': len(errors),
        'warnings': len(warnings),
        'error_codes': dict(Counter(e['code'] for e in errors)),
        'warning_codes': dict(Counter(w['code'] for w in warnings)),
        'abstract_only': len(stats['abstract_only']),
    }


def _parse_semver(version: str) -> tuple[int, int, int] | None:
    m = SEMVER_RE.match(version.strip())
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def _fetch_latest_version(timeout: float = UPDATE_CHECK_TIMEOUT) -> str | None:
    """Return the X.Y.Z that VERSION holds on GitHub's main, or None; the file's first 2 KiB hold it."""
    req = urllib.request.Request(
        LATEST_SCRIPT_URL,
        headers={'User-Agent': f'podarcis/{VERSION}', 'Range': 'bytes=0-2047'},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            head = resp.read(2048).decode('utf-8', errors='replace')
    except (OSError, urllib.error.URLError, ValueError):
        return None
    m = VERSION_LINE_RE.search(head)
    return m.group(1) if m else None


def _update_command(skill_dir: Path) -> str:
    if (skill_dir / '.git').exists():
        return f'git -C {skill_dir} pull'
    return 'npx skills update'


def _check_for_update(
    config_path: Path,
    skill_dir: Path | None = None,
    now: float | None = None,
) -> dict[str, str] | None:
    """Return what to tell the user, else None: 'updated_from' on the first open after Podarcis got newer, and
    'latest'/'command' once per newer GitHub release (checked every 24h), so a declined update is not offered again."""
    if os.environ.get('PODARCIS_NO_UPDATE_CHECK', '').strip().lower() in ('1', 'true', 'yes'):
        return None
    cache_path = config_path.parent / 'update_check.json'
    cached: dict[str, object] = {}
    try:
        if cache_path.is_file():
            raw = json.loads(cache_path.read_text(encoding='utf-8'))
            if isinstance(raw, dict):
                cached = raw
    except (OSError, ValueError):
        cached = {}
    state = dict(cached)

    ts = time.time() if now is None else now
    checked_at = cached.get('checked_at')
    latest = cached.get('latest') if isinstance(cached.get('latest'), str) else None
    if not (isinstance(checked_at, (int, float)) and ts - float(checked_at) < UPDATE_CHECK_TTL):
        latest = _fetch_latest_version() or latest
        state.update({'checked_at': ts, 'latest': latest})

    info: dict[str, str] = {}
    current_v = _parse_semver(VERSION)
    seen = cached.get('seen') if isinstance(cached.get('seen'), str) else None
    seen_v = _parse_semver(seen) if seen else None
    if seen_v and current_v and seen_v < current_v:
        info['updated_from'] = seen
    state['seen'] = VERSION
    latest_v = _parse_semver(latest) if latest else None
    if latest_v and current_v and latest_v > current_v and cached.get('offered') != latest:
        resolved_dir = skill_dir or Path(__file__).resolve().parent.parent
        info.update({'current': VERSION, 'latest': latest, 'command': _update_command(resolved_dir)})
        state['offered'] = latest

    if state != cached:
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(state), encoding='utf-8')
        except OSError:
            pass
    return info or None


def open_cmd(
    wiki: Path,
    config_path: Path,
    *,
    sync: bool = True,
) -> dict[str, object]:
    """Open a wiki session: optionally sync, then return git state, policy, health, and capped index."""
    if not wiki.is_dir():
        raise FileNotFoundError(f'Wiki directory not found: {wiki}.')
    entries = load_registry()
    reg_name: str | None = None
    read_only = False
    for name, info in entries.items():
        if Path(info['path']).expanduser().resolve() == wiki:
            reg_name = name
            read_only = bool(info['read_only'])
            break
    config_warnings: list[dict[str, object]] = []
    cfg = load_config(config_path, wiki, warnings=config_warnings)
    git_installed = shutil.which('git') is not None
    git_info = _git_info(wiki)
    sync_result = (
        _git_pull_rebase(wiki, git_info, git_installed)
        if sync else None
    )
    if sync_result and sync_result['action'] == 'pulled':
        git_info = _git_info(wiki)
    # The skill copies the topics from podarcis.yaml; rewrite it when they changed (e.g. a pull brought new ones).
    topics_missing = False
    if reg_name:
        info = load_registry()[reg_name]
        if not info['topics']:
            topics_missing = True
        elif info['description'] != WIKI_DESCRIPTION.format(topics=info['topics']):
            _write_wiki_skill(reg_name, wiki, read_only)
    pending = pending_reviews(wiki, **cfg['subagents'])
    report = check_cmd(
        wiki,
        int(cfg['max_words']),
        int(cfg['max_sections']),
        cfg['allowed_sources'],
        max_pages_per_dir=int(cfg['max_pages_per_dir']),
        search_mode=str(cfg['search_mode']),
        max_list_item_words=int(cfg['max_list_item_words']),
        ignore_warnings=cfg['ignore_warnings'],
        error_on_warnings=cfg['error_on_warnings'],
        types=cfg['types'], subagents=cfg['subagents'], pending=pending,
    )
    if config_warnings:
        report['warnings'] = config_warnings + report['warnings']
    agents_path = wiki / 'AGENTS.md'
    result: dict[str, object] = {
        'name': reg_name,
        'path': str(wiki),
        'read_only': read_only,
        'agents_md': agents_path.is_file(),
        'git_installed': git_installed,
        'git': git_info,
        'policy': {'search_mode': cfg['search_mode'], 'allowed_sources': cfg['allowed_sources'], 'types': cfg['types']},
        'health': _summarize_report(report),
        'update': _check_for_update(config_path) if cfg['check_updates'] else None,
    }
    try:
        prune_sources(int(cfg['source_cache_mb']) * 2**20)
    except OSError:
        pass  # a full or read-only cache must not stop a session
    if agents_path.is_file():
        agents_text = agents_path.read_text(encoding='utf-8', errors='replace')
        if len(agents_text.splitlines()) <= OPEN_AGENTS_MD_LIMIT:
            result['agents_md_content'] = agents_text
            result['agents_md_truncated'] = False
        else:
            result['agents_md_truncated'] = True
    if sync:
        result['sync'] = sync_result
    # Conditional instructions live here, printed only when they apply, rather than as rules in SKILL.md.
    script = Path(__file__).resolve()
    git = result['git']
    steps: list[str] = []
    if not result['git_installed']:
        steps.append('Stop: ask the user to install git (https://git-scm.com/downloads).')
    elif git is None and not read_only:
        steps.append(f'Before editing, version it: git init -q "{wiki}"' if reg_name else
                     f'Before editing, add it (this also versions it): uv run "{script}" wiki add <name> "{wiki}" --topics "<topics>"')
    if sync_result == {'action': 'skipped', 'reason': 'dirty'}:
        steps.append('Sync skipped (uncommitted changes): ask the user before pulling.')
    if sync_result and sync_result['action'] == 'conflict':
        steps.append('Stop: ask the user how to resolve the sync conflict before doing anything else.')
    if sync_result and sync_result['action'] == 'failed':
        steps.append('Sync failed (see the sync line): answer from the local copy and tell the user it may be behind the remote.')
    if topics_missing:
        steps.append('No topics in podarcis.yaml: ask its maintainers to add them.' if read_only else
                     f'No topics in podarcis.yaml: ask the user what this wiki covers, then run: uv run "{script}" wiki set {reg_name} --topics "<topics>"')
    if read_only:
        steps.append('Read-only: answer from its pages; never edit, garden, commit, or push it, and tell the user so if they ask to.')
    else:
        if git is not None and not git['has_remote']:
            steps.append(f'No remote: when you finish, offer to connect one with: git -C "{wiki}" remote add origin <url>')
        if git is not None and not (wiki / LOCK_NAME).exists() and not _lock_deleted(wiki) and any(
            p.name not in RESERVED for p in iter_markdown_files(wiki)
        ):
            steps.append(f'No {LOCK_NAME}, so every edit is reviewed before its commit: after answering, offer once to start one, which '
                         f'moves reviews to before a push and never repeats them: uv run "{script}" reviewed --init -w "{wiki}"')
    edited = [page for page, p in pending.items() if not p['draft']]
    result['unreviewed'] = {'pages': edited, 'drafts': len(pending) - len(edited)}
    result['next'] = steps
    result['footer'] = footer_line(reg_name or wiki.name, updated_from=(result['update'] or {}).get('updated_from'), git=git,
                                   unreviewed=len(edited))
    items = index_cmd(wiki, pending=pending)
    if len(items) <= OPEN_INDEX_LIMIT:
        result['index'] = items
        result['index_truncated'] = False
    else:
        result['index_truncated'] = True
        result['index_folders'] = dict(Counter(
            item['path'].split('/')[0] if '/' in item['path'] else '.' for item in items
        ))
    return result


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


def _source_matches(url: str, pattern: str) -> bool:
    """Match a footnote URL against a domain, URL prefix, or regex (re:/^)."""
    if pattern.startswith('re:') or pattern.startswith('^'):
        regex = pattern[3:] if pattern.startswith('re:') else pattern
        return bool(re.search(regex, url))
    url_norm = re.sub(r'^(https?://[^/?#]+)', lambda m: m.group(1).lower(), url, flags=re.I)
    if '://' in pattern:
        pat_norm = re.sub(r'^(https?://[^/?#]+)', lambda m: m.group(1).lower(), pattern, flags=re.I)
        if pat_norm.endswith('/'):
            return url_norm.startswith(pat_norm)
        return url_norm == pat_norm or (url_norm.startswith(pat_norm) and url_norm[len(pat_norm)] in '/?#')
    if '/' in pattern:
        host_part, _, rest = pattern.partition('/')
        pat_norm = f'{host_part.lower()}/{rest}'
        target = re.sub(r'^https?://', '', url_norm, flags=re.I)
        if pat_norm.endswith('/'):
            return target.startswith(pat_norm)
        return target == pat_norm or (target.startswith(pat_norm) and target[len(pat_norm)] in '/?#')
    d = pattern.lower().lstrip('.')
    host = (urllib.parse.urlparse(url).hostname or '').lower()
    return bool(host and (host == d or host.endswith(f'.{d}')))


def check_cmd(
    wiki: Path,
    max_words: int = 8000,
    max_sections: int = 6,
    allowed_sources: list[str] | None = None,
    check_urls: bool = False,
    max_pages_per_dir: int = 10,
    search_mode: str = 'open',
    max_list_item_words: int = 40,
    ignore_warnings: list[str] | None = None,
    error_on_warnings: list[str] | None = None,
    types: list[str] | None = None,
    render_timelines: bool = False,
    subagents: dict[str, bool] | None = None,
    pending: dict[str, dict[str, object]] | None = None,
) -> dict[str, object]:
    """Validate OKF conformance, citations, relative links, anchors, and Wikipedia-style health.

    With render_timelines, redraw the SVG of every timeline table whose table changed, instead of warning. pending is
    what pending_reviews returns for the reads in subagents, when the caller already has it.
    """
    if not wiki.is_dir():
        raise FileNotFoundError(f'Wiki directory not found: {wiki}.')
    wiki = wiki.resolve()
    sources = [s.strip() for s in (allowed_sources or []) if s.strip()]
    # `path:` entries allow footnotes to cite local files under those folders (such as another wiki); the rest match URLs.
    source_roots = [(wiki / s[5:].strip()).resolve() for s in sources if s.startswith('path:')]
    url_sources = [s for s in sources if not s.startswith('path:')]
    all_md = [p for p in iter_markdown_files(wiki) if p.name not in {'AGENTS.md', 'README.md'}]
    errors: list[dict[str, object]] = []
    warnings: list[dict[str, object]] = []
    abstract_only: list[dict[str, str]] = []
    source_meta: dict[str, dict | None] = {}

    def _load_meta(key: str) -> dict | None:
        if key not in source_meta:
            meta_path = sources_dir() / f'{key}.json'
            try:
                data = json.loads(meta_path.read_text(encoding='utf-8'))
                source_meta[key] = data if isinstance(data, dict) else None
            except (OSError, ValueError):
                source_meta[key] = None
        return source_meta[key]

    required_index_dirs: set[Path] = {wiki}
    for p in all_md:
        cur = p.parent
        while cur != wiki and cur.is_relative_to(wiki):
            required_index_dirs.add(cur)
            cur = cur.parent
    for d in sorted(required_index_dirs, key=lambda p: p.relative_to(wiki).as_posix()):
        if not (d / 'index.md').is_file():
            idx_rel = (d / 'index.md').relative_to(wiki).as_posix()
            msg = 'Missing wiki index.md.' if d == wiki else f'Missing subfolder index.md for {d.relative_to(wiki).as_posix()}/.'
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
    glossaries = {p: g for p in all_md if (g := read_glossary(p)) is not None}

    concept_paths = [p for p in all_md if p.name not in RESERVED]
    dir_counts: Counter[Path] = Counter(p.parent for p in concept_paths)
    for d in sorted(dir_counts, key=lambda p: p.relative_to(wiki).as_posix()):
        count = dir_counts[d]
        if count > max_pages_per_dir:
            idx_rel = (d / 'index.md').relative_to(wiki).as_posix()
            label = 'root folder' if d == wiki else f'folder {d.relative_to(wiki).as_posix()}/'
            warnings.append({
                'code': 'folder_too_crowded',
                'page': idx_rel,
                'message': f'{count} concept pages in {label} exceeds {max_pages_per_dir}; group related pages into subfolders with their own index.md.',
            })

    sub_index_paths = [p for p in all_md if p.name == 'index.md' and p.parent != wiki]
    incoming: dict[Path, set[Path]] = {p: set() for p in (*concept_paths, *sub_index_paths)}
    referenced_assets: set[Path] = set()
    url_occurrences: list[tuple[str, int, str, str]] = []
    rendered: list[str] = []
    today = datetime.date.today()

    for path in all_md:
        rel = path.relative_to(wiki).as_posix()
        meta, has_fm, body_start, lines, body_numbered, headings = parsed[path]
        is_reserved = path.name in RESERVED
        # Before the link checks, so a page's image link finds the SVG drawn for it.
        found, written = timeline.sync(path, '\n'.join(lines), today, render_timelines)
        warnings += [{'code': code, 'page': rel, 'line': ln, 'message': msg} for ln, code, msg in found]
        rendered += [w.relative_to(wiki).as_posix() for w in written]

        title = str(meta.get('title') or '').strip() if isinstance(meta, dict) else ''
        if title and path not in glossaries:
            h1s = [(ln, m.group(2).strip()) for ln, text in body_numbered
                   if (m := HEADING_RE.match(text)) and len(m.group(1)) == 1]
            first = next(((ln, text) for ln, text in body_numbered if text.strip()), None)
            first_h1 = HEADING_RE.match(first[1]) if first else None
            if not first_h1 or len(first_h1.group(1)) != 1:
                warnings.append({'code': 'title_h1', 'page': rel, 'line': first[0] if first else body_start + 1,
                                 'message': f'Page must open with "# {title}" right after the frontmatter.'})
            elif first_h1.group(2).strip() != title:
                warnings.append({'code': 'title_h1', 'page': rel, 'line': first[0],
                                 'message': f'H1 "{first_h1.group(2).strip()}" does not match frontmatter title "{title}".'})
            if len(h1s) > 1:
                warnings.append({'code': 'title_h1', 'page': rel, 'line': h1s[1][0],
                                 'message': f'Page has {len(h1s)} H1 headings; keep only the title H1.'})

        # OKF 0.3 §8.1: only the wiki-root index.md may carry bundle metadata (okf_version, title, description, license),
        # and producers SHOULD declare okf_version there.
        if path == wiki / 'index.md' and not (isinstance(meta, dict) and str(meta.get('okf_version') or '').strip()):
            warnings.append({'code': 'missing_okf_version', 'page': rel,
                             'message': 'Root index.md lacks okf_version; open it with ---, okf_version: "0.3", --- lines.'})
        if path.name == 'index.md' and has_fm and path.parent != wiki:
            errors.append({'code': 'index_frontmatter', 'page': rel, 'message': 'Subfolder index.md must not have YAML frontmatter; open with the "# Title" H1.'})
        elif is_reserved and has_fm and meta is None:
            errors.append({'code': 'frontmatter_invalid', 'page': rel, 'message': 'Invalid YAML frontmatter.'})

        if not is_reserved:
            if not has_fm:
                warnings.append({'code': 'frontmatter_missing', 'page': rel, 'message': 'Missing YAML frontmatter, so OKF does not treat this page as a concept.'})
            elif meta is None:
                errors.append({'code': 'frontmatter_invalid', 'page': rel, 'message': 'Invalid YAML frontmatter.'})
            else:
                ptype = meta.get('type')
                if not isinstance(ptype, str) or not ptype.strip():
                    warnings.append({'code': 'missing_type', 'page': rel, 'message': 'Frontmatter lacks a non-empty type, so OKF does not treat this page as a concept.'})
                elif types and ptype.strip() not in types:
                    warnings.append({'code': 'unknown_type', 'page': rel,
                                     'message': f'type {ptype.strip()!r} is not in podarcis.yaml types: {", ".join(types)}.'})
                if not str(meta.get('title') or '').strip():
                    warnings.append({'code': 'missing_title', 'page': rel, 'message': 'Frontmatter lacks title.'})
                if not str(meta.get('description') or '').strip():
                    warnings.append({'code': 'missing_description', 'page': rel, 'message': 'Frontmatter lacks description.'})
                # OKF 0.3 §5: an RFC 3339 full-date (start of that day, UTC) or a date-time with an offset;
                # null or empty means absent, and an unparseable value is never fresh.
                stale_after = meta.get('stale_after')
                if stale_after not in (None, ''):
                    try:
                        if isinstance(stale_after, datetime.datetime):
                            exp = stale_after
                        elif isinstance(stale_after, datetime.date):
                            exp = datetime.datetime.combine(stale_after, datetime.time(), datetime.timezone.utc)
                        elif re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(stale_after)):
                            exp = datetime.datetime.combine(datetime.date.fromisoformat(str(stale_after)), datetime.time(), datetime.timezone.utc)
                        else:
                            exp = datetime.datetime.fromisoformat(str(stale_after).replace('z', 'Z'))
                        if exp.tzinfo is None:
                            raise ValueError('date-time without offset')
                        if exp <= datetime.datetime.now(datetime.timezone.utc):
                            warnings.append({'code': 'stale_after_expired', 'page': rel, 'message': f'stale_after {stale_after} has passed.'})
                    except ValueError:
                        warnings.append({'code': 'invalid_stale_after', 'page': rel, 'message': f'Invalid stale_after date: {stale_after}.'})
                # OKF 0.3 §5.4: any other status value is not stable, so OKF tools filtering to current knowledge drop the page.
                if meta.get('status') not in (None, '', 'draft', 'stable', 'deprecated'):
                    warnings.append({'code': 'unknown_status', 'page': rel,
                                     'message': f'status {meta.get("status")!r} is not draft, stable, or deprecated.'})
                # OKF 0.3 §5.4: superseded_by is one path or URL to the replacement, meaningful only on a deprecated page.
                superseded_by = meta.get('superseded_by')
                if superseded_by not in (None, ''):
                    if meta.get('status') != 'deprecated':
                        warnings.append({'code': 'superseded_not_deprecated', 'page': rel,
                                         'message': 'superseded_by is set but status is not deprecated.'})
                    target = urllib.parse.unquote(str(superseded_by)).partition('#')[0]
                    if not re.match(r'^[a-z][a-z0-9+.-]*:', target, re.I):
                        resolved = ((wiki / target.lstrip('/')) if target.startswith('/') else (path.parent / target)).resolve()
                        if not resolved.is_file() or resolved.suffix.lower() != '.md':
                            errors.append({'code': 'broken_link', 'page': rel,
                                           'message': f'superseded_by {superseded_by} is not a page.'})
                        elif resolved in incoming and resolved != path:
                            incoming[resolved].add(path)

            # Wikipedia's size rule (WP:SIZERULE) counts readable prose: no headings, lists, tables, captions or references.
            prose_words = sum(
                len(text.split()) for _, text in body_numbered
                if not re.match(r'^\s*(?:#|\||\*Figure|\[\^)', text) and not LIST_ITEM_RE.match(text)
            )
            if prose_words > max_words:
                warnings.append({'code': 'page_too_long', 'page': rel,
                                 'message': f'{prose_words} words of prose exceeds {max_words}.'})

            h2_lines = [(ln, text) for ln, text in body_numbered if re.match(r'^##\s+', text)]
            counted_h2 = [(ln, text) for ln, text in h2_lines if not SEE_ALSO_RE.match(text.strip())]
            if len(counted_h2) > max_sections:
                warnings.append({'code': 'too_many_sections', 'page': rel, 'message': f'{len(counted_h2)} sections exceeds {max_sections}.'})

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
        para_buf: list[str] = []
        para_ln = 0
        prev_ln = 0
        prev_para_cited = False
        list_buf: list[str] = []
        list_ln = 0
        list_items = 0
        in_see_also = False
        prev_level = 1
        prev_heading: tuple[int, int, str] | None = None
        sec_has_content = False

        def _flush_para() -> None:
            nonlocal prev_para_cited
            if not para_buf:
                return
            para = ' '.join(para_buf)
            words = len(para.split())
            has_ref = bool(FOOTNOTE_REF_RE.search(para) or REL_MD_LINK_RE.search(para))
            if words >= 25 and not para.endswith(':') and not has_ref and not prev_para_cited:
                warnings.append({
                    'code': 'uncited_paragraph',
                    'page': rel,
                    'line': para_ln,
                    'message': 'Substantial prose paragraph lacks a [^id] footnote or relative wiki link.',
                })
            prev_para_cited = has_ref
            para_buf.clear()

        def _flush_list() -> None:
            nonlocal list_items, prev_para_cited
            if list_buf:
                if list_items >= 3 and not prev_para_cited:
                    joined = ' '.join(list_buf)
                    if len(joined.split()) >= 25 and not FOOTNOTE_REF_RE.search(joined) and not REL_MD_LINK_RE.search(joined):
                        warnings.append({
                            'code': 'uncited_list',
                            'page': rel,
                            'line': list_ln,
                            'message': 'Substantial list block lacks a [^id] footnote or relative wiki link.',
                        })
                list_buf.clear()
                list_items = 0
                prev_para_cited = False

        for ln, text in body_numbered:
            if para_buf and ln != prev_ln + 1:
                _flush_para()
                prev_para_cited = False
            prev_ln = ln
            if not is_reserved:
                s = text.strip()
                hm = HEADING_RE.match(text)
                if hm:
                    level = len(hm.group(1))
                    htitle = hm.group(2).strip()
                    if prev_heading is not None and not sec_has_content and level <= prev_heading[1]:
                        warnings.append({
                            'code': 'empty_section',
                            'page': rel,
                            'line': prev_heading[0],
                            'message': f'Section "{prev_heading[2]}" has no content.',
                        })
                    if level > prev_level + 1:
                        warnings.append({
                            'code': 'skipped_heading_level',
                            'page': rel,
                            'line': ln,
                            'message': f'Heading level H{level} skips from H{prev_level}.',
                        })
                    prev_level = level
                    prev_heading = (ln, level, htitle)
                    sec_has_content = False
                    if level <= 2:
                        in_see_also = bool(SEE_ALSO_RE.match(s))
                    _flush_para()
                    prev_para_cited = False
                elif s and not FOOTNOTE_DEF_RE.match(text):
                    if prev_heading is not None and not sec_has_content and not in_see_also and LIST_ITEM_RE.match(text):
                        warnings.append({
                            'code': 'list_without_intro',
                            'page': rel,
                            'line': ln,
                            'message': f'List opens section "{prev_heading[2]}" without an introductory sentence.',
                        })
                    sec_has_content = True

                if not in_see_also and LIST_ITEM_RE.match(text):
                    if not list_buf:
                        list_ln = ln
                    list_items += 1
                    list_buf.append(s)
                    item = re.sub(r'\]\([^)]*\)', ']', FOOTNOTE_REF_RE.sub('', LIST_ITEM_RE.sub('', text)))
                    if max_list_item_words > 0 and len(item.split()) > max_list_item_words:
                        warnings.append({
                            'code': 'prose_list_item',
                            'page': rel,
                            'line': ln,
                            'message': f'List item is {len(item.split())} words (>{max_list_item_words}); shorten or split the item rather than flattening the list into a long paragraph.',
                        })
                else:
                    _flush_list()

                if not s or s.startswith(('#', '>', '|', '-', '*', '---', '!')) or re.match(r'^\d+\.\s', s) or FOOTNOTE_DEF_RE.match(text):
                    _flush_para()
                    if s and not LIST_ITEM_RE.match(text):
                        prev_para_cited = False
                else:
                    if not para_buf:
                        para_ln = ln
                    para_buf.append(s)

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
                    if (
                        LANDING_URL_RE.search(fbody)
                        and re.search(r'\bfull-text\b', fbody, re.I)
                        and all(LANDING_URL_RE.match(t) for t in re.findall(r'\]\(([^)\s]+)', fbody))
                    ):
                        warnings.append({
                            'code': 'paper_missing_pdf',
                            'page': rel,
                            'line': ln,
                            'message': f'Full-text paper footnote [^{fid}] lacks an open-access [PDF](...) link (leave as-is if paywalled and read locally).',
                        })
                    if re.search(r'\babstract-only\b', fbody, re.I):
                        abstract_only.append({'page': rel, 'id': fid})
                        if search_mode == 'academic':
                            errors.append({
                                'code': 'abstract_only_citation',
                                'page': rel,
                                'line': ln,
                                'message': f'Footnote [^{fid}] is tagged abstract-only, which search_mode: academic does not accept: read the full text (a local PDF works) or remove the claim.',
                            })
                    furls = re.findall(r'\]\(([^)\s]+)\)', fbody) + [u.rstrip('.,;:') for u in HTTP_URL_RE.findall(fbody)]
                    paper_keys = list(dict.fromkeys(k for k in map(source_key, furls) if k))
                    metas = [m for k in paper_keys if (m := _load_meta(k))]
                    retracted_meta = next((m for m in metas if m.get('is_retracted') is True), None)
                    if retracted_meta is not None:
                        warnings.append({
                            'code': 'retracted_paper',
                            'page': rel,
                            'line': ln,
                            'message': f'Footnote [^{fid}] cites a paper marked retracted in OpenAlex ({retracted_meta.get("doi") or retracted_meta.get("id")}).',
                        })
                    if PAPER_URL_RE.search(fbody) or PREPRINT_URL_RE.search(fbody):
                        typed_metas = [m for m in metas if m.get('type') is not None]
                        is_preprint = False
                        if typed_metas:
                            is_preprint = all(m.get('type') == 'preprint' for m in typed_metas)
                        else:
                            paper_urls = [u for u in furls if PAPER_URL_RE.match(u) or PREPRINT_URL_RE.match(u)]
                            is_preprint = (
                                any(PREPRINT_URL_RE.match(u) for u in paper_urls)
                                and not any(PAPER_URL_RE.match(u) and not PREPRINT_URL_RE.match(u) for u in paper_urls)
                            )
                        if is_preprint:
                            warnings.append({
                                'code': 'preprint_citation',
                                'page': rel,
                                'line': ln,
                                'message': f'Footnote [^{fid}] cites a preprint rather than a peer-reviewed publication.',
                            })
                    for raw_url in HTTP_URL_RE.findall(fbody):
                        url = raw_url.rstrip('.,;:')
                        m_code = CODE_BLOB_URL_RE.match(url)
                        if m_code and not COMMIT_SHA_RE.match(m_code.group(1)):
                            warnings.append({
                                'code': 'unpinned_code_url',
                                'page': rel,
                                'line': ln,
                                'message': f'Footnote [^{fid}] code URL {url!r} uses ref {m_code.group(1)!r} instead of a commit SHA.',
                            })
                    if sources:
                        # A [PDF](...) link is a copy of the cited work, not a source of its own.
                        pdf_urls = set(PDF_LINK_RE.findall(fbody))
                        for raw_url in HTTP_URL_RE.findall(fbody):
                            url = raw_url.rstrip('.,;:')
                            if url in pdf_urls:
                                continue
                            if not any(_source_matches(url, pat) for pat in url_sources):
                                warnings.append({
                                    'code': 'disallowed_source',
                                    'page': rel,
                                    'line': ln,
                                    'message': f'Footnote [^{fid}] URL {url!r} does not match allowed_sources.',
                                })
                    if source_roots:
                        for raw_target in LINK_RE.findall(fbody):
                            file_part = urllib.parse.unquote(raw_target).partition('#')[0]
                            if not file_part or re.match(r'^[a-z][a-z0-9+.-]*:', file_part, re.I):
                                continue  # an anchor or a URL, not a local file
                            resolved = ((wiki / file_part.lstrip('/')) if file_part.startswith('/') else (path.parent / file_part)).resolve()
                            if not any(resolved.is_relative_to(root) for root in source_roots):
                                warnings.append({
                                    'code': 'disallowed_source',
                                    'page': rel,
                                    'line': ln,
                                    'message': f'Footnote [^{fid}] cites {raw_target}, outside the allowed_sources folders '
                                               f'({", ".join(s for s in sources if s.startswith("path:"))}).',
                                })
                    if check_urls:
                        for raw_url in HTTP_URL_RE.findall(fbody):
                            url_occurrences.append((rel, ln, fid, raw_url.rstrip('.,;:')))
            else:
                for fid in FOOTNOTE_REF_RE.findall(plain):
                    refs.add(fid)

            for alt, raw_target in IMAGE_RE.findall(plain):
                if not is_reserved and not alt.strip():
                    warnings.append({
                        'code': 'image_missing_alt',
                        'page': rel,
                        'line': ln,
                        'message': f'Image {raw_target} lacks descriptive alt text.',
                    })
                target = urllib.parse.unquote(raw_target)
                if re.match(r'^(?:https?://|data:)', target, re.I):
                    continue
                file_part = target.partition('#')[0].split('?', 1)[0]
                resolved = ((wiki / file_part.lstrip('/')) if file_part.startswith('/') else (path.parent / file_part)).resolve()
                if not resolved.is_file():
                    errors.append({
                        'code': 'broken_link',
                        'page': rel,
                        'line': ln,
                        'message': f'Broken image {raw_target}.',
                    })
                else:
                    referenced_assets.add(resolved)

            for raw_target in LINK_RE.findall(plain):
                target = urllib.parse.unquote(raw_target)
                if re.match(r'^https?://', target, re.I):
                    if not is_reserved and not fdef:
                        warnings.append({
                            'code': 'inline_external_link',
                            'page': rel,
                            'line': ln,
                            'message': f'External URL {raw_target} is inline in body prose; move cited sources to [^id] footnotes.',
                        })
                    continue
                if re.match(r'^(?:mailto:|data:)', target, re.I):
                    continue
                if target.startswith('#'):
                    slug = target[1:]
                    if slug and slug not in headings:
                        errors.append({'code': 'broken_anchor', 'page': rel, 'line': ln, 'message': f'Broken anchor #{slug}.'})
                    continue
                file_part, _, frag = target.partition('#')
                resolved = ((wiki / file_part.lstrip('/')) if file_part.startswith('/') else (path.parent / file_part)).resolve()
                if not resolved.exists():
                    errors.append({'code': 'broken_link', 'page': rel, 'line': ln, 'message': f'Broken link {raw_target}.'})
                    continue
                if resolved.is_file():
                    referenced_assets.add(resolved)
                link_target = (resolved / 'index.md') if (resolved.is_dir() and (resolved / 'index.md') in incoming) else resolved
                if link_target in incoming and link_target != path:
                    incoming[link_target].add(path)
                if frag and resolved.suffix.lower() == '.md':
                    target_headings = parsed[resolved][5] if resolved in parsed else set()
                    if frag not in target_headings:
                        errors.append({'code': 'broken_anchor', 'page': rel, 'line': ln, 'message': f'Broken anchor {raw_target}.'})

        for fid in sorted(refs - defs.keys()):
            errors.append({'code': 'footnote_undefined', 'page': rel, 'message': f'Undefined footnote [^{fid}].'})
        for fid in sorted(defs.keys() - refs):
            errors.append({'code': 'footnote_unused', 'page': rel, 'line': defs[fid][0], 'message': f'Unused footnote [^{fid}].'})

        if not is_reserved:
            _flush_list()
            if prev_heading is not None and not sec_has_content:
                warnings.append({
                    'code': 'empty_section',
                    'page': rel,
                    'line': prev_heading[0],
                    'message': f'Section "{prev_heading[2]}" has no content.',
                })
            _flush_para()
            # Figures: mermaid blocks and image lines need a cited caption; images also need stated terms.
            figures: list[tuple[int, int, bool]] = []
            fence: tuple[str, int, bool] | None = None
            for i in range(body_start if has_fm else 0, len(lines)):
                fm = FENCE_RE.match(lines[i])
                if fence is not None:
                    if fm and fm.group(1)[0] == fence[0][0] and len(fm.group(1)) >= len(fence[0]) and not fm.group(2).strip():
                        if fence[2]:
                            figures.append((fence[1], i, False))
                        fence = None
                elif fm:
                    fence = (fm.group(1), i, fm.group(2).strip().lower().startswith('mermaid'))
                elif IMAGE_RE.search(re.sub(r'`[^`]+`', '', lines[i])):
                    figures.append((i, i, True))
            for start, end, is_image in figures:
                before = next((lines[j] for j in range(start - 1, -1, -1) if lines[j].strip()), '')
                if re.match(r'\s*(?:[*_!#|>-]|```|~~~)', before):
                    before = ''  # only a prose sentence introduces a figure, not another figure's caption
                after = next((lines[j] for j in range(end + 1, len(lines)) if lines[j].strip()), '')
                window = ' '.join(t for t in (before, lines[start] if is_image else '', after) if not FOOTNOTE_DEF_RE.match(t))
                cited = FOOTNOTE_REF_RE.findall(window)
                # A timeline's drawing restates its table, whose rows check cites one by one.
                drawn = is_image and timeline.SVG_RE.search(IMAGE_RE.search(lines[start]).group(2))
                if not cited and not drawn:
                    warnings.append({'code': 'figure_uncited', 'page': rel, 'line': start + 1, 'message': 'Figure has no [^id] in its caption or preceding sentence.'})
                if is_image and not FIGURE_TERMS_RE.search(' '.join([window, *(defs.get(f, (0, ''))[1] for f in cited)])):
                    warnings.append({
                        'code': 'figure_missing_license',
                        'page': rel,
                        'line': start + 1,
                        'message': 'Image caption and cited footnotes state no terms (original, internal, public domain, CC0, CC BY...).',
                    })

    by_term: dict[str, list[tuple[str, int, str]]] = {}
    for p, (entries, issues) in glossaries.items():
        rel = p.relative_to(wiki).as_posix()
        for ln, message in issues:
            warnings.append({'code': 'glossary_format', 'page': rel, 'line': ln, 'message': message})
        for entry in entries:
            for name in [entry['term'], *entry['aliases']]:
                by_term.setdefault(name.casefold(), []).append((rel, entry['line'], name))
    for hits in by_term.values():
        for rel, ln, name in hits if len(hits) > 1 else []:
            others = ', '.join(f'{r}:{l}' for r, l, _ in hits if (r, l) != (rel, ln))
            warnings.append({'code': 'duplicate_term', 'page': rel, 'line': ln,
                             'message': f'Glossary term or alias "{name}" is also defined at {others}; keep one definition.'})

    by_title: dict[str, list[str]] = {}
    for p in concept_paths:
        meta = parsed[p][0]
        title = str(meta.get('title') or '').strip() if isinstance(meta, dict) else ''
        if title:
            by_title.setdefault(title.casefold(), []).append(p.relative_to(wiki).as_posix())
    for rels in by_title.values():
        for rel in rels if len(rels) > 1 else []:
            others = ', '.join(r for r in rels if r != rel)
            warnings.append({'code': 'duplicate_title', 'page': rel, 'message': f'Same title as {others}; merge them or retitle one.'})

    if len(concept_paths) >= 3:
        for p in concept_paths:
            if not incoming[p]:
                warnings.append({'code': 'orphan_page', 'page': p.relative_to(wiki).as_posix(), 'message': 'No incoming links from other pages or index.md.'})
    for p in sub_index_paths:
        if not any(not src.is_relative_to(p.parent) for src in incoming[p]):
            warnings.append({
                'code': 'orphan_page',
                'page': p.relative_to(wiki).as_posix(),
                'message': 'Subfolder index.md has no incoming links from outside its folder.',
            })

    for root, dirs, names in os.walk(wiki):
        dirs[:] = sorted(d for d in dirs if not d.startswith('.'))  # skip .git and other hidden folders
        for f in (Path(root) / n for n in sorted(names) if not n.startswith('.')):
            if f.suffix.lower() not in SOURCE_SUFFIXES:
                continue
            warnings.append({
                'code': 'files_in_wiki',
                'page': f.relative_to(wiki).as_posix(),
                'message': 'Source documents stay outside the wiki: cite their canonical URL (for a paper, cache it with '
                           'openalex_cli.py fetch, using --file for a local copy) and delete this file.',
            })

    for asset_dir in sorted(wiki.rglob('assets')):
        if not asset_dir.is_dir():
            continue
        rel_parts = asset_dir.relative_to(wiki).parts
        if any(part.startswith('.') for part in rel_parts):
            continue
        for asset in sorted(asset_dir.rglob('*')):
            if not asset.is_file() or any(part.startswith('.') for part in asset.relative_to(asset_dir).parts):
                continue
            if asset.resolve() not in referenced_assets:
                warnings.append({
                    'code': 'orphan_asset',
                    'page': asset.relative_to(wiki).as_posix(),
                    'message': 'Asset in assets/ is not referenced by any wiki page.',
                })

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

    # The review gate: a page says it is a draft, or its text has passed review. It reads the lock and runs no agent.
    for page, p in (pending_reviews(wiki, **(subagents or {})) if pending is None else pending).items():
        if not p['draft']:
            warnings.append({'code': 'unreviewed_claims', 'page': page,
                             'message': f'{_pending_text(p)}. Run `review` before a push or merge, or mark the page `status: draft`.'})
    lock_path = wiki / LOCK_NAME
    if lock_path.is_file():
        if re.search(r'^(?:<{7}|={7}|>{7})', lock_path.read_text(encoding='utf-8', errors='replace'), re.M):
            errors.append({'code': 'lock_conflict', 'page': LOCK_NAME,
                           'message': 'Merge conflict: run `reviewed` without pages, which keeps the reviews of both sides, then `git add` it.'})
    elif 'unreviewed_claims' in (error_on_warnings or []) or _lock_deleted(wiki):
        errors.append({'code': 'lock_missing', 'page': LOCK_NAME,
                       'message': 'Without it unreviewed text goes unnoticed. Restore it from Git; if this wiki never had one, run `reviewed --init`.'})

    # Wiki-level codes from podarcis.yaml, plus per-page codes from each page's frontmatter.
    wiki_codes = {key: {s.strip() for s in (vals or []) if s.strip()}
                  for key, vals in (('ignore_warnings', ignore_warnings), ('error_on_warnings', error_on_warnings))}
    page_codes: dict[str, dict[str, set[str]]] = {}
    for path, (meta, *_rest) in parsed.items():
        rel = path.relative_to(wiki).as_posix()
        for key in wiki_codes:
            vals = meta.get(key) if isinstance(meta, dict) else None
            if vals is None:
                continue
            if not isinstance(vals, list):
                errors.append({'code': 'frontmatter_invalid', 'page': rel, 'message': f'{key} must be a YAML list of warning codes.'})
                continue
            page_codes.setdefault(rel, {})[key] = {str(v).strip() for v in vals if str(v).strip()}

    def codes(w: dict, key: str) -> set[str]:
        return wiki_codes[key] | page_codes.get(w.get('page'), {}).get(key, set())

    def error_codes(w: dict) -> set[str]:
        return codes(w, 'error_on_warnings') | ({'retracted_paper'} if search_mode == 'academic' else set())

    warnings = [w for w in warnings if w.get('code') not in codes(w, 'ignore_warnings')]
    errors += [w for w in warnings if w.get('code') in error_codes(w)]
    warnings = [w for w in warnings if w.get('code') not in error_codes(w)]

    return {
        'ok': len(errors) == 0,
        'errors': errors,
        'warnings': warnings,
        'stats': {'pages': len(concept_paths), 'abstract_only': abstract_only},
        'rendered': rendered,
    }


def _git_changed(wiki: Path) -> list[str]:
    """Return wiki-relative paths that Git reports as modified, staged, or untracked."""
    run = lambda *a: subprocess.run(['git', '-C', str(wiki), *a], capture_output=True, text=True, check=False)
    prefix = run('rev-parse', '--show-prefix')
    if prefix.returncode != 0:
        raise ValueError(f'--changed needs a Git work tree; {wiki} is not one.')
    entries = run('status', '--porcelain', '-z', '-uall', '--', '.').stdout.split('\0')
    paths: list[str] = []
    skip = False
    for entry in entries:
        if skip or len(entry) < 4:
            skip = False
            continue
        skip = entry[0] in 'RC'  # rename/copy: the next entry is the old path
        paths.append(entry[3:].removeprefix(prefix.stdout.strip()))
    return paths


def _git_unpushed(wiki: Path) -> set[str] | None:
    """Wiki-relative paths that differ from the upstream branch, uncommitted ones included, or None without an upstream."""
    diff = subprocess.run(['git', '-C', str(wiki), 'diff', '--name-only', '-z', '--relative', '@{u}', '--', '.'],
                          capture_output=True, text=True, check=False)
    return {*filter(None, diff.stdout.split('\0')), *_git_changed(wiki)} if diff.returncode == 0 else None


def _filter_report(report: dict[str, object], wiki: Path, paths: list[str]) -> dict[str, object]:
    """Filter report errors and warnings to the given wiki-relative paths or directories."""
    if not paths:
        return report
    norms: list[str] = []
    for raw in paths:
        p = Path(raw)
        if p.is_absolute() and p.resolve().is_relative_to(wiki):
            rel = p.resolve().relative_to(wiki).as_posix()
        else:
            rel = raw.strip().lstrip('./').rstrip('/')
        if rel and rel != '.':
            norms.append(rel)
    if not norms:
        return report

    def matches(item: dict[str, object]) -> bool:
        page = str(item.get('page') or '')
        return any(page == n or page.startswith(n + '/') for n in norms)

    errors = [e for e in report['errors'] if matches(e)]
    warnings = [w for w in report['warnings'] if matches(w)]
    return {**report, 'ok': len(errors) == 0, 'errors': errors, 'warnings': warnings}


def _format_issue(level: str, item: dict[str, object]) -> str:
    loc = str(item.get('page') or '')
    if item.get('line'):
        loc = f'{loc}:{item["line"]}'
    return f'{level:<5} {loc} [{item["code"]}] {item["message"]}'


def _print_summary_text(summary: dict[str, object]) -> None:
    status = 'OK' if summary['ok'] else 'FAIL'
    print(f'Podarcis check {status}: {summary["pages"]} pages, {summary["errors"]} errors, {summary["warnings"]} warnings')
    if summary['error_codes']:
        codes = ', '.join(f'{k}={v}' for k, v in summary['error_codes'].items())
        print(f'errors: {codes}')
    if summary['warning_codes']:
        codes = ', '.join(f'{k}={v}' for k, v in summary['warning_codes'].items())
        print(f'warnings: {codes}')


def main() -> None:
    parser = argparse.ArgumentParser(prog='podarcis')
    parser.add_argument('--version', action='version', version=f'%(prog)s {VERSION}')
    commands = parser.add_subparsers(dest='command', required=True)

    p_wiki = commands.add_parser('wiki', help='Register and manage wikis: add, list, set, rename, remove')
    wiki_cmds = p_wiki.add_subparsers(dest='wiki_command', required=True)
    p_list = wiki_cmds.add_parser('list', help='List registered wikis')
    p_list.add_argument('--json', action='store_true', help='Emit JSON output')
    p_add = wiki_cmds.add_parser('add', help='Create, clone, or register a wiki in one step')
    p_add.add_argument('name', help='Short wiki name, e.g. ml-notes (the skill becomes wiki-<name>)')
    p_add.add_argument('path', type=Path, help='Local directory for the wiki')
    p_add.add_argument('--topics', default=None, help="The topics the wiki covers, saved to its podarcis.yaml (required unless it already has them)")
    p_add.add_argument('--remote', dest='remote_url', default=None, help='Git URL of the wiki remote: cloned into a new or empty path, added as origin to an existing one')
    p_add.add_argument('--read-only', action='store_true', help='Register the wiki as read-only (agent may pull and read, but not edit or push)')
    p_add.add_argument('--json', action='store_true', help='Emit JSON output')
    p_set = wiki_cmds.add_parser('set', help="Change a wiki's path, topics, or read-only flag (with none, refresh its skill)")
    p_set.add_argument('name', help='Registered wiki name')
    p_set.add_argument('--path', type=Path, default=None, help='New local directory (after you moved the wiki)')
    p_set.add_argument('--topics', default=None, help="The topics the wiki covers, saved to its podarcis.yaml")
    p_set.add_argument('--read-only', action=argparse.BooleanOptionalAction, default=None, help='Mark or unmark the wiki as read-only')
    p_rename = wiki_cmds.add_parser('rename', help='Rename a registered wiki')
    p_rename.add_argument('old', help='Current name')
    p_rename.add_argument('new', help='New name')
    p_remove = wiki_cmds.add_parser('remove', help="Unregister a wiki (its files are kept)")
    p_remove.add_argument('name', help='Registered wiki name')

    p_open = commands.add_parser('open', help='Open a wiki session: sync (if clean), show git state, policy, health, and page index')
    p_open.add_argument('-w', '--wiki', default=None, help='Registered wiki name or path (optional inside a wiki)')
    p_open.add_argument('--no-sync', action='store_true', help='Skip git pull --rebase (pure read-only inspection)')
    p_open.add_argument('--json', action='store_true', help='Emit JSON output')

    p_index = commands.add_parser('index', help='List wiki concept pages')
    p_index.add_argument('path', nargs='?', default=None, help='Optional relative subfolder or page filter')
    p_index.add_argument('-w', '--wiki', default=None, help='Registered wiki name or path (optional inside a wiki, or when a path argument leads into one)')
    p_index.add_argument('--json', action='store_true', help='Emit JSON output')

    p_check = commands.add_parser('check', help='Validate OKF format, links, anchors, and footnotes')
    p_check.add_argument('paths', nargs='*', help='Optional relative files or folders to filter output')
    p_check.add_argument('-w', '--wiki', default=None, help='Registered wiki name or path (optional inside a wiki, or when a path argument leads into one)')
    p_check.add_argument('--changed', action='store_true', help='Show warnings only for files Git reports as changed or untracked, and with paths only those under them (errors stay wiki-wide)')
    p_check.add_argument('--check-urls', action='store_true', help='Probe footnote HTTP/HTTPS URLs and warn on failures')
    p_check.add_argument('--errors-only', action='store_true', help='Hide warnings in text output')
    p_check.add_argument('--summary', action='store_true', help='Print compact error/warning counts')
    p_check.add_argument('--json', action='store_true', help='Emit JSON output')

    p_cold = commands.add_parser('coldread', help="Print a cold reader's brief for one page (run by the reader subagent)")
    p_cold.add_argument('page', help='Wiki-relative or absolute page path')
    p_cold.add_argument('--no-factcheck', action='store_true', help='Omit the fact check the brief hands on after the cold read')
    p_cold.add_argument('--flagged', action='store_true', help='Hand on the statements an earlier fact check flagged as well')
    p_cold.add_argument('-w', '--wiki', default=None, help='Registered wiki name or path (optional inside a wiki, or when a path argument leads into one)')

    p_review = commands.add_parser('review', help='List the cold reads and fact checks that text which has not passed review needs')
    p_review.add_argument('paths', nargs='*', help='Optional relative files or folders: review only these pages')
    p_review.add_argument('-w', '--wiki', default=None, help='Registered wiki name or path (optional inside a wiki, or when a path argument leads into one)')


    p_fact = commands.add_parser('factcheck', help="Print a fact-checker's brief for one page (run by the checker subagent)")
    p_fact.add_argument('page', help='Wiki-relative or absolute page path')
    p_fact.add_argument('-w', '--wiki', default=None, help='Registered wiki name or path (optional inside a wiki, or when a path argument leads into one)')

    p_fact.add_argument('--flagged', action='store_true', help='List again the statements an earlier fact check flagged')

    p_done = commands.add_parser('reviewed', help=f'Record in {LOCK_NAME} that pages passed review')
    p_done.add_argument('pages', nargs='*', help=f'Pages a reviewer has read; without any, only rewrite {LOCK_NAME} (resolves a merge conflict in it)')
    p_done.add_argument('--flagged', default='', help='Comma-separated ids of the statements whose verdict was not supported or ok')
    p_done.add_argument('--cleared', default='', help='Comma-separated ids of statements flagged earlier that a new fact check supports')
    p_done.add_argument('--init', action='store_true', help=f'Start {LOCK_NAME} in an existing wiki, counting committed pages that are not drafts as reviewed')
    p_done.add_argument('-w', '--wiki', default=None, help='Registered wiki name or path (optional inside a wiki, or when a path argument leads into one)')

    p_mv = commands.add_parser(
        'mv', help='Move page(s) or folder(s), rewriting links and index.md entries',
        usage='%(prog)s [-h] [-w WIKI] [--section SECTION] [--json] src [src ...] dst')
    p_mv.add_argument('paths', nargs='+', metavar='src... dst',
                      help='Wiki-relative (or absolute) sources, then one destination (a folder ending in / for several sources)')
    p_mv.add_argument('-w', '--wiki', default=None, help='Registered wiki name or path (optional inside a wiki, or when a path argument leads into one)')
    p_mv.add_argument('--section', default=None, help='Heading in the destination index.md to file the entry under (created if missing)')
    p_mv.add_argument('--json', action='store_true', help='Emit JSON output')

    args = parser.parse_args()
    cfg_path = default_config()

    def wiki_and_paths(paths: list[str]) -> tuple[Path, list[str]]:
        """The wiki to act on, and the path arguments in its terms: from outside it, one leading into it is made absolute."""
        wiki = resolve_wiki(args.wiki, paths)
        cwd = Path.cwd().resolve()
        if cwd.is_relative_to(wiki):
            return wiki, paths
        return wiki, [str(q) if (q := (cwd / Path(p).expanduser()).resolve()).is_relative_to(wiki) else p for p in paths]

    try:
        if args.command == 'wiki' and args.wiki_command == 'list':
            entries = wiki_list_cmd()
            if args.json:
                print(json.dumps(entries, ensure_ascii=False, indent=2))
            elif not entries:
                print('(no wikis registered)')
            else:
                for v in entries:
                    ro = '  [read-only]' if v['read_only'] else ''
                    missing = '  (missing)' if not v['exists'] else ''
                    print(f'{v["name"]}  {v["path"]}{ro}{missing}  — {v["topics"] or "(no topics)"}')
            if not args.json:
                script = Path(__file__).resolve()
                for v in entries:
                    if v['stale']:
                        print(f'next: refresh the {v["name"]} skill: uv run "{script}" wiki set {v["name"]}')
        elif args.command == 'wiki' and args.wiki_command == 'add':
            result = wiki_add_cmd(
                args.name,
                args.path,
                args.topics,
                read_only=args.read_only,
                remote_url=args.remote_url,
            )
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                ro = ' [read-only]' if result['read_only'] else ''
                git = ' (git initialized)' if result['git_initialized'] else ''
                remote = '' if result['has_remote'] or result['read_only'] else ' (no remote)'
                print(f'{result["mode"]}: {result["name"]} -> {result["path"]}{ro}{git}{remote}')
                print(f'skill: {result["skill"]}')
                if result['podarcis_yaml_changed']:
                    print('next: commit podarcis.yaml with the wiki (it now holds the topics)')
        elif args.command == 'wiki' and args.wiki_command == 'set':
            r = wiki_set_cmd(args.name, path=args.path, topics=args.topics, read_only=args.read_only)
            print(f'updated: {r["name"]} -> {r["path"]}' + (' [read-only]' if r['read_only'] else ''))
            if r['podarcis_yaml_changed']:
                print(f'next: commit {Path(r["path"]) / "podarcis.yaml"} (it now holds the topics)')
        elif args.command == 'wiki' and args.wiki_command == 'rename':
            r = wiki_rename_cmd(args.old, args.new)
            print(f'renamed: {r["old"]} -> {r["name"]} (use -w {r["name"]} from now on)')
        elif args.command == 'wiki' and args.wiki_command == 'remove':
            r = wiki_remove_cmd(args.name)
            print(f'removed: {r["name"]} (its files stay in {r["path"]})')
        elif args.command == 'open':
            wiki_path = resolve_wiki(args.wiki)
            st = open_cmd(wiki_path, cfg_path, sync=not args.no_sync)
            if args.json:
                print(json.dumps(st, ensure_ascii=False, indent=2))
            else:
                label = st['name'] or Path(str(st['path'])).name
                ro = ' [read-only]' if st['read_only'] else ''
                print(f'Podarcis {VERSION} · wiki: {label}{ro} ({st["path"]})')
                g = st['git']
                if g is None:
                    print('git: none' if st['git_installed'] else 'git: not installed')
                else:
                    state = f'dirty ({g["dirty_count"]} files)' if g['dirty'] else 'clean'
                    remote = 'no' if not g['has_remote'] else 'yes' if g['has_upstream'] else 'yes, not pushed yet'
                    print(f'git: {g["branch"]} ({state}, remote: {remote})')
                if 'sync' in st:
                    s = st['sync']
                    detail = s.get('detail') or s.get('reason') or ''
                    print(f'sync: {s["action"]} ({detail})' if detail else f'sync: {s["action"]}')
                if st['agents_md']:
                    if 'agents_md_content' in st:
                        print(f'agents_md: {st["path"]}/AGENTS.md')
                        banner = '--- AGENTS.md (wiki notes; read-only still applies) ---' if st['read_only'] else '--- AGENTS.md (overrides this skill\'s defaults) ---'
                        print(banner)
                        print(st['agents_md_content'].rstrip())
                        print('--- end AGENTS.md ---')
                    else:
                        print(f'agents_md: {st["path"]}/AGENTS.md (>{OPEN_AGENTS_MD_LIMIT} lines; read directly)')
                c = st['policy']
                sources = ', '.join(c['allowed_sources']) if c['allowed_sources'] else 'any'
                types = ', '.join(c['types']) if c['types'] else 'any'
                print(f'policy: search_mode={c["search_mode"]} | allowed_sources={sources} | types={types}')
                h = st['health']
                err_detail = (
                    ' (' + ', '.join(f'{k}={v}' for k, v in h['error_codes'].items()) + ')'
                    if h['error_codes'] else ''
                )
                print(f'health: {h["pages"]} pages | {h["errors"]} errors{err_detail} | {h["warnings"]} warnings')
                un = st['unreviewed']
                if un['pages'] or un['drafts']:
                    print(f'unreviewed: pages with edits no review has passed: {len(un["pages"])} | drafts: {un["drafts"]} '
                          '(say so when an answer rests on one)')
                for step in st['next']:
                    print(f'next: {step}')
                if 'index' in st:
                    if st['index']:
                        print('index:')
                        for item in st['index']:
                            print(index_line(item))
                    else:
                        print('index: (empty)')
                if st.get('index_truncated'):
                    folders = ', '.join(f'{k}={v}' for k, v in st['index_folders'].items())
                    print(
                        f'index: {sum(st["index_folders"].values())} pages across folders ({folders}); '
                        f'run \'podarcis.py index -w <wiki> <subfolder>\''
                    )
                print(f'footer: end every answer that uses this wiki with this line; {FOOTER_HOWTO}. {GIT_HOWTO}:\n{st["footer"]}')
                u = st.get('update') or {}
                if 'latest' in u:
                    print(
                        f'update: {u["current"]} → {u["latest"]} available (run: {u["command"]}); after answering, '
                        'mention it in one line and offer to run it; never run it unasked, and do not ask again'
                    )
                if st.get('sync', {}).get('action') == 'conflict':
                    sys.exit(1)
        elif args.command == 'index':
            wiki_path, sub = wiki_and_paths([args.path] if args.path else [])
            items = index_cmd(wiki_path, subpath=next(iter(sub), None),
                              pending=pending_reviews(wiki_path, **load_config(cfg_path, wiki_path)['subagents']))
            if args.json:
                print(json.dumps(items, ensure_ascii=False, indent=2))
            else:
                for item in items:
                    print(index_line(item))
        elif args.command == 'coldread':
            wiki_path, (page,) = wiki_and_paths([args.page])
            print(coldread_cmd(wiki_path, page, factcheck=not args.no_factcheck, flagged=args.flagged), end='')
        elif args.command == 'factcheck':
            wiki_path, (page,) = wiki_and_paths([args.page])
            print(factcheck_cmd(wiki_path, page, flagged=args.flagged), end='')
        elif args.command == 'reviewed':
            wiki_path, pages = wiki_and_paths(args.pages)
            if any(i['read_only'] and Path(i['path']).expanduser().resolve() == wiki_path.resolve() for i in load_registry().values()):
                raise ValueError('This wiki is read-only.')
            if args.init:
                if pages or args.flagged or args.cleared:
                    raise ValueError('--init takes no pages or ids.')
                res = init_lock_cmd(wiki_path)
                print(f'started {wiki_path / LOCK_NAME}: committed pages that are not drafts count as reviewed; '
                      f'{len(res["pending"])} pages (drafts and uncommitted edits) still need a review')
                if res['ignored']:
                    print(f'WARN: .gitignore excludes {LOCK_NAME}; un-ignore it, or reviews are lost outside this folder')
                print(f'next: commit {LOCK_NAME}')
            else:
                ids = lambda text: [i for i in re.split(r'[,\s]+', text) if i]
                sub = load_config(cfg_path, wiki_path)['subagents']
                done = reviewed_cmd(wiki_path, pages, ids(args.flagged), ids(args.cleared), **sub)
                for page, left in done.items():
                    print(f'{page}: {_pending_text(left)}; keep it draft until fixed' if left else f'{page}: nothing left to review')
                if not done:
                    print(f'rewrote {wiki_path / LOCK_NAME}')
        elif args.command == 'review':
            wiki_path, paths = wiki_and_paths(args.paths)
            sub = load_config(cfg_path, wiki_path)['subagents']
            tasks = review_cmd(wiki_path, paths, coldread=sub['coldread'], factcheck=sub['factcheck'])
            n = lambda k, w: f'{k} {w}{"s" if k != 1 else ""}'
            for t in tasks:
                keep = ' (stays draft)' if t.get('stays_draft') else ''
                checks = ' and '.join(x for x in (t['claims'] and n(t['claims'], 'claim'), t['uncited'] and n(t['uncited'], 'uncited sentence')) if x) if t['task'] in ('coldread', 'factcheck') else ''
                if t['task'] == 'coldread':
                    then = f', then fact check of {checks}' if checks else ''
                    what = f'this {t["whole"]}' if t['whole'] else f'{n(t["new_words"], "new word")}'
                    print(f'{t["page"]}{keep} — one reviewer: cold read of {what}{then}. Its whole message:\n> {t["message"]}')
                elif t['task'] == 'factcheck':
                    print(f'{t["page"]}{keep} — one reviewer: fact check of {checks}. Its whole message:\n> {t["message"]}')
            disabled = [f'{t["page"]} ({", ".join(t["reads"])})' for t in tasks if t['task'] == 'disabled']
            if disabled:
                print(f'not reviewed (switched off in config subagents; report these as unreviewed): {", ".join(disabled)}')
            unchecked = [f'{t["page"]} ({t["claims"]})' for t in tasks if t['task'] == 'unchecked']
            if unchecked:
                print(f'claims not fact-checked (footnote has no link): {", ".join(unchecked)}')
            backlog = [t['page'] for t in tasks if t['task'] == 'backlog']
            if backlog:
                print(f'drafts pushed earlier, not listed (name one to review it): {len(backlog)}')
            locked = (wiki_path / LOCK_NAME).is_file()
            spawn = sum(t['task'] in ('coldread', 'factcheck') for t in tasks)
            if locked and spawn > MAX_REVIEWERS:
                print(f'Stop: this needs {spawn} reviewers. Tell the user, and ask which pages to review now; then run review with those pages.')
            if locked and (spawn or unchecked):
                script = Path(__file__).resolve()
                print(LOCK_REVIEW_STEPS.format(reviewed=f'uv run "{script}" reviewed -w "{wiki_path}"',
                                               factcheck=f'uv run "{script}" factcheck -w "{wiki_path}"'), end='')
            elif spawn:
                print(REVIEW_STEPS, end='')
            elif not disabled:
                print('Nothing to review.')
            try:
                dirty = bool(_git_changed(wiki_path))
            except ValueError:
                dirty = False
            if dirty:  # nothing to commit after the commit itself
                print(COMMIT_STEP, end='')
            # Push commands for this wiki's git state, so the agent need not recall what `open` showed.
            info = _git_info(wiki_path)
            if info and info['has_remote']:
                git = f'git -C "{wiki_path}"'
                pull = f'{git} pull --rebase --autostash && ' if info['has_upstream'] else ''
                print(f'next: push only if the user asked or AGENTS.md defines a publish workflow (follow that instead): '
                      f'`{pull}{git} push -u origin HEAD`. Never force-push; stop and ask on conflicts')
            name = next((n for n, i in load_registry().items()
                         if Path(i['path']).expanduser().resolve() == wiki_path), wiki_path.name)
            changed = paths or (_git_changed(wiki_path) if dirty else [])
            errors = 0
            if changed:  # unfixed check errors show in the footer rather than going unnoticed
                cfg = load_config(cfg_path, wiki_path)
                report = check_cmd(
                    wiki_path, int(cfg['max_words']), int(cfg['max_sections']), cfg['allowed_sources'],
                    max_pages_per_dir=int(cfg['max_pages_per_dir']), search_mode=str(cfg['search_mode']),
                    max_list_item_words=int(cfg['max_list_item_words']), ignore_warnings=cfg['ignore_warnings'],
                    error_on_warnings=cfg['error_on_warnings'], types=cfg['types'], subagents=cfg['subagents'],
                )
                errors = len(_filter_report(report, wiki_path, changed)['errors'])
            after = ', with the git counts from the status after your commit' if dirty else ''
            unreviewed = sum(not p['draft'] for p in pending_reviews(wiki_path, **sub).values())
            print(f'next: end your final report with this line; {FOOTER_HOWTO}{after}. {GIT_HOWTO}:\n'
                  f'{footer_line(name, errors, git=info, committing=dirty, unreviewed=unreviewed)}')
        elif args.command == 'mv':
            if len(args.paths) < 2:
                parser.error('mv takes <src>... <dst>')
            wiki_path, paths = wiki_and_paths(args.paths)
            if any(
                info['read_only'] and Path(str(info['path'])).expanduser().resolve() == wiki_path
                for info in load_registry().values()
            ):
                raise PermissionError(f'Wiki {wiki_path} is read-only.')
            srcs, dst = paths[:-1], paths[-1]
            result = mv_cmd(wiki_path, srcs[0] if len(srcs) == 1 else srcs, dst, section=args.section)
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                moved = result['moved']
                for m in ([moved] if isinstance(moved, str) else moved):
                    print(f'moved: {m}')
                for f, n in result['links_rewritten'].items():
                    print(f'links: {f} ({n})')
                ix = result['index']
                for idx in ix.get('created', []):
                    print(f'index created: {idx} (stub title; add a description line in its parent)')
                removed = ix.get('removed_from')
                if isinstance(removed, str):
                    print(f'index removed: {removed}')
                elif isinstance(removed, list):
                    for r in removed:
                        print(f'index removed: {r}')
                if 'added_to' in ix:
                    where = f' under "## {ix["section"]}"' if ix['section'] else ' at end'
                    lines_added = ix.get('lines') or ([ix['line']] if 'line' in ix else [])
                    for line in lines_added:
                        print(f'index added: {ix["added_to"]}{where}: {line}')
                if 'emptied_folder' in result:
                    print(f'note: {result["emptied_folder"]}/ has no pages left; flatten or delete it')
                for ef in result.get('emptied_folders', []):
                    print(f'note: {ef}/ has no pages left; flatten or delete it')
        elif args.command == 'check':
            wiki_path, filter_paths = wiki_and_paths(args.paths)
            config_warnings: list[dict[str, object]] = []
            cfg = load_config(cfg_path, wiki_path, warnings=config_warnings)
            report = check_cmd(
                wiki_path,
                int(cfg['max_words']),
                int(cfg['max_sections']),
                cfg['allowed_sources'],
                check_urls=args.check_urls,
                max_pages_per_dir=int(cfg['max_pages_per_dir']),
                search_mode=str(cfg['search_mode']),
                max_list_item_words=int(cfg['max_list_item_words']),
                ignore_warnings=cfg['ignore_warnings'],
                error_on_warnings=cfg['error_on_warnings'],
                types=cfg['types'], subagents=cfg['subagents'],
                render_timelines=not any(i['read_only'] and Path(i['path']).expanduser().resolve() == wiki_path.resolve()
                                         for i in load_registry().values()),
            )
            if config_warnings:
                report['warnings'] = config_warnings + report['warnings']
            if args.changed:
                changed = _git_changed(wiki_path)
                # Paths narrow --changed rather than adding to it, so others' uncommitted edits stay out.
                scoped = _filter_report(_filter_report(report, wiki_path, changed), wiki_path, filter_paths) if changed else {'warnings': []}
                report = {**report, 'warnings': scoped['warnings']}
            else:
                report = _filter_report(report, wiki_path, filter_paths)
            if args.json:
                if args.summary:
                    print(json.dumps(_summarize_report(report), ensure_ascii=False, indent=2))
                else:
                    print(json.dumps(report, ensure_ascii=False, indent=2))
            elif args.summary:
                _print_summary_text(_summarize_report(report))
            else:
                for svg in report['rendered']:
                    print(f'rendered: {svg} (commit it with its page)')
                for err in report['errors']:
                    print(_format_issue('ERROR', err))
                if not args.errors_only:
                    for warn in report['warnings']:
                        print(_format_issue('WARN', warn))
                _print_summary_text(_summarize_report(report))
                # Follow-ups, printed only when they apply, carry the verification rules instead of SKILL.md.
                if report['errors']:
                    print('next: fix every error above, including pre-existing ones (any error fails CI), then re-run check')
                else:
                    if args.changed and any(w['code'] != 'unreviewed_claims' for w in report['warnings']) and not args.errors_only:
                        print('next: fix the warnings in passages you wrote; leave the others for gardening and list them in your report. '
                              'Leave one only when fixing it would make the page worse, say why, and ask before suppressing it')
                    try:
                        dirty = bool(_git_changed(wiki_path))
                    except ValueError:
                        dirty = False
                    if dirty:
                        w = f' -w "{args.wiki}"' if args.wiki else ''
                        scope = ''.join(f' "{p}"' for p in filter_paths)
                    if dirty and (wiki_path / LOCK_NAME).is_file():
                        pending = pending_reviews(wiki_path, **cfg['subagents'])
                        print(COMMIT_STEP, end='')
                        if pending:
                            print(f'next: pages with text no review has passed: {len(pending)}. Commits do not wait for it: review once, before a push '
                                  f'or merge or when the user asks, never after each edit: uv run "{Path(__file__).resolve()}" review{w}')
                        name = next((n for n, i in load_registry().items()
                                     if Path(i['path']).expanduser().resolve() == wiki_path.resolve()), wiki_path.resolve().name)
                        footer = footer_line(name, git=_git_info(wiki_path), committing=True,
                                             unreviewed=sum(not p['draft'] for p in pending.values()))
                        print(f'next: end your final report with this line; {FOOTER_HOWTO}, with the git counts from the status after '
                              f'your commit. {GIT_HOWTO}:\n{footer}')
                    elif dirty:
                        print('NOT DONE: run review before you report back (it lists the reviewers to spawn and ends by committing your pages locally, '
                              f'whatever else is uncommitted): uv run "{Path(__file__).resolve()}" review{w}{scope}')
            if not report['ok']:
                sys.exit(1)
    except BrokenPipeError:
        pass
    except Exception as error:
        parser.exit(1, f'{type(error).__name__}: {error}\n')


if __name__ == '__main__':
    main()
