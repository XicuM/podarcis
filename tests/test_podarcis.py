"""Tests for Podarcis CLI: setup, wikis, index, check, and extract."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import docx
import openpyxl
import pptx
import pytest
import yaml

import extract
import podarcis

SCRIPT = Path(podarcis.__file__).resolve()
EXTRACT_SCRIPT = Path(extract.__file__).resolve()


def run_cli(*args: str, script: Path = SCRIPT, config: Path | None = None) -> subprocess.CompletedProcess:
    env = {**os.environ, 'PODARCIS_CONFIG': str(config)} if config else None  # the user config to read
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        env=env,
    )


def register(name: str, path: Path, topics: str = '', read_only: bool = False) -> Path:
    """Register a wiki as a hand-written wiki-<name> skill stub (`wiki add` writes the same front matter)."""
    stub = Path.home() / '.agents' / 'skills' / f'wiki-{name}' / 'SKILL.md'
    stub.parent.mkdir(parents=True, exist_ok=True)
    if topics:
        path.mkdir(parents=True, exist_ok=True)
        podarcis._save_wiki_topics(path, topics)
    meta = {'podarcis-path': str(path), **({'podarcis-read-only': 'true'} if read_only else {})}
    front = yaml.safe_dump({'name': stub.parent.name, 'description': podarcis.WIKI_DESCRIPTION.format(topics=topics), 'metadata': meta})
    stub.write_text(f'---\n{front}---\n', encoding='utf-8')
    return stub


def test_wikis_missing_registry():
    assert podarcis.wiki_list_cmd() == []


def test_wikis_listing_skips_foreign_skills(tmp_path, wiki):
    missing = tmp_path / 'nonexistent'
    register('science', wiki, 'science')
    register('short', missing)
    foreign = Path.home() / '.agents' / 'skills' / 'wiki-other' / 'SKILL.md'  # a wiki-* skill that is not a stub
    foreign.parent.mkdir()
    foreign.write_text('---\nname: wiki-other\ndescription: Not Podarcis.\n---\n', encoding='utf-8')
    items = podarcis.wiki_list_cmd()
    assert [(i['name'], i['path'], i['topics'], i['read_only'], i['exists']) for i in items] == [
        ('science', str(wiki), 'science', False, True),
        ('short', str(missing), '', False, False),
    ]
    assert all(i['stale'] for i in items)  # hand-written stubs do not point at this podarcis install
    assert 'science  ' in run_cli('wiki', 'list').stdout and '— science' in run_cli('wiki', 'list').stdout
    assert podarcis.resolve_wiki('science') == wiki.resolve()
    assert podarcis.resolve_wiki(str(wiki)) == wiki.resolve()


def test_index_json_and_text_skips_reserved(wiki, tmp_path):
    (wiki / 'log.md').write_text('# Log\n', encoding='utf-8')
    (wiki / 'README.md').write_text('# Readme\n', encoding='utf-8')
    (wiki / 'AGENTS.md').write_text('# Agents\n', encoding='utf-8')
    (wiki / 'no_desc.md').write_text(
        '---\ntype: protocol\nstatus: draft\n---\n\nFirst body sentence.\n',
        encoding='utf-8',
    )

    items = podarcis.index_cmd(wiki)
    paths = [i['path'] for i in items]
    assert paths == ['alpha.md', 'beta.md', 'no_desc.md']
    assert items[2] == {
        'path': 'no_desc.md',
        'type': 'protocol',
        'status': 'draft',
        'unpushed': False,
        'title': 'no desc',
        'description': 'First body sentence.',
    }

    register('sci', wiki)
    proc = run_cli('index', '-w', 'sci')
    assert proc.returncode == 0
    assert 'alpha.md — [concept] Alpha: First concept in the wiki.' in proc.stdout
    assert 'no_desc.md — [protocol · draft] no desc: First body sentence.' in proc.stdout


def test_coldread_brief_shows_prose_and_linked_descriptions(wiki):
    proc = run_cli('coldread', '-w', str(wiki), 'alpha.md')
    assert proc.returncode == 0
    brief = proc.stdout
    assert brief.startswith('# Cold read')
    assert '--- LINKED PAGES ---\n\n- Beta — Second concept in the wiki.\n' in brief
    page = brief.split('--- PAGE: alpha.md ---')[1]
    assert 'Alpha is a foundational concept.\n' in page
    assert 'title: Alpha' not in page and '[^s1]' not in page and 'doi.org' not in page
    assert page.rstrip().endswith('--- END ---')


GLOSSARY = (
    '---\ntype: glossary\ntitle: Terms\ndescription: Hover definitions.\ndef-type: consolidated\n---\n\n'
    '# Foundation\n\n*groundwork, base layer*\n\nWhat other concepts rest on.[^g]\n\n---\n\n'
    '# Gamma\n\nA term no page uses.\n\n%%END%%\n\n[^g]: Smith (2024) — [Docs](https://example.com/terms) (accessed 2026-01-01)\n'
)


def test_coldread_includes_only_glossary_entries_the_page_uses(wiki):
    assert '--- GLOSSARY ---' not in podarcis.coldread_cmd(wiki, 'alpha.md')

    (wiki / 'glossary.md').write_text(GLOSSARY, encoding='utf-8')
    (wiki / 'alpha.md').write_text(
        (wiki / 'alpha.md').read_text(encoding='utf-8').replace('foundational concept', 'concept with a solid base layer'),
        encoding='utf-8',
    )
    brief = podarcis.coldread_cmd(wiki, 'alpha.md')
    assert '--- GLOSSARY ---\n\n# Foundation\n\n*groundwork, base layer*\n\nWhat other concepts rest on.\n\n--- PAGE: alpha.md ---' in brief
    assert 'Gamma' not in brief and '%%END%%' not in brief


def test_coldread_refuses_broken_links(wiki):
    with (wiki / 'alpha.md').open('a', encoding='utf-8') as f:
        f.write('See [Gone](./gone.md).\n')
    with pytest.raises(FileNotFoundError, match='Broken link ./gone.md in alpha.md'):
        podarcis.coldread_cmd(wiki, 'alpha.md')


def commit_all(wiki):
    git = lambda *a: subprocess.run(['git', '-C', str(wiki), *a], check=True, capture_output=True)
    git('init', '-q')
    git('config', 'user.name', 't')
    git('config', 'user.email', 't@t')
    git('add', '-A')
    git('commit', '-qm', 'init')


NEW_PROSE = (
    'Gamma adds a second stage that filters noisy inputs before they reach the model. '
    'Engineers tuned its threshold by hand on a small validation set, which makes the result hard to reproduce. '
    'The filter removes about a third of the inputs in typical runs.[^g]\n\n'
    '[^g]: Lee (2025) — [Report](./assets/lee.pdf) (Section 3, full-text)\n'
)


def test_review_cold_reads_new_text_and_fact_checks_new_claims(wiki):
    with pytest.raises(ValueError, match='needs a Git work tree'):
        podarcis.review_cmd(wiki)
    (wiki / 'glossary.md').write_text(GLOSSARY, encoding='utf-8')
    commit_all(wiki)
    assert podarcis.review_cmd(wiki) == []

    podarcis.mv_cmd(wiki, 'alpha.md', 'topic/')  # moved text and rewritten links are not new
    (wiki / 'index.md').write_text((wiki / 'index.md').read_text(encoding='utf-8') + '\nA new index line.\n', encoding='utf-8')
    beta = (wiki / 'beta.md').read_text(encoding='utf-8')
    (wiki / 'beta.md').write_text(beta.replace('Beta builds on', 'Beta extends'), encoding='utf-8')
    (wiki / 'gamma.md').write_text(
        '---\ntype: concept\ntitle: Gamma\ndescription: Third.\n---\n\n# Gamma\n\n' + NEW_PROSE, encoding='utf-8')
    (wiki / 'glossary.md').write_text(
        GLOSSARY.replace('A term no page uses.', 'A term no page uses, ' + 'kept here for later pages and ' * 8 + 'tests.'),
        encoding='utf-8')
    tasks = {(t['page'], t['task']): t for t in podarcis.review_cmd(wiki)}
    # Every page with new prose gets a cold read and a place in the fact check; a glossary definition gets neither.
    assert sorted(tasks) == [(p, t) for p in ('beta.md', 'gamma.md') for t in ('coldread', 'factcheck')]
    assert [(tasks[(p, 'factcheck')]['claims'], tasks[(p, 'factcheck')]['uncited']) for p in ('beta.md', 'gamma.md')] == [(0, 1), (1, 2)]
    new = podarcis.coldread_cmd(wiki, 'beta.md').split('--- NEW OR CHANGED TEXT ---')[1].split('--- END ---')[0]
    assert new.strip() == '- Beta extends Alpha.'  # on an edited page only the new text is the writer's to fix
    brief = podarcis.coldread_cmd(wiki, 'gamma.md')
    assert '--- NEW OR CHANGED TEXT ---' not in brief  # a new page is all new
    assert 'factcheck' not in brief and brief.endswith('--- END ---\n')  # the fact check is another subagent's
    assert 'U1. "Beta extends Alpha."' in podarcis.factcheck_cmd(wiki, ['beta.md'])
    off = {(t['page'], t['task']): t for t in podarcis.review_cmd(wiki, coldread=False)}  # config subagents.coldread
    assert sorted(off) == [('beta.md', 'disabled'), ('beta.md', 'factcheck'), ('gamma.md', 'disabled'), ('gamma.md', 'factcheck')]
    assert off[('gamma.md', 'disabled')]['reads'] == ['cold read']
    off = {(t['page'], t['task']): t for t in podarcis.review_cmd(wiki, factcheck=False)}
    assert sorted(off) == [('beta.md', 'coldread'), ('beta.md', 'disabled'), ('gamma.md', 'coldread'), ('gamma.md', 'disabled')]
    assert {t['page'] for t in podarcis.review_cmd(wiki, paths=['gamma.md'])} == {'gamma.md'}  # others' edits stay out

    # A claim whose footnote has no link cannot be opened: it is listed as unchecked, and alone it starts no fact check.
    (wiki / 'topic' / 'delta.md').write_text(
        '---\ntype: concept\ntitle: Delta\ndescription: Fourth.\n---\n\n# Delta\n\nDelta runs nightly.[^n]\n\n[^n]: Team notes (2026)\n',
        encoding='utf-8')
    tasks = {(t['page'], t['task']): t for t in podarcis.review_cmd(wiki)}
    assert tasks[('topic/delta.md', 'unchecked')]['claims'] == 1 and ('topic/delta.md', 'factcheck') not in tasks
    out = run_cli('review', '-w', str(wiki)).stdout
    assert 'claims not fact-checked (footnote has no link): topic/delta.md (1)' in out and 'Next (skip' in out
    message = f'> Run `uv run "{SCRIPT}" {{}} -w "{wiki.resolve()}" {{}}` and follow its output.\n'
    assert "beta.md — cold read of 3 new words. The reader's whole message:\n" + message.format('coldread', '"beta.md"') in out
    assert 'gamma.md — cold read of this new page.' in out
    assert ('one fact check after the cold-read fixes — beta.md: 1 uncited sentence, gamma.md: 1 claim and 2 uncited sentences. '
            "The checker's whole message:\n" + message.format('factcheck', '"beta.md" "gamma.md"')) in out
    (wiki / 'podarcis.yaml').write_text('subagents:\n  coldread: false\n  factcheck: false\n', encoding='utf-8')
    out = run_cli('review', '-w', str(wiki)).stdout
    assert 'not reviewed (switched off in config subagents; report these as unreviewed): beta.md (cold read, fact check), gamma.md (cold read, fact check)' in out
    assert 'Next (skip' not in out and 'Nothing to review.' not in out
    (wiki / 'podarcis.yaml').unlink()
    assert f'Made-With: Podarcis {podarcis.VERSION}' in out  # unreviewed pages still get committed
    assert 'push' not in out  # no remote: no push step, no push count in the footer
    assert 'commit && git -C <wiki-path> status -sb`' in out  # the footer's git counts come from after the commit
    header = f'> 🦎  _**Podarcis {podarcis.VERSION}** | '
    wname = wiki.resolve().name
    assert out.endswith(f'\n{header}{wname} · Consulted: <pages>, <sources> · Git: <n> uncommitted · Status: 1 check error_\n')  # gamma.md is not in index.md yet
    assert out.splitlines()[-2].startswith('next: end your final report with this line; fill in the counts')
    assert podarcis.footer_line('w') == f'{header}w · Consulted: <pages>, <sources>_'
    git = {'dirty_count': 2, 'has_upstream': True, 'ahead': 1}
    assert podarcis.footer_line('w', git=git) == f'{header}w · Consulted: <pages>, <sources> · Git: 2 uncommitted, 1 to push_'
    assert podarcis.footer_line('w', git=git, committing=True).endswith(' · Git: <n> uncommitted, <n> to push_')
    assert 'Git:' not in podarcis.footer_line('w', git={'dirty_count': 0, 'has_upstream': True, 'ahead': 0})
    assert podarcis.footer_line('w', errors=2).endswith(' · Status: 2 check errors_')
    assert 'check error' not in run_cli('review', '-w', str(wiki), 'topic/delta.md').stdout  # only the pages passed
    remote = wiki.parent / 'remote.git'
    subprocess.run(['git', 'init', '--bare', '-q', str(remote)], check=True)
    subprocess.run(['git', '-C', str(wiki), 'remote', 'add', 'origin', str(remote)], check=True)
    out = run_cli('review', '-w', str(wiki)).stdout  # a remote with no upstream yet: push without pulling
    assert f'`git -C "{wiki.resolve()}" push -u origin HEAD`' in out and 'pull --rebase' not in out
    subprocess.run(['git', '-C', str(wiki), 'push', '-q', '-u', 'origin', 'HEAD'], check=True)
    out = run_cli('review', '-w', str(wiki)).stdout
    assert f'`git -C "{wiki.resolve()}" pull --rebase --autostash && git -C "{wiki.resolve()}" push -u origin HEAD`' in out

    # Changing only a footnote's locator makes the claim new again, with no new prose to cold-read.
    (wiki / 'beta.md').write_text(beta.replace('(abstract-only)', '(p. 3, full-text)'), encoding='utf-8')
    assert {(t['page'], t['task']) for t in podarcis.review_cmd(wiki)} >= {('beta.md', 'factcheck')}
    assert ('beta.md', 'coldread') not in {(t['page'], t['task']) for t in podarcis.review_cmd(wiki)}

    assert podarcis._git_info(wiki)['ahead'] == 0
    commit_all(wiki)
    assert podarcis._git_info(wiki)['ahead'] == 1
    assert run_cli('review', '-w', str(wiki)).stdout.endswith(' · Git: <n> uncommitted, <n> to push · Status: 1 check error_\n')  # committed pages still count until pushed


def test_review_covers_everything_unpushed(wiki):
    commit_all(wiki)
    git = lambda repo, *a: subprocess.run(['git', '-C', str(repo), *a], check=True, capture_output=True, text=True).stdout.strip()
    edit = lambda repo, page, a, b: (repo / page).write_text((repo / page).read_text(encoding='utf-8').replace(a, b), encoding='utf-8')
    pages = lambda: {t['page'] for t in podarcis.review_cmd(wiki)}
    edit(wiki, 'beta.md', 'Beta builds on', 'Beta extends')
    assert podarcis._remote_base(wiki) is None and pages() == {'beta.md'}
    assert 'NOT DONE: run review' in run_cli('check', '-w', str(wiki), '--changed').stdout
    git(wiki, 'commit', '-qam', 'beta')
    assert pages() == set()  # without a remote branch, review compares with the last commit

    remote, other = wiki.parent / 'remote.git', wiki.parent / 'other'
    git(wiki.parent, 'init', '--bare', '-q', str(remote))
    branch = git(wiki, 'branch', '--show-current')
    git(remote, 'symbolic-ref', 'HEAD', f'refs/heads/{branch}')
    git(wiki, 'remote', 'add', 'origin', str(remote))
    git(wiki, 'push', '-qu', 'origin', 'HEAD')
    edit(wiki, 'beta.md', 'Beta extends', 'Beta refines')
    out = run_cli('check', '-w', str(wiki), '--changed').stdout  # commit first; the review waits for the push
    assert 'NOT DONE' not in out and out.index('next: commit only') < out.index('next: then ask the user whether to push')
    assert out.endswith(' · Git: <n> uncommitted, <n> to push_\n')
    git(wiki, 'commit', '-qam', 'beta again')
    assert pages() == {'beta.md'} and 'Beta refines Alpha.' in podarcis.factcheck_cmd(wiki, ['beta.md'])
    out = run_cli('review', '-w', str(wiki)).stdout
    assert 'Made-With:' in out  # the fixes will need a commit, though the tree is clean now
    (wiki / 'new.md').write_text('---\ntype: concept\ntitle: New\n---\n\n# New\n', encoding='utf-8')
    assert [(i['path'], i['unpushed']) for i in podarcis.index_cmd(wiki)] == [('alpha.md', False), ('beta.md', True), ('new.md', True)]
    assert 'beta.md — [concept · unpushed] Beta' in run_cli('index', '-w', str(wiki)).stdout
    (wiki / 'new.md').unlink()

    # What others pushed is theirs to review, pulled or not.
    git(wiki.parent, 'clone', '-q', str(remote), str(other))
    edit(other, 'alpha.md', 'Alpha is a foundational concept.', 'Alpha is a basic concept.')
    git(other, '-c', 'user.name=o', '-c', 'user.email=o@o', 'commit', '-qam', 'alpha')
    git(other, 'push', '-q')
    git(wiki, 'fetch', '-q')
    assert pages() == {'beta.md'}
    git(wiki, 'pull', '-q', '--rebase')
    assert pages() == {'beta.md'}

    # A merge request branch has no upstream yet: compare it with the remote's default branch.
    git(wiki, 'remote', 'set-head', 'origin', branch)
    git(wiki, 'switch', '-qc', 'topic', '--no-track')
    assert podarcis._git_info(wiki)['has_upstream'] is False and pages() == {'beta.md'}
    git(wiki, 'push', '-qu', 'origin', 'HEAD')
    assert pages() == set() and 'Nothing to review.' in run_cli('review', '-w', str(wiki)).stdout


def test_review_asks_before_many_cold_readers(wiki):
    commit_all(wiki)
    for i in range(podarcis.MAX_REVIEWERS + 1):
        (wiki / f'p{i}.md').write_text(f'---\ntype: concept\ntitle: P{i}\n---\n\n# P{i}\n\nPage number {i} is new.\n', encoding='utf-8')
    assert 'Stop: this needs 11 cold readers.' in run_cli('review', '-w', str(wiki)).stdout
    (wiki / 'p0.md').unlink()
    assert 'Stop:' not in run_cli('review', '-w', str(wiki)).stdout


def test_factcheck_skips_uncited_glossary_definitions(wiki):
    (wiki / 'glossary.md').write_text(GLOSSARY, encoding='utf-8')
    commit_all(wiki)
    (wiki / 'glossary.md').write_text(
        GLOSSARY.replace('A term no page uses.', 'A new definition. A cited one.[^z]').rstrip() + '\n\n%%END%%\n\n[^z]: Z (2024) — [Z](https://example.com/z) (p. 1, full-text)\n',
        encoding='utf-8')
    assert [(t['task'], t['claims'], t['uncited']) for t in podarcis.review_cmd(wiki)] == [('factcheck', 1, 0)]
    brief = podarcis.factcheck_cmd(wiki, ['glossary.md'])
    assert '1. "A cited one.[^z]"' in brief and 'UNCITED NEW' not in brief


def test_factcheck_brief_lists_new_claims_with_context_and_sources(wiki):
    commit_all(wiki)
    (wiki / 'topic').mkdir()
    (wiki / 'topic' / 'gamma.md').write_text(
        '---\ntype: concept\ntitle: Gamma\ndescription: Third.\n---\n\n# Gamma\n\n'
        + NEW_PROSE.replace('./assets', '../assets').replace('\n\n[^g]', '\n\n| Model | Score |\n|---|---|\n| A | 0.9[^g] |\n\nGamma runs nightly.[^n]\n\n[^n]: Team notes (2026)\n[^g]'),
        encoding='utf-8')
    brief = podarcis.factcheck_cmd(wiki, ['topic/gamma.md'])
    assert brief.startswith('# Fact check') and '<scripts>' not in brief
    claims = brief.split('--- CLAIMS: Gamma (topic/gamma.md) ---')[1]
    assert claims == (
        '\n\n1. "The filter removes about a third of the inputs in typical runs.[^g]"\n'
        '   Preceded by: "Engineers tuned its threshold by hand on a small validation set, which makes the result hard to reproduce."\n'
        f'   [^g]: Lee (2025) — [Report]({wiki.resolve()}/assets/lee.pdf) (Section 3, full-text)\n\n'
        '2. "| A | 0.9[^g] |"\n'
        '   Preceded by: "| Model | Score |"\n'
        f'   [^g]: Lee (2025) — [Report]({wiki.resolve()}/assets/lee.pdf) (Section 3, full-text)\n\n'
        '--- UNCITED NEW SENTENCES ---\n\n'
        'U1. "Gamma adds a second stage that filters noisy inputs before they reach the model."\n\n'
        'U2. "Engineers tuned its threshold by hand on a small validation set, which makes the result hard to reproduce."\n'
        '   Preceded by: "Gamma adds a second stage that filters noisy inputs before they reach the model."\n\n'
        '--- END ---\n'
    )
    with pytest.raises(ValueError, match='alpha.md has no new claims with a linked source or new uncited sentences'):
        podarcis.factcheck_cmd(wiki, ['alpha.md'])

    # One brief covers several pages: numbering runs on, and a page with nothing to check is left out.
    beta = (wiki / 'beta.md').read_text(encoding='utf-8')
    (wiki / 'beta.md').write_text(beta.replace('Beta builds on', 'Beta extends'), encoding='utf-8')
    both = run_cli('factcheck', '-w', str(wiki), 'topic/gamma.md', 'alpha.md', 'beta.md').stdout
    assert both.count('# Fact check') == 1 and '(alpha.md)' not in both
    assert both.split('--- CLAIMS: Beta (beta.md) ---')[1].startswith('\n\n--- UNCITED NEW SENTENCES ---\n\nU3. "Beta extends Alpha."')


@pytest.mark.parametrize('ref,key', [
    ('https://doi.org/10.1234/AB(c)', '10.1234_ab_c_'),
    ('10.1234/x', '10.1234_x'),
    ('https://arxiv.org/abs/2401.00001v2', '10.48550_arxiv.2401.00001'),
    ('https://arxiv.org/pdf/2401.00001.pdf', '10.48550_arxiv.2401.00001'),
    ('https://openalex.org/W123', 'w123'),
    ('W123', 'w123'),
    ('https://example.com/paper.pdf', None),
])
def test_source_key_names_papers_by_doi(ref, key):
    assert podarcis.source_key(ref) == key


def test_sources_dir_is_a_private_user_cache(tmp_path):
    folder = podarcis.sources_dir()
    assert folder == tmp_path / 'cache' / 'podarcis' / 'sources' and folder.stat().st_mode & 0o777 == 0o700


def test_prune_sources_drops_least_recently_used_papers_but_keeps_unfree_ones():
    folder = podarcis.sources_dir()

    def paper(key, age_days, pdf_url, size=1000):
        (folder / f'{key}.pdf').write_bytes(b'x' * size)
        (folder / f'{key}.md').write_text('text', encoding='utf-8')
        (folder / f'{key}.json').write_text(json.dumps({'pdf_url': pdf_url}), encoding='utf-8')
        t = time.time() - age_days * 86400
        for ext in ('pdf', 'md', 'json'):
            os.utime(folder / f'{key}.{ext}', (t, t))

    paper('10.1_old', 30, 'https://example.org/old.pdf')
    os.link(folder / '10.1_old.pdf', folder / 'w1.pdf')  # an alias name of the same paper
    paper('10.1_paywalled', 60, None)  # no free copy: the user supplied it
    paper('10.1_mid', 20, 'https://example.org/mid.pdf')
    paper('10.1_new', 1, 'https://example.org/new.pdf')
    assert podarcis.prune_sources(10**9) == []
    # 10.1_old's PDF is freed only once its alias w1 goes too; the paywalled paper is older but stays, and its size
    # does not count against the cap, so two free papers fit in 2200 bytes.
    assert sorted(podarcis.prune_sources(2200)) == ['10.1_old', 'w1']
    assert podarcis.prune_sources(2200) == []
    assert sorted(podarcis.prune_sources(0)) == ['10.1_mid', '10.1_new']
    assert sorted(f.name for f in folder.iterdir()) == ['10.1_paywalled.json', '10.1_paywalled.md', '10.1_paywalled.pdf']


def test_factcheck_points_to_local_copies(wiki):
    commit_all(wiki)
    (wiki / 'delta.md').write_text(
        '---\ntype: concept\ntitle: Delta\ndescription: Fourth.\n---\n\n# Delta\n\n'
        'Delta is fast.[^a] Delta is small.[^b]\n\n'
        '[^a]: A (2024) — [arXiv](https://arxiv.org/abs/2401.00001) · [PDF](https://arxiv.org/pdf/2401.00001) (p. 2, full-text)\n'
        '[^b]: B (2024) — [DOI](https://doi.org/10.9/b) (abstract-only)\n',
        encoding='utf-8')
    text = podarcis.sources_dir() / '10.48550_arxiv.2401.00001.md'
    text.write_text('## Page 2\n\nDelta is fast.\n', encoding='utf-8')
    brief = podarcis.factcheck_cmd(wiki, ['delta.md'])
    assert f'(p. 2, full-text)\n   Local copy: {text}\n' in brief
    assert brief.count('Local copy:') == 1

    pdf = podarcis.sources_dir() / '10.48550_arxiv.2401.00001.pdf'
    pdf.write_bytes(b'%PDF-1.4\n')
    brief = podarcis.factcheck_cmd(wiki, ['delta.md'])
    assert f'(p. 2, full-text)\n   Local copy: {text}, {pdf}\n' in brief
    assert brief.count('Local copy:') == 1

    os.utime(pdf, (0, 0))  # listing a local copy marks it as used
    podarcis.factcheck_cmd(wiki, ['delta.md'])
    assert pdf.stat().st_mtime > time.time() - 60


def test_check_glossary_skips_title_h1_and_flags_format_and_duplicates(wiki):
    (wiki / 'glossary.md').write_text(GLOSSARY, encoding='utf-8')
    (wiki / 'index.md').write_text((wiki / 'index.md').read_text(encoding='utf-8') + '- [Terms](./glossary.md)\n', encoding='utf-8')
    report = podarcis.check_cmd(wiki)
    assert not [w for w in report['warnings'] if w['page'] == 'glossary.md']

    (wiki / 'more_terms.md').write_text(
        GLOSSARY.replace('title: Terms', 'title: More terms').replace('# Foundation\n\n*groundwork, base layer*', '# Delta\n\n*Groundwork*')
        .replace('# Gamma\n\nA term no page uses.', '# Epsilon\n\n## Details\n\n| a | b |\n\n[^x]: Early.'),
        encoding='utf-8',
    )
    report = podarcis.check_cmd(wiki)
    dupes = sorted((w['page'], w['line']) for w in report['warnings'] if w['code'] == 'duplicate_term')
    assert dupes == [('glossary.md', 8), ('more_terms.md', 8)]
    formats = [w['message'].split(';')[0] for w in report['warnings'] if w['code'] == 'glossary_format']
    assert formats == ['Sub-heading inside a definition', 'Table inside a definition', 'Footnote definition before %%END%%']


def test_check_clean_wiki_and_abstract_only_stats(wiki):
    report = podarcis.check_cmd(wiki)
    assert report['ok'] is True
    assert report['errors'] == []
    assert report['warnings'] == []
    assert report['stats'] == {
        'pages': 2,
        'abstract_only': [{'page': 'beta.md', 'id': 's2'}],
    }

    proc = run_cli('check', '-w', str(wiki), '--json')
    assert proc.returncode == 0
    assert json.loads(proc.stdout)['ok'] is True


def test_check_errors_and_exit_code(wiki):
    (wiki / 'no_fm.md').write_text('# No FM\n', encoding='utf-8')
    (wiki / 'bad_yaml.md').write_text('---\nfoo: [unclosed\n---\n', encoding='utf-8')
    (wiki / 'no_type.md').write_text('---\ntitle: Missing Type\n---\n', encoding='utf-8')
    (wiki / 'broken.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Broken\n'
        'description: Broken links and footnotes.\n'
        '---\n\n# Missing Type\n\n'
        'Missing footnote[^missing] and [bad link](./nope.md) and [bad anchor](./alpha.md#missing) '
        'and [self anchor](#nope).\n\n'
        '[^unused]: [Unused](https://example.org)\n',
        encoding='utf-8',
    )

    report = podarcis.check_cmd(wiki)
    assert report['ok'] is False
    codes = {e['code'] for e in report['errors']}
    assert codes == {
        'frontmatter_invalid',
        'footnote_undefined',
        'footnote_unused',
        'broken_link',
        'broken_anchor',
    }
    # OKF 0.3 §3.2: a .md file without frontmatter or type is not a concept; validators warn.
    assert {'frontmatter_missing', 'missing_type'} <= {w['code'] for w in report['warnings']}

    proc = run_cli('check', '-w', str(wiki), '--json')
    assert proc.returncode == 1
    assert json.loads(proc.stdout)['ok'] is False


def test_check_warnings_and_graph_health(tmp_path):
    v = tmp_path / 'v'
    v.mkdir(parents=True)

    # 10 pages to trigger orphan_page (>=3) plus specific warnings.
    (v / 'p1.md').write_text(
        '---\n'
        'type: concept\n'
        'stale_after: 2020-01-01\n'
        '---\n\n'
        '## Section One\n\n'
        'Claim A[^a1] and B[^a2].\n\n'
        '## Section Two\n\n'
        'Claim C[^b1] and D[^b2].\n\n'
        '## Section Three\n\nText.\n\n'
        '## Section Four\n\nText.\n\n'
        '## Section Five\n\nText.\n\n'
        '[^a1]: No link here\n'
        '[^a2]: [Paper](https://doi.org/10.1234/x)\n'
        '[^b1]: [Doc](https://example.org/1)\n'
        '[^b2]: [Doc](https://example.org/2)\n',
        encoding='utf-8',
    )
    for i in range(2, 11):
        (v / f'p{i}.md').write_text(
            f'---\ntype: concept\ntitle: P{i}\ndescription: Desc {i}.\n---\n\n# P{i}\n\nLead {i}.\n',
            encoding='utf-8',
        )

    report = podarcis.check_cmd(v, max_words=10, max_sections=4)
    assert report['ok'] is True
    wcodes = {w['code'] for w in report['warnings']}
    assert {
        'missing_index',
        'missing_title',
        'missing_description',
        'missing_lead',
        'page_too_long',
        'too_many_sections',
        'footnote_no_link',
        'paper_missing_coverage',
        'stale_after_expired',
        'orphan_page',
    }.issubset(wcodes)


def test_check_ignores_fenced_code_blocks(wiki):
    (wiki / 'alpha.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Alpha\n'
        'description: First concept.\n'
        '---\n\n# Alpha\n\n'
        'Alpha lead.[see below](#example)\n\n'
        '```markdown\n'
        'Fake footnote[^not_real] and [fake link](./does_not_exist.md)\n'
        '```\n\n'
        '## Example\n\n'
        'Clean body.\n',
        encoding='utf-8',
    )
    report = podarcis.check_cmd(wiki)
    assert report['ok'] is True
    assert report['errors'] == []


def test_extract_formats_and_out(tmp_path, pdf):
    # PDF
    pdf_md = extract.extract_cmd(pdf)
    assert '## Page 1' in pdf_md
    assert 'Synthetic research workflow test.' in pdf_md

    # DOCX
    docx_path = tmp_path / 'notes.docx'
    d = docx.Document()
    d.add_heading('Decisions', level=1)
    d.add_paragraph('Use OKF.')
    d.save(str(docx_path))
    docx_md = extract.extract_cmd(docx_path)
    assert '## Decisions' in docx_md
    assert 'Use OKF.' in docx_md

    # PPTX
    pptx_path = tmp_path / 'deck.pptx'
    prs = pptx.Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = 'Intro'
    slide.notes_slide.notes_text_frame.text = 'Speaker note.'
    prs.save(str(pptx_path))
    pptx_md = extract.extract_cmd(pptx_path)
    assert '## Slide 1' in pptx_md
    assert '**Intro**' in pptx_md
    assert 'Speaker notes:' in pptx_md

    # XLSX
    xlsx_path = tmp_path / 'data.xlsx'
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Metrics'
    ws.append(['Metric', 'Value'])
    ws.append(['Accuracy', 0.95])
    wb.save(str(xlsx_path))
    xlsx_md = extract.extract_cmd(xlsx_path)
    assert '## Sheet Metrics' in xlsx_md
    assert '| Accuracy | 0.95 |' in xlsx_md

    # CSV + --out CLI
    csv_path = tmp_path / 'data.csv'
    csv_path.write_text('a,b\n1,2\n', encoding='utf-8')
    out_path = tmp_path / 'out.md'
    proc = run_cli(str(csv_path), '--out', str(out_path), script=EXTRACT_SCRIPT)
    assert proc.returncode == 0
    assert '| 1 | 2 |' in out_path.read_text(encoding='utf-8')


def test_setup_create_register_and_clone(tmp_path):
    cfg = tmp_path / 'config.yaml'

    # 1. Create a new wiki
    new_v = tmp_path / 'My Science Wiki'
    res = podarcis.wiki_add_cmd('my-science-wiki', new_v, 'Topics')
    assert res['mode'] == 'created'
    assert res['name'] == 'my-science-wiki'
    stub = Path.home() / '.agents' / 'skills' / 'wiki-my-science-wiki' / 'SKILL.md'
    assert res['skill'] == str(stub)
    assert not cfg.exists()  # setup never writes the user config
    assert (new_v / 'index.md').is_file()
    assert not (new_v / 'wiki').exists()
    assert 'podarcis' in (new_v / 'AGENTS.md').read_text(encoding='utf-8').lower()
    assert not (new_v / '.gitignore').exists()
    assert (new_v / 'podarcis.yaml').read_text(encoding='utf-8').startswith('# Podarcis wiki')
    assert (new_v / '.git').is_dir()
    assert podarcis.check_cmd(new_v)['ok'] is True

    # 2. Register an existing non-empty wiki without modifying its files
    existing_v = tmp_path / 'Existing'
    existing_v.mkdir(parents=True)
    (existing_v / 'index.md').write_text('# Existing wiki\n', encoding='utf-8')
    proc = run_cli(
        'wiki', 'add', 'custom', str(existing_v),
        '--topics', 'Existing topics',
        '--json',
    )
    assert proc.returncode == 0
    reg_res = json.loads(proc.stdout)
    assert reg_res['mode'] == 'registered'
    assert (existing_v / 'index.md').read_text(encoding='utf-8') == '# Existing wiki\n'
    assert [w['name'] for w in podarcis.wiki_list_cmd()] == ['custom', 'my-science-wiki']

    # 3. Clone an existing git repo into a new path
    subprocess.run(['git', '-C', str(new_v), 'add', '.'], check=True)
    subprocess.run(
        [
            'git', '-C', str(new_v),
            '-c', 'user.name=Test', '-c', 'user.email=test@example.com',
            'commit', '-q', '-m', 'init',
        ],
        check=True,
    )
    cloned_v = tmp_path / 'Cloned'
    clone_res = podarcis.wiki_add_cmd('cloned', cloned_v, 'Topics', remote_url=str(new_v))
    assert clone_res['mode'] == 'cloned'
    assert clone_res['read_only'] is False
    assert (cloned_v / 'index.md').is_file()


def test_setup_read_only(tmp_path):
    src_v = tmp_path / 'TeamWiki'
    podarcis.wiki_add_cmd('teamwiki', src_v, 'Topics')
    subprocess.run(['git', '-C', str(src_v), 'add', '.'], check=True)
    subprocess.run(
        [
            'git', '-C', str(src_v),
            '-c', 'user.name=Test', '-c', 'user.email=test@example.com',
            'commit', '-q', '-m', 'init',
        ],
        check=True,
    )

    ro_v = tmp_path / 'TeamWikiRO'
    proc = run_cli(
        'wiki', 'add', 'teamwikiro', str(ro_v),
        '--remote', str(src_v),
        '--read-only',
        '--json',
    )
    assert proc.returncode == 0
    res = json.loads(proc.stdout)
    assert res['mode'] == 'cloned'
    assert res['read_only'] is True

    wikis = {v['name']: v for v in podarcis.wiki_list_cmd()}
    assert wikis['teamwiki']['read_only'] is False
    assert wikis['teamwikiro']['read_only'] is True

    stub = lambda name: podarcis.read_front_matter(Path.home() / '.agents' / 'skills' / f'wiki-{name}' / 'SKILL.md')[0]
    assert 'podarcis-read-only' not in stub('teamwiki')['metadata']
    assert stub('teamwikiro')['metadata']['podarcis-read-only'] == 'true'

    # A new read-only wiki with nothing to clone is refused
    with pytest.raises(ValueError, match='needs --remote'):
        podarcis.wiki_add_cmd('emptyro', tmp_path / 'EmptyRO', 'Topics', read_only=True)
    assert not (tmp_path / 'EmptyRO').exists()

    # Only `wiki set --no-read-only` clears the flag
    assert podarcis.wiki_set_cmd('teamwikiro', read_only=False)['read_only'] is False
    assert 'podarcis-read-only' not in stub('teamwikiro')['metadata']


def test_check_summary_flag(wiki):
    proc = run_cli('check', '-w', str(wiki), '--summary', '--json')
    assert proc.returncode == 0
    summary = json.loads(proc.stdout)
    assert summary == {
        'ok': True,
        'pages': 2,
        'errors': 0,
        'warnings': 0,
        'error_codes': {},
        'warning_codes': {},
        'abstract_only': 1,
    }

    (wiki / 'bad.md').write_text('---\nfoo: [unclosed\n---\n', encoding='utf-8')
    proc_fail = run_cli('check', '-w', str(wiki), '--summary', '--json')
    assert proc_fail.returncode == 1
    summary_fail = json.loads(proc_fail.stdout)
    assert summary_fail['ok'] is False
    assert summary_fail['errors'] == 1
    assert summary_fail['error_codes'] == {'frontmatter_invalid': 1}


def test_config_precedence_and_allowed_sources(tmp_path, wiki):
    user_cfg = tmp_path / 'config.yaml'
    user_cfg.write_text(
        'max_words: 5\n'
        'max_sections: 3\n'
        'search_mode: academic\n'
        'subagents:\n'
        '  coldread: false\n'
        'allowed_sources:\n'
        '  - doi.org\n',
        encoding='utf-8',
    )
    (wiki / 'podarcis.yaml').write_text(
        'max_words: 500\n'
        'subagents: {factcheck: false}\n'
        'allowed_sources:\n'
        '  - company.com\n'
        '  - doi.org\n',
        encoding='utf-8',
    )

    cfg = podarcis.load_config(user_cfg, wiki)
    assert cfg == {
        'max_words': 500,
        'max_sections': 3,
        'max_pages_per_dir': 10,
        'max_list_item_words': 40,
        'subagents': {'coldread': False, 'factcheck': False},  # merged key by key across user and wiki
        'search_mode': 'academic',
        'allowed_sources': ['company.com', 'doi.org'],
        'types': [],
        'ignore_warnings': [],
        'error_on_warnings': [],
        'check_updates': True,
        'source_cache_mb': 2048,
    }

    (wiki / 'alpha.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Alpha\n'
        'description: First concept.\n'
        '---\n\n# Alpha\n\n'
        'Claim A[^a], B[^b], D[^d].\n\n'
        '[^a]: [DOI](https://doi.org/10.1234/example) · [PDF](https://company.com/papers/example.pdf) (p. 1, full-text)\n'
        '[^b]: [Internal](https://gitlab.company.com/org/repo) (accessed 2026-12-07)\n'
        '[^d]: [Web](https://example.org/post) (accessed 2026-12-07)\n',
        encoding='utf-8',
    )

    proc = run_cli('check', '-w', str(wiki), '--summary', '--json', config=user_cfg)
    assert proc.returncode == 1
    summary = json.loads(proc.stdout)
    assert summary['ok'] is False
    assert summary['error_codes'] == {'abstract_only_citation': 1}
    assert summary['warning_codes'] == {'disallowed_source': 1}

    idx_proc = run_cli('index', '-w', str(wiki))
    assert idx_proc.returncode == 0
    assert not idx_proc.stdout.startswith('[config]')
    assert 'alpha.md — [concept] Alpha: First concept.' in idx_proc.stdout

    bad_cfg = tmp_path / 'bad.yaml'
    bad_cfg.write_text('search_mode: invalid\n', encoding='utf-8')
    with pytest.raises(ValueError, match='search_mode'):
        podarcis.load_config(bad_cfg)
    for bad in ('subagents: false\n', 'subagents: {coldread: 0}\n', 'subagents: {review: false}\n'):
        bad_cfg.write_text(bad, encoding='utf-8')
        with pytest.raises(ValueError, match='subagents'):
            podarcis.load_config(bad_cfg)



def test_unknown_config_key_warns(tmp_path, wiki):
    user_cfg = tmp_path / 'config.yaml'
    user_cfg.write_text('bogus_user_key: 1\n', encoding='utf-8')
    (wiki / 'podarcis.yaml').write_text(
        'max_words: 200\n'
        'sources:\n'
        '  gitlab: []\n',
        encoding='utf-8',
    )

    proc = run_cli('check', '-w', str(wiki), '--json', config=user_cfg)
    assert proc.returncode == 0
    report = json.loads(proc.stdout)
    assert report['ok'] is True
    unknown_warnings = [w for w in report['warnings'] if w['code'] == 'unknown_config_key']
    assert len(unknown_warnings) == 2
    assert any(w['page'] == 'podarcis.yaml' and "'sources'" in w['message'] for w in unknown_warnings)
    assert any(w['page'] == str(user_cfg) and "'bogus_user_key'" in w['message'] for w in unknown_warnings)

    proc_summary = run_cli('check', '-w', str(wiki), '--summary', '--json', config=user_cfg)
    assert proc_summary.returncode == 0
    summary = json.loads(proc_summary.stdout)
    assert summary['warning_codes']['unknown_config_key'] == 2


def test_allowed_sources_prefixes_and_regex(tmp_path, wiki):
    (wiki / 'podarcis.yaml').write_text(
        'allowed_sources:\n'
        '  - doi.org\n'
        '  - git.example.com/team/docs\n'
        '  - https://internal.example.org/wiki\n'
        '  - docs.company.com/team\n'
        '  - re:^https://drive\\.google\\.com/file/d/[a-z0-9]+\n'
        '  - ^https://arxiv\\.org/abs/\\d{4}\\.\\d+\n',
        encoding='utf-8',
    )
    (wiki / 'alpha.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Alpha\n'
        'description: Prefix and regex matching.\n'
        '---\n\n# Alpha\n\n'
        'Ok[^ok1] [^ok2] [^ok3] [^ok4] [^ok5] and bad[^bad1] [^bad2] [^bad3] [^bad4].\n\n'
        '[^ok1]: [Wiki](https://git.example.com/team/docs/-/wikis/home) (accessed 2026-12-07)\n'
        '[^ok2]: [Internal](https://internal.example.org/wiki/page) (accessed 2026-12-07)\n'
        '[^ok3]: [Team](https://docs.company.com/team/spec) (accessed 2026-12-07)\n'
        '[^ok4]: [Drive](https://drive.google.com/file/d/abc123/view) (accessed 2026-12-07)\n'
        '[^ok5]: [ArXiv](https://arxiv.org/abs/2501.12345) (p. 1, full-text)\n'
        '[^bad1]: [Evil](https://git.example.com/team/docs-evil) (accessed 2026-12-07)\n'
        '[^bad2]: [OtherRepo](https://git.example.com/other/repo) (accessed 2026-12-07)\n'
        '[^bad3]: [OtherTeam](https://docs.company.com/other/spec) (accessed 2026-12-07)\n'
        '[^bad4]: [OtherSite](https://other.org/page) (accessed 2026-12-07)\n',
        encoding='utf-8',
    )

    proc = run_cli('check', '-w', str(wiki), '--json')
    assert proc.returncode == 0
    report = json.loads(proc.stdout)
    assert report['ok'] is True
    disallowed = [w for w in report['warnings'] if w['code'] == 'disallowed_source']
    assert len(disallowed) == 4
    messages = '\n'.join(w['message'] for w in disallowed)
    assert 'docs-evil' in messages
    assert 'other/repo' in messages
    assert 'other/spec' in messages
    assert 'other.org/page' in messages

    # Invalid regex in allowed_sources raises ValueError
    (wiki / 'podarcis.yaml').write_text(
        'allowed_sources:\n'
        '  - re:[unclosed\n',
        encoding='utf-8',
    )
    with pytest.raises(ValueError, match='Invalid regex in allowed_sources'):
        podarcis.load_config(tmp_path / 'missing.yaml', wiki)


def test_allowed_sources_ignores_pdf_links(wiki):
    """A [PDF](...) copy of an allowed citation is not checked against allowed_sources; other links still are."""
    (wiki / 'podarcis.yaml').write_text('allowed_sources:\n  - doi.org\n', encoding='utf-8')
    (wiki / 'alpha.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Alpha\n'
        'description: PDF links.\n'
        '---\n\n# Alpha\n\n'
        'Ok[^ok] and bad[^bad].\n\n'
        '[^ok]: [DOI](https://doi.org/10.1234/x) · [PDF](https://repository.example.edu/x.pdf) (p. 1, full-text)\n'
        '[^bad]: [DOI](https://doi.org/10.1234/y) · [Mirror](https://mirror.example.net/y.pdf) (p. 1, full-text)\n',
        encoding='utf-8',
    )
    report = json.loads(run_cli('check', '-w', str(wiki), '--json').stdout)
    messages = [w['message'] for w in report['warnings'] if w['code'] == 'disallowed_source']
    assert len(messages) == 1
    assert 'mirror.example.net' in messages[0]


def test_allowed_sources_local_folders(tmp_path, wiki):
    """`path:` entries restrict local footnote links to those folders; body links stay free."""
    evidence = tmp_path / 'evidence'
    (evidence / 'nutrition').mkdir(parents=True)
    (evidence / 'nutrition' / 'protein.md').write_text('# Protein\n', encoding='utf-8')
    (tmp_path / 'notes.md').write_text('# Notes\n', encoding='utf-8')
    (wiki / 'podarcis.yaml').write_text('allowed_sources:\n  - path:../evidence\n', encoding='utf-8')
    (wiki / 'alpha.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Alpha\n'
        'description: Local source folders.\n'
        '---\n\n# Alpha\n\n'
        'Context lives in [notes](../notes.md). Ok[^ok] and bad[^outside] [^escape] [^same] [^url].\n\n'
        '[^ok]: [Protein](../evidence/nutrition/protein.md#protein)\n'
        '[^outside]: [Notes](../notes.md)\n'
        '[^escape]: [Notes](../evidence/../notes.md)\n'
        '[^same]: [Beta](beta.md)\n'
        '[^url]: [DOI](https://doi.org/10.1234/x) (p. 1, full-text)\n',
        encoding='utf-8',
    )

    def disallowed():
        report = json.loads(run_cli('check', '-w', str(wiki), '--json').stdout)
        return {w['line']: w['message'] for w in report['warnings'] if w['code'] == 'disallowed_source' and w['page'] == 'alpha.md'}

    found = disallowed()
    assert len(found) == 4  # outside, the ../ escape, the same-wiki page, and the URL (no URL entries means no URL passes)
    messages = '\n'.join(found.values())
    assert 'protein.md' not in messages and 'path:../evidence' in messages and 'doi.org' in messages

    # Citing the wiki's own pages takes `path:.`; URL entries still govern URLs.
    (wiki / 'podarcis.yaml').write_text('allowed_sources:\n  - path:../evidence\n  - path:.\n  - doi.org\n', encoding='utf-8')
    assert len(disallowed()) == 2

    # Without `path:` entries, local footnote links are not restricted.
    (wiki / 'podarcis.yaml').write_text('allowed_sources:\n  - doi.org\n', encoding='utf-8')
    assert disallowed() == {}

    (wiki / 'podarcis.yaml').write_text('allowed_sources:\n  - path:../evidnce\n', encoding='utf-8')
    with pytest.raises(ValueError, match='not a folder'):
        podarcis.load_config(tmp_path / 'missing.yaml', wiki)


def test_check_urls_warns_on_unreachable_or_http_error(monkeypatch, wiki):
    import io
    import urllib.error
    import urllib.request

    (wiki / 'alpha.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Alpha\n'
        'description: First concept.\n'
        '---\n\n# Alpha\n\n'
        'Alpha claim[^s1] and another[^s2] and dead[^s3].\n\n'
        '[^s1]: [DOI](https://doi.org/10.1234/ok) · [PDF](https://example.org/ok.pdf) (p. 1, full-text)\n'
        '[^s2]: [DOI](https://doi.org/10.1234/missing) (p. 2, full-text)\n'
        '[^s3]: [PDF](https://example.org/down.pdf) (accessed 2026-12-07)\n',
        encoding='utf-8',
    )

    class _OkResp(io.BytesIO):
        def __enter__(self):
            return self
        def __exit__(self, *args):
            self.close()

    calls: list[tuple[str, str]] = []

    def fake_urlopen(req, timeout=5.0):
        calls.append((req.get_method(), req.full_url))
        if req.full_url == 'https://example.org/ok.pdf' and req.get_method() == 'HEAD':
            raise urllib.error.HTTPError(req.full_url, 405, 'Method Not Allowed', {}, None)
        if req.full_url == 'https://doi.org/10.1234/missing':
            raise urllib.error.HTTPError(req.full_url, 404, 'Not Found', {}, None)
        if req.full_url == 'https://example.org/down.pdf':
            raise urllib.error.URLError('connection refused')
        return _OkResp(b'')

    monkeypatch.setattr(urllib.request, 'urlopen', fake_urlopen)

    # Default check stays offline.
    offline = podarcis.check_cmd(wiki)
    assert offline['ok'] is True
    assert calls == []

    # --check-urls probes footnotes and warns without failing ok.
    online = podarcis.check_cmd(wiki, check_urls=True)
    assert online['ok'] is True
    broken = [w for w in online['warnings'] if w['code'] == 'broken_url']
    assert len(broken) == 2
    assert 'HTTP 404' in broken[0]['message']
    assert 'unreachable' in broken[1]['message']
    assert ('GET', 'https://example.org/ok.pdf') in calls


def test_check_recursive_subfolder_index(wiki):
    (wiki / 'topic' / 'sub').mkdir(parents=True)
    (wiki / 'topic' / 'gamma.md').write_text(
        '---\ntype: concept\ntitle: Gamma\ndescription: Third concept.\n---\n\n# Gamma\n\n'
        'Gamma belongs to [Topic](./index.md).\n',
        encoding='utf-8',
    )
    (wiki / 'topic' / 'sub' / 'delta.md').write_text(
        '---\ntype: concept\ntitle: Delta\ndescription: Fourth concept.\n---\n\n# Delta\n\n'
        'Delta is a nested concept.\n',
        encoding='utf-8',
    )

    # Missing index.md in topic/ and topic/sub/.
    r1 = podarcis.check_cmd(wiki)
    missing = {w['page'] for w in r1['warnings'] if w['code'] == 'missing_index'}
    assert missing == {'topic/index.md', 'topic/sub/index.md'}

    # Add subfolder index.md files; topic/gamma.md back-link must not mask topic/index.md being unlinked from outside.
    (wiki / 'topic' / 'index.md').write_text(
        '# Topic\n\n- [Gamma](./gamma.md)\n- [Sub](./sub/index.md)\n',
        encoding='utf-8',
    )
    (wiki / 'topic' / 'sub' / 'index.md').write_text(
        '# Sub\n\n- [Delta](./delta.md)\n',
        encoding='utf-8',
    )
    r2 = podarcis.check_cmd(wiki)
    assert [w for w in r2['warnings'] if w['code'] == 'missing_index'] == []
    orphans = {w['page'] for w in r2['warnings'] if w['code'] == 'orphan_page'}
    assert orphans == {'topic/index.md'}

    # Link topic/index.md from root index.md -> completely clean.
    (wiki / 'index.md').write_text(
        '---\nokf_version: "0.3"\n---\n\n# Test Wiki\n\n- [Alpha](./alpha.md)\n- [Beta](./beta.md)\n- [Topic](./topic/index.md)\n',
        encoding='utf-8',
    )
    r3 = podarcis.check_cmd(wiki)
    assert r3['ok'] is True
    assert r3['errors'] == []
    assert r3['warnings'] == []


def test_check_folder_too_crowded(wiki):
    topic = wiki / 'topic'
    topic.mkdir()
    links = []
    for i in range(11):
        (topic / f'p{i}.md').write_text(
            f'---\ntype: concept\ntitle: P{i}\ndescription: Desc {i}.\n---\n\n# P{i}\n\n'
            f'Concept {i} in [Topic](./index.md).\n',
            encoding='utf-8',
        )
        links.append(f'- [P{i}](./p{i}.md)')
    (topic / 'index.md').write_text('# Topic\n\n' + '\n'.join(links) + '\n', encoding='utf-8')
    (wiki / 'index.md').write_text(
        '---\nokf_version: "0.3"\n---\n\n# Test Wiki\n\n- [Alpha](./alpha.md)\n- [Beta](./beta.md)\n- [Topic](./topic/index.md)\n',
        encoding='utf-8',
    )

    r_default = podarcis.check_cmd(wiki)
    assert r_default['ok'] is True
    crowded = [w for w in r_default['warnings'] if w['code'] == 'folder_too_crowded']
    assert [w['page'] for w in crowded] == ['topic/index.md']

    (wiki / 'podarcis.yaml').write_text('max_pages_per_dir: 11\n', encoding='utf-8')
    proc_11 = run_cli('check', '-w', str(wiki), '--summary', '--json')
    assert proc_11.returncode == 0
    assert 'folder_too_crowded' not in json.loads(proc_11.stdout)['warning_codes']

    (wiki / 'podarcis.yaml').write_text('max_pages_per_dir: 1\n', encoding='utf-8')
    proc_1 = run_cli('check', '-w', str(wiki), '--summary', '--json')
    assert proc_1.returncode == 0
    assert json.loads(proc_1.stdout)['warning_codes']['folder_too_crowded'] == 2


def test_check_stale_after_datetime_and_ignores_hidden_dir(wiki):
    (wiki / '.hidden').mkdir()
    (wiki / '.hidden' / 'notes.md').write_text('# Untracked raw notes\n', encoding='utf-8')
    (wiki / 'alpha.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Alpha\n'
        'description: First concept.\n'
        'stale_after: 2020-01-01T00:00:00Z\n'
        '---\n\n# Alpha\n\n'
        'Alpha body.\n',
        encoding='utf-8',
    )

    assert [i['path'] for i in podarcis.index_cmd(wiki)] == ['alpha.md', 'beta.md']
    report = podarcis.check_cmd(wiki)
    assert report['ok'] is True
    assert report['errors'] == []
    assert [w['code'] for w in report['warnings']] == ['stale_after_expired']


def test_setup_rejects_slug_collision(tmp_path):
    v1 = tmp_path / 'work' / 'wiki'
    v2 = tmp_path / 'personal' / 'wiki'
    podarcis.wiki_add_cmd('wiki', v1, 'Topics')
    with pytest.raises(ValueError, match='already registered'):
        podarcis.wiki_add_cmd('wiki', v2, 'Topics')


def test_check_ignores_nested_and_indented_fences(wiki):
    (wiki / 'alpha.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Alpha\n'
        'description: First concept.\n'
        '---\n\n# Alpha\n\n'
        'Alpha lead.\n\n'
        '- Example:\n\n'
        '  ```markdown\n'
        '  Fake[^indented] and [bad](./missing.md)\n'
        '  ```\n\n'
        '````markdown\n'
        '```python\n'
        'print("inner")\n'
        '```\n'
        'Still fenced[^nested] and [bad2](./missing2.md)\n'
        '````\n',
        encoding='utf-8',
    )
    report = podarcis.check_cmd(wiki)
    assert report['ok'] is True
    assert report['errors'] == []


def test_check_urls_head_403_fallback_and_trailing_punctuation(monkeypatch, wiki):
    import io
    import urllib.error
    import urllib.request

    (wiki / 'alpha.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Alpha\n'
        'description: First concept.\n'
        '---\n\n# Alpha\n\n'
        'Alpha claim[^s1].\n\n'
        '[^s1]: See https://example.org/protected.\n',
        encoding='utf-8',
    )

    class _OkResp(io.BytesIO):
        def __enter__(self):
            return self
        def __exit__(self, *args):
            self.close()

    calls: list[tuple[str, str]] = []

    def fake_urlopen(req, timeout=5.0):
        calls.append((req.get_method(), req.full_url))
        if req.get_method() == 'HEAD':
            raise urllib.error.HTTPError(req.full_url, 403, 'Forbidden', {}, None)
        return _OkResp(b'')

    monkeypatch.setattr(urllib.request, 'urlopen', fake_urlopen)

    report = podarcis.check_cmd(wiki, check_urls=True)
    assert report['ok'] is True
    assert [w for w in report['warnings'] if w['code'] == 'broken_url'] == []
    assert ('HEAD', 'https://example.org/protected') in calls
    assert ('GET', 'https://example.org/protected') in calls
    assert all(not url.endswith('.') for _, url in calls)


def test_cli_status_path_filters_and_cwd_autodetect(tmp_path, wiki, monkeypatch):
    subprocess.run(['git', 'init', '-q', str(wiki)], check=True)
    user_cfg = tmp_path / 'config.yaml'
    user_cfg.write_text(
        'search_mode: academic\n',
        encoding='utf-8',
    )
    register('demo', wiki, 'Demo wiki', read_only=True)
    (wiki / 'podarcis.yaml').write_text('topics: Demo wiki\nallowed_sources:\n  - doi.org\n', encoding='utf-8')

    (wiki / 'clean_dir').mkdir()
    (wiki / 'clean_dir' / 'index.md').write_text('# Clean\n\n- [Good](./good.md)\n', encoding='utf-8')
    (wiki / 'index.md').write_text(
        (wiki / 'index.md').read_text(encoding='utf-8') + '\n- [clean_dir](./clean_dir/index.md)\n',
        encoding='utf-8',
    )
    (wiki / 'clean_dir' / 'good.md').write_text(
        '---\ntype: concept\ntitle: Good\ndescription: Clean page.\n---\n\n# Good\n\nGood body.\n',
        encoding='utf-8',
    )
    (wiki / 'broken_dir').mkdir()
    (wiki / 'broken_dir' / 'bad.md').write_text('---\nfoo: [unclosed\n---\n', encoding='utf-8')

    v_proc = run_cli('wiki', 'list')
    assert v_proc.returncode == 0
    assert 'demo' in v_proc.stdout and '[read-only]' in v_proc.stdout and 'Demo wiki' in v_proc.stdout

    st_proc = run_cli('open', '-w', 'demo', config=user_cfg)
    assert st_proc.returncode == 0
    assert 'wiki: demo [read-only]' in st_proc.stdout
    assert 'policy: search_mode=academic | allowed_sources=doi.org' in st_proc.stdout
    assert '2 errors (abstract_only_citation=1, frontmatter_invalid=1)' in st_proc.stdout

    st_json = json.loads(run_cli('open', '-w', 'demo', '--json', config=user_cfg).stdout)
    assert st_json['read_only'] is True
    assert st_json['git']['dirty'] is True
    assert st_json['health']['errors'] == 2
    assert st_json['policy'] == {'search_mode': 'academic', 'allowed_sources': ['doi.org'], 'types': []}

    idx_sub = run_cli('index', '-w', 'demo', 'clean_dir', config=user_cfg)
    assert idx_sub.returncode == 0
    assert idx_sub.stdout.splitlines() == ['clean_dir/good.md — [concept] Good: Clean page.']

    chk_clean = run_cli('check', '-w', 'demo', 'clean_dir', config=user_cfg)
    assert chk_clean.returncode == 0
    assert 'OK: 4 pages, 0 errors, 0 warnings' in chk_clean.stdout

    chk_err = run_cli('check', '-w', 'demo', '--errors-only', config=user_cfg)
    assert chk_err.returncode == 1
    assert 'ERROR broken_dir/bad.md [frontmatter_invalid]' in chk_err.stdout
    assert 'WARN ' not in chk_err.stdout

    # Auto-detect wiki from cwd when [wiki] is omitted
    monkeypatch.chdir(wiki)
    auto_proc = run_cli('check', 'clean_dir', config=user_cfg)
    assert auto_proc.returncode == 0
    assert 'OK: 4 pages, 0 errors, 0 warnings' in auto_proc.stdout


def test_extract_marks_pictures_and_renders_pages(tmp_path):
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), 'Results are shown in Figure 1.')
    for i in range(30):  # a vector plot, like most paper figures
        page.draw_line((72 + i * 8, 400), (72 + i * 8, 400 - (i * 37 % 200)))
    page.draw_rect(pymupdf.Rect(72, 180, 330, 400))
    page.insert_text((72, 420), 'Figure 1: Loss curve.')
    pdf_path = tmp_path / 'fig.pdf'
    doc.save(str(pdf_path))

    pdf_md = extract.extract_cmd(pdf_path)
    assert pdf_md.index('Results are shown') < pdf_md.index('[Picture omitted: view with --render 1]') < pdf_md.index('Figure 1: Loss curve.')

    png = tmp_path / 'p1.png'
    proc = run_cli(str(pdf_path), '--render', '1', '--out', str(png), script=EXTRACT_SCRIPT)
    assert proc.returncode == 0, proc.stderr
    assert png.read_bytes().startswith(b'\x89PNG')
    assert 'outside 1-1' in run_cli(str(pdf_path), '--render', '2', '--out', str(png), script=EXTRACT_SCRIPT).stderr
    assert '--render requires --out' in run_cli(str(pdf_path), '--render', '1', script=EXTRACT_SCRIPT).stderr

    # Slide pictures are marked too (they cannot be rendered).
    img = tmp_path / 'img.png'
    pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 8, 8), False).save(str(img))
    prs = pptx.Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    slide.shapes.title.text = 'Architecture'
    slide.shapes.add_picture(str(img), 0, 0)
    pptx_path = tmp_path / 'deck.pptx'
    prs.save(str(pptx_path))
    assert '[Picture omitted]' in extract.extract_cmd(pptx_path)


def test_extract_outline_and_multipage_render(tmp_path):
    import pymupdf

    doc = pymupdf.open()
    for n in (1, 2, 3):
        p = doc.new_page()
        p.insert_text((72, 72), f'Section {n}\nBody text on page {n}.')
    pdf_path = tmp_path / 'multi.pdf'
    doc.save(str(pdf_path))

    md_out = tmp_path / 'multi.md'
    proc = run_cli(str(pdf_path), '--out', str(md_out), '--outline', script=EXTRACT_SCRIPT)
    assert proc.returncode == 0, proc.stderr
    assert md_out.is_file()
    assert 'Total lines:' in proc.stdout
    assert '## Preview' in proc.stdout
    assert '## Headings & Figures' in proc.stdout
    assert '## Page 1' in proc.stdout
    assert 'L1:' in proc.stdout

    # --outline without --out prints only outline to stdout
    proc_only = run_cli(str(pdf_path), '--outline', script=EXTRACT_SCRIPT)
    assert proc_only.returncode == 0, proc_only.stderr
    assert proc_only.stdout == proc.stdout

    # Multi-page --render with --out-dir (comma, range, and combinations)
    out_dir = tmp_path / 'renders'
    proc_render = run_cli(str(pdf_path), '--render', '1,2-3', '--out-dir', str(out_dir), script=EXTRACT_SCRIPT)
    assert proc_render.returncode == 0, proc_render.stderr
    for n in (1, 2, 3):
        png = out_dir / f'page_{n}.png'
        assert png.is_file()
        assert png.read_bytes().startswith(b'\x89PNG')
        assert str(png) in proc_render.stdout

    for i, spec in enumerate(('1,2', '1-2'), 1):
        spec_dir = tmp_path / f'renders-{i}'
        proc_spec = run_cli(str(pdf_path), '--render', spec, '--out-dir', str(spec_dir), script=EXTRACT_SCRIPT)
        assert proc_spec.returncode == 0, proc_spec.stderr
        assert sorted(p.name for p in spec_dir.iterdir()) == ['page_1.png', 'page_2.png']
        for n in (1, 2):
            assert (spec_dir / f'page_{n}.png').read_bytes().startswith(b'\x89PNG')

    # Multi-page --render with --out fails with a clear message
    bad_render = run_cli(str(pdf_path), '--render', '1,2', '--out', str(tmp_path / 'x.png'), script=EXTRACT_SCRIPT)
    assert bad_render.returncode != 0
    assert '--out-dir' in bad_render.stderr


def test_extract_edge_cases_and_errors(tmp_path):
    # Missing file, unsupported extension, and whitespace-only text
    missing = tmp_path / 'missing.txt'
    with pytest.raises(FileNotFoundError):
        extract.extract_cmd(missing)

    bad_ext = tmp_path / 'data.bin'
    bad_ext.write_bytes(b'\x00\x01\x02')
    with pytest.raises(ValueError, match='Unsupported file type'):
        extract.extract_cmd(bad_ext)

    empty_txt = tmp_path / 'empty.txt'
    empty_txt.write_text('   \n\t\n', encoding='utf-8')
    with pytest.raises(ValueError, match='No text could be extracted'):
        extract.extract_cmd(empty_txt)

    proc = run_cli(str(missing), script=EXTRACT_SCRIPT)
    assert proc.returncode == 1
    assert 'FileNotFoundError' in proc.stderr

    # TSV, MD, TXT and control-character stripping
    tsv_path = tmp_path / 'data.tsv'
    tsv_path.write_text('col1\tcol2\nv1\tv2\n', encoding='utf-8')
    assert '| col1 | col2 |' in extract.extract_cmd(tsv_path)
    assert '| v1 | v2 |' in extract.extract_cmd(tsv_path)

    md_path = tmp_path / 'doc.md'
    md_path.write_text('# Heading\n\nBody\x07text.\n', encoding='utf-8')
    assert extract.extract_cmd(md_path) == '# Heading\n\nBodytext.'

    txt_path = tmp_path / 'note.txt'
    txt_path.write_text('Plain\x00 text.\n', encoding='utf-8')
    assert extract.extract_cmd(txt_path) == 'Plain text.'

    # CSV truncation at TABLE_ROWS (200)
    big_csv = tmp_path / 'big.csv'
    rows = ['id,val'] + [f'{i},v{i}' for i in range(1, 206)]
    big_csv.write_text('\n'.join(rows) + '\n', encoding='utf-8')
    big_md = extract.extract_cmd(big_csv)
    assert '_First 200 of 205 data rows;' in big_md

    # extract.table escapes '|', pads ragged rows, and skips blank rows
    tbl = extract.table([['A|B', 'C'], ['', ''], ['1']])
    assert tbl == '| A\\|B | C |\n| --- | --- |\n| 1 |  |'

    # DOCX Title, List Bullet, and table
    docx_path = tmp_path / 'rich.docx'
    d = docx.Document()
    d.add_paragraph('Doc Title', style='Title')
    d.add_paragraph('First bullet', style='List Bullet')
    t = d.add_table(rows=2, cols=2)
    t.cell(0, 0).text = 'K'
    t.cell(0, 1).text = 'V'
    t.cell(1, 0).text = 'x'
    t.cell(1, 1).text = 'y'
    d.save(str(docx_path))
    docx_md = extract.extract_cmd(docx_path)
    assert '## Doc Title' in docx_md
    assert '- First bullet' in docx_md
    assert '| K | V |' in docx_md
    assert '| x | y |' in docx_md

    # PPTX table shape
    pptx_path = tmp_path / 'table.pptx'
    prs = pptx.Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    shape = slide.shapes.add_table(2, 2, 0, 0, 1000, 1000)
    shape.table.cell(0, 0).text = 'Col1'
    shape.table.cell(0, 1).text = 'Col2'
    shape.table.cell(1, 0).text = 'a'
    shape.table.cell(1, 1).text = 'b'
    prs.save(str(pptx_path))
    pptx_md = extract.extract_cmd(pptx_path)
    assert '| Col1 | Col2 |' in pptx_md
    assert '| a | b |' in pptx_md


def test_check_edge_cases_anchors_stale_and_index_json(wiki):
    (wiki / 'has space.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Has Space\n'
        'description: Target with space.\n'
        '---\n\n# Has Space\n\n'
        'Back to [Alpha](./alpha.md).\n',
        encoding='utf-8',
    )
    (wiki / 'alpha.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Alpha\n'
        'description: First concept.\n'
        'stale_after: not-a-date\n'
        '---\n\n# Alpha\n\n'
        'See [First](#notes), [Second](#notes-1), [Missing](#notes-2), '
        'and [Space](./has%20space.md).\n\n'
        '## Notes\n\nFirst.\n\n'
        '## Notes\n\nSecond.\n',
        encoding='utf-8',
    )
    (wiki / 'index.md').write_text(
        '---\nokf_version: "0.3"\n---\n\n# Test Wiki\n\n- [Alpha](./alpha.md)\n- [Beta](./beta.md)\n- [Has Space](./has%20space.md)\n',
        encoding='utf-8',
    )

    report = podarcis.check_cmd(wiki)
    assert report['ok'] is False
    assert [e['code'] for e in report['errors']] == ['broken_anchor']
    assert '#notes-2' in report['errors'][0]['message']
    assert [w['code'] for w in report['warnings']] == ['invalid_stale_after']

    proc = run_cli('index', '-w', str(wiki), '--json')
    assert proc.returncode == 0
    items = json.loads(proc.stdout)
    paths = [i['path'] for i in items]
    assert 'alpha.md' in paths
    assert 'beta.md' in paths


def test_setup_clone_empty_remote_scaffolds_new_wiki(tmp_path):
    remote = tmp_path / 'remote.git'
    subprocess.run(['git', 'init', '-q', '--bare', str(remote)], check=True)
    wiki = tmp_path / 'New'
    res = podarcis.wiki_add_cmd('new', wiki, 'Topics', remote_url=str(remote))
    assert res['mode'] == 'cloned'
    assert res['git_initialized'] is False
    assert (wiki / 'index.md').is_file()
    assert 'maintained%20with-Podarcis' in (wiki / 'README.md').read_text(encoding='utf-8')
    assert not (wiki / '.gitignore').exists()
    assert podarcis._git_info(wiki)['has_remote'] is True
    assert podarcis.check_cmd(wiki)['ok'] is True


def test_setup_remote_clones_new_paths_and_attaches_to_existing(tmp_path):
    remote = tmp_path / 'remote.git'
    subprocess.run(['git', 'init', '-q', '--bare', str(remote)], check=True)
    url = str(remote)
    origin = lambda p: subprocess.run(
        ['git', '-C', str(p), 'remote', 'get-url', 'origin'],
        capture_output=True, text=True, check=True,
    ).stdout.strip()

    # New path: cloned, so origin is set
    res = podarcis.wiki_add_cmd('new', tmp_path / 'New', 'Topics', remote_url=url)
    assert res['mode'] == 'cloned' and res['has_remote'] is True

    # Existing git wiki without a remote: adding it with --remote sets origin; an origin that already matches is kept
    local = tmp_path / 'Local'
    local.mkdir()
    (local / 'index.md').write_text('# Local\n', encoding='utf-8')
    subprocess.run(['git', 'init', '-q', str(local)], check=True)
    res = podarcis.wiki_add_cmd('local', local, 'Topics', remote_url=url)
    assert res['mode'] == 'registered' and origin(local) == url
    podarcis.wiki_remove_cmd('local')
    assert podarcis.wiki_add_cmd('local', local, 'Topics', remote_url=url)['has_remote'] is True

    # Not pushed yet (no upstream) until the first `git push -u origin HEAD`
    git = lambda *a: subprocess.run(
        ['git', '-C', str(local), '-c', 'user.name=T', '-c', 'user.email=t@t', *a], check=True
    )
    assert podarcis._git_info(tmp_path / 'New')['has_upstream'] is False
    assert podarcis._git_info(local)['has_upstream'] is False
    git('add', '.')
    git('commit', '-q', '-m', 'init')
    git('push', '-q', '-u', 'origin', 'HEAD')
    assert podarcis._git_info(local)['has_upstream'] is True

    # Existing non-git folder: files kept, git init, origin added
    plain = tmp_path / 'Plain'
    plain.mkdir()
    (plain / 'existing.txt').write_text('keep', encoding='utf-8')
    res = podarcis.wiki_add_cmd('plain', plain, 'Topics', remote_url=url)
    assert res['git_initialized'] is True and origin(plain) == url
    assert (plain / 'existing.txt').read_text(encoding='utf-8') == 'keep'
    assert not (plain / 'index.md').exists()

    # Rejected, leaving the repo untouched: different origin, or nested in a larger repo
    with pytest.raises(ValueError, match='already has origin'):
        podarcis.wiki_add_cmd('local', local, 'Topics', remote_url='https://example.com/other.git')
    assert origin(local) == url
    outer = tmp_path / 'outer'
    subprocess.run(['git', 'init', '-q', str(outer)], check=True)
    (outer / 'wiki').mkdir()
    (outer / 'wiki' / 'index.md').write_text('# wiki\n', encoding='utf-8')
    with pytest.raises(ValueError, match='inside the Git repo'):
        podarcis.wiki_add_cmd('outer', outer / 'wiki', 'Topics', remote_url=url)
    assert subprocess.run(['git', '-C', str(outer), 'remote'], capture_output=True, text=True).stdout == ''


def test_setup_enforces_git_without_nesting(tmp_path):
    # Registering an unversioned writable folder initializes Git
    plain = tmp_path / 'Plain'
    plain.mkdir()
    (plain / 'index.md').write_text('# Plain\n', encoding='utf-8')
    res = podarcis.wiki_add_cmd('plain', plain, 'Topics')
    assert res['mode'] == 'registered'
    assert res['git_initialized'] is True
    assert (plain / '.git').is_dir()

    # A wiki inside an existing repo reuses it instead of nesting a new one
    for mode, path in [('registered', plain / 'notes'), ('created', plain / 'wiki')]:
        if mode == 'registered':
            path.mkdir()
            (path / 'index.md').write_text('# Notes\n', encoding='utf-8')
        res = podarcis.wiki_add_cmd(path.name, path, 'Topics')
        assert res['mode'] == mode
        assert res['git_initialized'] is False
        assert not (path / '.git').exists()
        assert podarcis._git_info(path) is not None

    # Read-only wikis are never modified
    ro = tmp_path / 'ReadOnly'
    ro.mkdir()
    (ro / 'index.md').write_text('# RO\n', encoding='utf-8')
    (ro / 'podarcis.yaml').write_text('topics: Read-only topics\n', encoding='utf-8')
    res = podarcis.wiki_add_cmd('readonly', ro, read_only=True)
    assert res['git_initialized'] is False
    assert not (ro / '.git').exists()


def test_status_non_git_and_unregistered(tmp_path, wiki):
    empty_cfg = tmp_path / 'empty.yaml'
    proc = run_cli('open', '-w', str(wiki), config=empty_cfg)
    assert proc.returncode == 0
    assert 'git: none' in proc.stdout

    proc_json = run_cli('open', '-w', str(wiki), '--json', config=empty_cfg)
    assert proc_json.returncode == 0
    data = json.loads(proc_json.stdout)
    assert data['name'] is None
    assert data['git'] is None
    assert data['git_installed'] is True


def test_missing_git_is_reported_not_mistaken_for_no_repo(tmp_path, wiki, monkeypatch):
    monkeypatch.setenv('PATH', str(tmp_path / 'empty-bin'))
    cfg = tmp_path / 'cfg.yaml'
    assert 'git: not installed' in run_cli('open', '-w', str(wiki), config=cfg).stdout
    assert json.loads(run_cli('open', '-w', str(wiki), '--json', config=cfg).stdout)['git_installed'] is False
    proc = run_cli('wiki', 'add', 'new', str(tmp_path / 'new'), '--topics', 'Topics')
    assert proc.returncode == 1
    assert 'git is not installed' in proc.stderr


def test_academic_mode_forbids_abstract_only_citations(tmp_path):
    v = tmp_path / 'AcademicWiki'
    v.mkdir()
    (v / 'index.md').write_text('# Index\n\n- [Alpha](./alpha.md)\n', encoding='utf-8')
    (v / 'alpha.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Alpha\n'
        'description: Alpha concept.\n'
        '---\n'
        'Alpha claim.[^p1]\n\n'
        '[^p1]: Smith (2025) — [Paper](https://doi.org/10.1234/paywalled) (abstract-only)\n',
        encoding='utf-8',
    )

    rep_open = podarcis.check_cmd(v, search_mode='open')
    assert rep_open['ok'] is True
    assert rep_open['errors'] == []

    rep_none = podarcis.check_cmd(v, search_mode='none')
    assert rep_none['ok'] is True
    assert rep_none['errors'] == []

    rep_acad = podarcis.check_cmd(v, search_mode='academic')
    assert rep_acad['ok'] is False
    assert [e['code'] for e in rep_acad['errors']] == ['abstract_only_citation']

    (v / 'podarcis.yaml').write_text('search_mode: academic\n', encoding='utf-8')
    proc = run_cli('check', '-w', str(v), config=tmp_path / 'missing_cfg.yaml')
    assert proc.returncode == 1
    assert 'abstract_only_citation' in proc.stdout


def test_check_images_and_assets(wiki):
    (wiki / 'assets').mkdir()
    (wiki / 'assets' / 'plot.svg').write_text('<svg/>', encoding='utf-8')
    (wiki / 'assets' / 'linked.png').write_bytes(b'png')
    (wiki / 'assets' / 'unused_root.png').write_bytes(b'png')
    (wiki / 'topic' / 'assets').mkdir(parents=True)
    (wiki / 'topic' / 'assets' / 'diagram.svg').write_text('<svg/>', encoding='utf-8')
    (wiki / 'topic' / 'assets' / 'unused_topic.png').write_bytes(b'png')

    long_alt = ' '.join(['word'] * 26)
    (wiki / 'index.md').write_text(
        '---\nokf_version: "0.3"\n---\n\n# Index\n\n- [Alpha](./alpha.md)\n- [Beta](./beta.md)\n- [Topic](./topic/index.md)\n',
        encoding='utf-8',
    )
    (wiki / 'topic' / 'index.md').write_text(
        '# Topic\n\n- [Gamma](./gamma.md)\n',
        encoding='utf-8',
    )
    (wiki / 'alpha.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Alpha\n'
        'description: Images and assets test.\n'
        '---\n\n# Alpha\n\n'
        'Alpha claim.[^s1]\n\n'
        f'![{long_alt}](./assets/plot.svg)\n\n'
        'See also [Linked asset](./assets/linked.png).\n\n'
        '![External](https://example.org/fig.png)\n\n'
        '![Inline data](data:image/png;base64,AAAA)\n\n'
        '```markdown\n'
        '![Fenced](./assets/does_not_exist.png)\n'
        '```\n\n'
        '[^s1]: [Doc](https://example.org/doc) (accessed 2026-12-07)\n',
        encoding='utf-8',
    )
    (wiki / 'topic' / 'gamma.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Gamma\n'
        'description: Topic image checks.\n'
        '---\n\n# Gamma\n\n'
        'Gamma claim.[^s1]\n\n'
        '![](./assets/diagram.svg)\n\n'
        '![Missing](./assets/missing.png)\n\n'
        '[^s1]: [Doc](https://example.org/doc) (accessed 2026-12-07)\n',
        encoding='utf-8',
    )

    rep = podarcis.check_cmd(wiki)
    assert rep['ok'] is False
    assert [(e['code'], e['page'], e['message']) for e in rep['errors']] == [
        ('broken_link', 'topic/gamma.md', 'Broken image ./assets/missing.png.'),
    ]
    warn_codes = [(w['code'], w['page']) for w in rep['warnings']]
    assert ('uncited_paragraph', 'alpha.md') not in warn_codes
    assert ('image_missing_alt', 'topic/gamma.md') in warn_codes
    assert ('orphan_asset', 'assets/unused_root.png') in warn_codes
    assert ('orphan_asset', 'topic/assets/unused_topic.png') in warn_codes
    assert ('orphan_asset', 'assets/plot.svg') not in warn_codes
    assert ('orphan_asset', 'assets/linked.png') not in warn_codes
    assert ('orphan_asset', 'topic/assets/diagram.svg') not in warn_codes

    # Fix missing image and alt text -> ok is True, only the two orphan_asset warnings remain.
    (wiki / 'topic' / 'gamma.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Gamma\n'
        'description: Topic image checks.\n'
        '---\n\n# Gamma\n\n'
        'Gamma claim.[^s1]\n\n'
        '![Topic diagram](./assets/diagram.svg)\n\n'
        '[^s1]: [Doc](https://example.org/doc) (accessed 2026-12-07)\n',
        encoding='utf-8',
    )
    rep2 = podarcis.check_cmd(wiki)
    assert rep2['ok'] is True
    assert [(w['code'], w['page']) for w in rep2['warnings'] if not w['code'].startswith('figure_')] == [
        ('orphan_asset', 'assets/unused_root.png'),
        ('orphan_asset', 'topic/assets/unused_topic.png'),
    ]


def test_check_figure_captions_and_licenses(wiki):
    (wiki / 'assets').mkdir()
    for name in ('a.svg', 'b.svg', 'c.svg', 'd.svg'):
        (wiki / 'assets' / name).write_text('<svg/>', encoding='utf-8')
    (wiki / 'alpha.md').write_text(
        '---\ntype: concept\ntitle: Alpha\ndescription: Figure checks.\n---\n\n# Alpha\n\n'
        'Alpha claim.[^s1]\n\n'
        '```mermaid\nflowchart LR\n  A --> B\n```\n\n'
        '*Figure: Cited mermaid.*[^s1]\n\n'
        '## Uncited\n\n'
        '```mermaid\nflowchart LR\n  C --> D\n```\n\n'
        '```python\nprint(1)\n```\n\n'
        '## Images\n\n'
        '![Original diagram](./assets/a.svg)\n\n'
        '*Figure: Drawn for the wiki (original).*[^s1]\n\n'
        '![Reused figure](./assets/b.svg)\n\n'
        '*Figure: Reused from a paper.*[^cc]\n\n'
        '![Unlicensed figure](./assets/c.svg)\n\n'
        '*Figure: Unknown terms.*[^s1]\n\n'
        '![Bare figure](./assets/d.svg)\n\n'
        '[^s1]: [Doc](https://example.org/doc) (accessed 2026-12-07)\n'
        '[^cc]: [Paper](https://example.org/paper) (Fig. 3, CC BY 4.0, adapted)\n',
        encoding='utf-8',
    )
    rep = podarcis.check_cmd(wiki)
    lines = (wiki / 'alpha.md').read_text(encoding='utf-8').splitlines()
    got = sorted((w['code'], lines[w['line'] - 1]) for w in rep['warnings'] if w['code'].startswith('figure_'))
    assert got == [
        ('figure_missing_license', '![Bare figure](./assets/d.svg)'),
        ('figure_missing_license', '![Unlicensed figure](./assets/c.svg)'),
        ('figure_uncited', '![Bare figure](./assets/d.svg)'),
        ('figure_uncited', '```mermaid'),
    ]


def test_check_wikipedia_style_prose_lists_and_headings(wiki):
    # 1. Default max_sections=6 excludes ## See also; 7 body sections triggers too_many_sections.
    six_secs = '\n\n'.join(f'## Sec {i}\n\nBody text {i}.[^s1]' for i in range(1, 7))
    (wiki / 'alpha.md').write_text(
        '---\ntype: concept\ntitle: Alpha\ndescription: Six sections plus See also.\n---\n\n# Alpha\n\n'
        'Lead paragraph.[^s1]\n\n'
        f'{six_secs}\n\n'
        '## See also\n\n'
        '- [Beta](./beta.md)\n'
        '- [Gamma](./gamma.md)\n'
        '- [Delta](./delta.md)\n'
        '- [Epsilon](./epsilon.md)\n'
        '- [Zeta](./zeta.md)\n'
        '- [Eta](./eta.md)\n\n'
        '[^s1]: [Doc](https://example.org/1) (accessed 2026-12-07)\n',
        encoding='utf-8',
    )
    seven_secs = '\n\n'.join(f'## Sec {i}\n\nBody text {i}.[^s1]' for i in range(1, 8))
    (wiki / 'beta.md').write_text(
        '---\ntype: concept\ntitle: Beta\ndescription: Seven sections.\n---\n\n# Beta\n\n'
        'Lead paragraph.[^s1]\n\n'
        f'{seven_secs}\n\n'
        '[^s1]: [Doc](https://example.org/2) (accessed 2026-12-07)\n',
        encoding='utf-8',
    )

    # 2. list_without_intro, prose_list_item & uncited_list; an introduced protocol list is clean.
    (wiki / 'gamma.md').write_text(
        '---\ntype: concept\ntitle: Gamma\ndescription: Bullet-heavy concept.\n---\n\n# Gamma\n\n'
        'Short lead.[Alpha](./alpha.md)\n\n'
        '## Details\n\n'
        '- First uncited bullet item with plenty of words to push the block over threshold.\n'
        '- Second uncited bullet item adding additional words to the list block.\n'
        '- Third uncited bullet item completing the twenty five word minimum requirement.\n'
        '- Fourth item.\n'
        '- Fifth item.\n'
        '- Sixth item.\n\n'
        '## Notes\n\n'
        'Two caveats apply:[^s1]\n\n'
        '- ' + ' '.join(['word'] * 41) + ' [two](./alpha.md).\n'
        '- Short item. Second short sentence.\n\n'
        '## Cited intro list\n\n'
        'Three steps follow from the specification:[^s1]\n\n'
        '- First item with enough words to exceed the twenty five word list threshold.\n'
        '- Second item continuing the enumeration from the cited introduction.\n'
        '- Third item completing the list without repeating the footnote.\n\n'
        '[^s1]: [Spec](https://example.org/spec) (accessed 2026-12-07)\n',
        encoding='utf-8',
    )
    (wiki / 'delta.md').write_text(
        '---\ntype: protocol\ntitle: Delta\ndescription: Protocol with steps.\n---\n\n# Delta\n\n'
        'Protocol lead.[Alpha](./alpha.md)\n\n'
        '## Procedure\n\n'
        'Run these steps in order:\n\n'
        '1. Step one with enough words to test cited list behavior.[^s1]\n'
        '2. Step two.\n'
        '3. Step three.\n'
        '4. Step four.\n'
        '5. Step five.\n'
        '6. Step six.\n\n'
        '[^s1]: [Runbook](https://example.org/runbook) (accessed 2026-12-07)\n',
        encoding='utf-8',
    )

    # 3. skipped_heading_level & empty_section.
    (wiki / 'epsilon.md').write_text(
        '---\ntype: concept\ntitle: Epsilon\ndescription: Heading issues.\n---\n\n# Epsilon\n\n'
        'Lead.[Alpha](./alpha.md)\n\n'
        '## Parent\n\n'
        '### Valid child\n\n'
        'Child content.\n\n'
        '## Empty middle\n\n'
        '## Skipped jump\n\n'
        '#### Too deep\n\n'
        'Text.\n\n'
        '## Trailing empty\n',
        encoding='utf-8',
    )
    (wiki / 'zeta.md').write_text(
        '---\ntype: concept\ntitle: Zeta\ndescription: Starts at H3.\n---\n\n# Zeta\n\n'
        '### Bad start\n\n'
        'Content.[Alpha](./alpha.md)\n',
        encoding='utf-8',
    )
    (wiki / 'eta.md').write_text(
        '---\ntype: concept\ntitle: Eta\ndescription: Parent with child subsection.\n---\n\n# Eta\n\n'
        'Lead.[Alpha](./alpha.md)\n\n'
        '## Parent\n\n'
        '### Child\n\n'
        'Has content here.\n',
        encoding='utf-8',
    )
    (wiki / 'index.md').write_text(
        '---\nokf_version: "0.3"\n---\n\n# Test Wiki\n\n'
        '- [Alpha](./alpha.md)\n- [Beta](./beta.md)\n- [Gamma](./gamma.md)\n'
        '- [Delta](./delta.md)\n- [Epsilon](./epsilon.md)\n- [Zeta](./zeta.md)\n'
        '- [Eta](./eta.md)\n',
        encoding='utf-8',
    )

    rep = podarcis.check_cmd(wiki)
    assert rep['ok'] is True
    by_page: dict[str, list[str]] = {}
    for w in rep['warnings']:
        by_page.setdefault(w['page'], []).append(w['code'])

    assert by_page.get('alpha.md', []) == []
    assert by_page.get('beta.md', []) == ['too_many_sections']
    assert sorted(by_page.get('gamma.md', [])) == ['list_without_intro', 'prose_list_item', 'uncited_list']
    assert by_page.get('delta.md', []) == []
    assert sorted(by_page.get('epsilon.md', [])) == [
        'empty_section',
        'empty_section',
        'skipped_heading_level',
    ]
    assert by_page.get('zeta.md', []) == ['skipped_heading_level']
    assert by_page.get('eta.md', []) == []


def test_full_text_papers_need_pdf_link_and_missing_links_error(wiki):
    (wiki / 'sub').mkdir()
    (wiki / 'alpha.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Alpha\n'
        'description: First concept.\n'
        '---\n\n# Alpha\n\n'
        'Claims[^doi] [^oa] [^arxiv] [^abs] [^gone].\n\n'
        '[^doi]: [DOI](https://doi.org/10.1/a) (p. 1, full-text)\n'
        '[^oa]: [DOI](https://doi.org/10.1/b) · [PDF](https://example.org/b.pdf) (p. 1, full-text)\n'
        '[^arxiv]: [arXiv](https://arxiv.org/abs/2501.1) (p. 1, full-text)\n'
        '[^abs]: [DOI](https://doi.org/10.1/d) (abstract-only)\n'
        '[^gone]: See [Gone](./sub/gone.md).\n',
        encoding='utf-8',
    )
    report = podarcis.check_cmd(wiki)
    codes = sorted((w['code'], w['message']) for w in report['warnings'] if w['page'] == 'alpha.md')
    assert [c for c, _ in codes] == ['paper_missing_pdf', 'preprint_citation']
    assert '[^doi]' in codes[0][1]
    assert '[^arxiv]' in codes[1][1]
    assert [e['code'] for e in report['errors']] == ['broken_link']


def _page(title: str, body: str) -> str:
    return f'---\ntype: concept\ntitle: {title}\ndescription: {title} page.\n---\n\n# {title}\n\n{body}\n'


def test_mv_page_rewrites_links_and_moves_index_entry(tmp_path):
    v = tmp_path / 'v'
    (v / 'topic').mkdir(parents=True)
    (v / 'index.md').write_text('# Wiki\n\n- [Alpha](./alpha.md)\n- [Topic](./topic/index.md)\n', encoding='utf-8')
    (v / 'alpha.md').write_text(
        _page('Alpha', 'See [Beta](./topic/beta.md#details) and `[x](./topic/beta.md)`.\n\n```\n[y](./topic/beta.md)\n```'),
        encoding='utf-8',
    )
    (v / 'topic' / 'index.md').write_text(
        '# Topic\n\n## Core\n\n- [Beta](./beta.md) — Curated.\n- [Gamma](./gamma.md)\n\n## Other\n\n- [Delta](./gamma.md#details)\n',
        encoding='utf-8',
    )
    (v / 'topic' / 'beta.md').write_text(_page('Beta', 'Back to [Alpha](../alpha.md) and [Gamma](gamma.md).\n\n## Details\n\nText.'), encoding='utf-8')
    (v / 'topic' / 'gamma.md').write_text(_page('Gamma', 'Peer [Beta](./beta.md).\n\n## Details\n\nText.'), encoding='utf-8')

    result = podarcis.mv_cmd(v, 'topic/beta.md', 'topic/deep/', section='Core')

    assert result['moved'] == 'topic/beta.md -> topic/deep/beta.md'
    alpha = (v / 'alpha.md').read_text(encoding='utf-8')
    assert '[Beta](./topic/deep/beta.md#details)' in alpha
    assert '`[x](./topic/beta.md)`' in alpha and '[y](./topic/beta.md)' in alpha
    assert '[Alpha](../../alpha.md)' in (v / 'topic' / 'deep' / 'beta.md').read_text(encoding='utf-8')
    assert '[Beta](./deep/beta.md)' in (v / 'topic' / 'gamma.md').read_text(encoding='utf-8')
    topic_index = (v / 'topic' / 'index.md').read_text(encoding='utf-8')
    assert 'Curated' not in topic_index and topic_index.endswith('- [Deep](./deep/index.md)\n')
    assert (v / 'topic' / 'deep' / 'index.md').read_text(encoding='utf-8') == (
        '# Deep\n\n## Core\n\n- [Beta](./beta.md) — Curated.\n'
    )
    assert podarcis.check_cmd(v)['ok']


def test_mv_folder_into_section_and_generated_entry(tmp_path):
    v = tmp_path / 'v'
    (v / 'topic').mkdir(parents=True)
    (v / 'areas').mkdir()
    (v / 'index.md').write_text('# Wiki\n\n- [Areas](./areas/index.md)\n', encoding='utf-8')
    (v / 'areas' / 'index.md').write_text('# Areas\n\n## Hardware\n\n- [Cpu](./cpu.md)\n\n## Software\n\n- [Os](./os.md)\n', encoding='utf-8')
    (v / 'areas' / 'cpu.md').write_text(_page('Cpu', 'See [Beta](../topic/beta.md).'), encoding='utf-8')
    (v / 'areas' / 'os.md').write_text(_page('Os', 'OS.'), encoding='utf-8')
    (v / 'topic' / 'index.md').write_text('# Topic stuff\n\n- [Beta](./beta.md)\n', encoding='utf-8')
    (v / 'topic' / 'beta.md').write_text(_page('Beta', 'Up to [Cpu](../areas/cpu.md).'), encoding='utf-8')

    podarcis.mv_cmd(v, 'topic', 'areas/topic', section='Hardware')

    assert (v / 'areas' / 'index.md').read_text(encoding='utf-8') == (
        '# Areas\n\n## Hardware\n\n- [Cpu](./cpu.md)\n- [Topic stuff](./topic/index.md)\n\n## Software\n\n- [Os](./os.md)\n'
    )
    assert '[Beta](./topic/beta.md)' in (v / 'areas' / 'cpu.md').read_text(encoding='utf-8')
    assert '[Cpu](../cpu.md)' in (v / 'areas' / 'topic' / 'beta.md').read_text(encoding='utf-8')

    podarcis.mv_cmd(v, 'areas/os.md', 'os.md')
    assert (v / 'index.md').read_text(encoding='utf-8').endswith('- [Os](./os.md)\n')
    assert '[Os]' not in (v / 'areas' / 'index.md').read_text(encoding='utf-8')
    assert podarcis.check_cmd(v)['ok']


def test_mv_refuses_unsafe_moves(wiki, tmp_path):
    (wiki / 'sub').mkdir()
    with pytest.raises(FileExistsError):
        podarcis.mv_cmd(wiki, 'alpha.md', 'beta.md')
    with pytest.raises(ValueError):
        podarcis.mv_cmd(wiki, 'index.md', 'sub/index.md')
    with pytest.raises(ValueError):
        podarcis.mv_cmd(wiki, 'sub', 'sub/inner')
    with pytest.raises(FileNotFoundError):
        podarcis.mv_cmd(wiki, 'missing.md', 'x.md')
    register('ro', wiki, read_only=True)
    proc = run_cli('mv', '-w', 'ro', 'alpha.md', 'gamma.md')
    assert proc.returncode == 1 and 'read-only' in proc.stderr
    assert (wiki / 'alpha.md').exists()


def test_mv_batch_rewrites_cross_links_and_emptied_folders(tmp_path, monkeypatch):
    v = tmp_path / 'v'
    v.mkdir()
    (v / 'podarcis.yaml').write_text('{}\n', encoding='utf-8')
    (v / 'index.md').write_text('# Wiki\n\n- [Gamma](./gamma.md)\n- [Topic](./topic/index.md)\n', encoding='utf-8')
    (v / 'topic').mkdir()
    (v / 'topic/index.md').write_text('# Topic\n\n- [Alpha](./alpha.md) — First\n- [Beta](./beta.md) — Second\n', encoding='utf-8')
    (v / 'topic/alpha.md').write_text('---\ntype: concept\ntitle: Alpha\ndescription: First.\n---\n\n# Alpha\n\nSee [Beta](./beta.md) and [Gamma](../gamma.md).\n', encoding='utf-8')
    (v / 'topic/beta.md').write_text('---\ntype: concept\ntitle: Beta\ndescription: Second.\n---\n\n# Beta\n\nSee [Alpha](./alpha.md).\n', encoding='utf-8')
    (v / 'gamma.md').write_text('---\ntype: concept\ntitle: Gamma\ndescription: Third.\n---\n\n# Gamma\n\nSee [Alpha](./topic/alpha.md) and [Beta](./topic/beta.md).\n', encoding='utf-8')

    cfg = tmp_path / 'cfg.yaml'
    register('v', v)

    # Run inside wiki without [wiki] arg (3 positional args: a b dst/)
    monkeypatch.chdir(v)
    proc = run_cli('mv', 'topic/alpha.md', 'topic/beta.md', 'sub/', '--section', 'Core', '--json', config=cfg)
    assert proc.returncode == 0, proc.stderr
    res = json.loads(proc.stdout)
    assert res['moved'] == ['topic/alpha.md -> sub/alpha.md', 'topic/beta.md -> sub/beta.md']
    assert res['emptied_folders'] == ['topic']
    assert '[Beta](./beta.md)' in (v / 'sub/alpha.md').read_text(encoding='utf-8')
    assert '[Gamma](../gamma.md)' in (v / 'sub/alpha.md').read_text(encoding='utf-8')
    assert '[Alpha](./alpha.md)' in (v / 'sub/beta.md').read_text(encoding='utf-8')
    assert '[Alpha](./sub/alpha.md)' in (v / 'gamma.md').read_text(encoding='utf-8')
    assert '[Beta](./sub/beta.md)' in (v / 'gamma.md').read_text(encoding='utf-8')
    assert '## Core\n\n- [Alpha](./alpha.md) — First\n- [Beta](./beta.md) — Second' in (v / 'sub/index.md').read_text(encoding='utf-8')
    assert podarcis.check_cmd(v)['ok']

    # Cross-folder batch move with explicit [wiki] arg
    (v / 'extra.md').write_text('---\ntype: concept\ntitle: Extra\ndescription: Fourth.\n---\n\n# Extra\n\nText.\n', encoding='utf-8')
    (v / 'index.md').write_text('# Wiki\n\n- [Gamma](./gamma.md)\n- [Extra](./extra.md) — Fourth\n- [Topic](./topic/index.md)\n- [Sub](./sub/index.md)\n', encoding='utf-8')
    proc2 = run_cli('mv', '--wiki', 'v', 'sub/alpha.md', 'extra.md', 'dest/', config=cfg)
    assert proc2.returncode == 0, proc2.stderr
    assert 'moved: sub/alpha.md -> dest/alpha.md' in proc2.stdout
    assert 'moved: extra.md -> dest/extra.md' in proc2.stdout
    assert (v / 'dest/alpha.md').is_file() and (v / 'dest/extra.md').is_file()
    assert podarcis.check_cmd(v)['ok']

    # Error on non-directory target leaves disk untouched
    with pytest.raises(ValueError, match='destination folder'):
        podarcis.mv_cmd(v, ['dest/alpha.md', 'dest/extra.md'], 'not_a_dir.md')
    assert (v / 'dest/alpha.md').is_file() and (v / 'dest/extra.md').is_file()


def test_check_followup_citation_and_no_paragraph_length_rule(tmp_path):
    v = tmp_path / 'v'
    v.mkdir()
    (v / 'index.md').write_text('# Wiki\n\n- [Alpha](./alpha.md)\n', encoding='utf-8')
    long_para = ' '.join(['word'] * 141)
    followup_para = ' '.join(['detail'] * 30)
    third_para = ' '.join(['extra'] * 30)
    next_sec_para = ' '.join(['other'] * 30)
    (v / 'alpha.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Alpha\n'
        'description: Readability and follow-up citation checks.\n'
        '---\n\n# Alpha\n\n'
        '# Alpha\n\n'
        f'{long_para}[^s1]\n\n'
        f'{followup_para}\n\n'
        f'{third_para}\n\n'
        '## Next\n\n'
        f'{next_sec_para}\n\n'
        '[^s1]: [Doc](https://example.org/doc) (accessed 2026-12-09)\n',
        encoding='utf-8',
    )

    rep = podarcis.check_cmd(v)
    assert rep['ok'] is True
    uncited_lines = [w['line'] for w in rep['warnings'] if w['code'] == 'uncited_paragraph']
    assert not [w for w in rep['warnings'] if w['code'] == 'long_paragraph']  # paragraph length is not linted
    # Paragraph 2 (line 13) is exempted as an immediate follow-up to cited paragraph 1;
    # paragraph 3 (line 15) and the opening paragraph under ## Next (line 19) are flagged.
    assert uncited_lines == [15, 19]


def test_check_parametric_prose_limits_and_ignore_warnings(tmp_path):
    v = tmp_path / 'v'
    v.mkdir()
    (v / 'index.md').write_text('# Wiki\n\n- [Alpha](./alpha.md)\n', encoding='utf-8')
    para_50 = ' '.join(['word'] * 50)
    bullet_45 = ' '.join(['item'] * 45)
    uncited_30 = ' '.join(['extra'] * 30)
    (v / 'alpha.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Alpha\n'
        'description: Parametric limits and ignore_warnings test.\n'
        '---\n\n# Alpha\n\n'
        '# Alpha\n\n'
        f'{para_50}[^s1]\n\n'
        f'{uncited_30}\n\n'
        f'{uncited_30}\n\n'
        'List lead-in:\n\n'
        f'- {bullet_45}[^s1]\n\n'
        'Broken [missing](./missing.md).\n\n'
        '[^s1]: [Doc](https://example.org/doc) (accessed 2026-12-09)\n',
        encoding='utf-8',
    )

    # Lowering the list-item threshold in podarcis.yaml triggers prose_list_item.
    (v / 'podarcis.yaml').write_text('max_list_item_words: 30\n', encoding='utf-8')
    proc_low = run_cli('check', '-w', str(v), '--json')
    assert proc_low.returncode == 1  # broken_link error
    low_codes = {w['code'] for w in json.loads(proc_low.stdout)['warnings']}
    assert {'prose_list_item', 'uncited_paragraph'}.issubset(low_codes)

    # Raising it clears word-count-only prose_list_item.
    (v / 'podarcis.yaml').write_text('max_list_item_words: 60\n', encoding='utf-8')
    proc_high = run_cli('check', '-w', str(v), '--json')
    high_codes = {w['code'] for w in json.loads(proc_high.stdout)['warnings']}
    assert 'prose_list_item' not in high_codes
    assert 'uncited_paragraph' in high_codes

    # Per-wiki podarcis.yaml can raise limits and ignore selected warnings without hiding errors.
    (v / 'podarcis.yaml').write_text(
        'max_list_item_words: 60\n'
        'ignore_warnings:\n'
        '  - uncited_paragraph\n',
        encoding='utf-8',
    )
    proc_cfg = run_cli('check', '-w', str(v), '--json')
    assert proc_cfg.returncode == 1
    rep_cfg = json.loads(proc_cfg.stdout)
    assert [e['code'] for e in rep_cfg['errors']] == ['broken_link']
    cfg_codes = {w['code'] for w in rep_cfg['warnings']}
    assert 'uncited_paragraph' not in cfg_codes
    assert 'prose_list_item' not in cfg_codes

    # error_on_warnings promotes selected warnings to errors (exit code 1).
    (v / 'alpha.md').write_text((v / 'alpha.md').read_text(encoding='utf-8').replace('Broken [missing](./missing.md).\n\n', ''), encoding='utf-8')
    assert run_cli('check', '-w', str(v), '--json').returncode == 0
    (v / 'podarcis.yaml').write_text('error_on_warnings:\n  - uncited_paragraph\n', encoding='utf-8')
    proc_err = run_cli('check', '-w', str(v), '--json')
    assert proc_err.returncode == 1
    rep_err = json.loads(proc_err.stdout)
    assert {e['code'] for e in rep_err['errors']} == {'uncited_paragraph'}
    assert 'uncited_paragraph' not in {w['code'] for w in rep_err['warnings']}

    # Invalid ignore_warnings (non-list) raises ValueError.
    (v / 'podarcis.yaml').write_text('ignore_warnings: uncited_paragraph\n', encoding='utf-8')
    with pytest.raises(ValueError, match='ignore_warnings'):
        podarcis.load_config(v / 'nonexistent_config.yaml', v)


def test_check_warns_on_inline_external_link(tmp_path):
    v = tmp_path / 'wiki'
    v.mkdir()
    (v / 'index.md').write_text('# Index\n\n- [Alpha](./alpha.md) — test\n', encoding='utf-8')
    (v / 'alpha.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Alpha\n'
        'description: Alpha concept.\n'
        '---\n\n# Alpha\n\n'
        'See [Example](https://example.com) and footnote.[^src]\n\n'
        '[^src]: Example — [Site](https://example.com) (accessed 2026-12-10)\n',
        encoding='utf-8',
    )
    proc = run_cli('check', '-w', str(v), '--json')
    assert proc.returncode == 0
    rep = json.loads(proc.stdout)
    inline_warns = [w for w in rep['warnings'] if w['code'] == 'inline_external_link']
    assert len(inline_warns) == 1
    assert inline_warns[0]['page'] == 'alpha.md'
    assert inline_warns[0]['line'] == 9


def test_check_title_h1(wiki):
    (wiki / 'alpha.md').write_text(
        '---\ntype: concept\ntitle: Alpha\ndescription: Missing H1.\n---\n\nAlpha body.[^s1]\n\n'
        '[^s1]: Smith (2024) — [DOI](https://doi.org/10.1234/alpha) · [PDF](https://arxiv.org/pdf/2401.00001) (p. 2, full-text)\n',
        encoding='utf-8',
    )
    (wiki / 'beta.md').write_text(
        '---\ntype: concept\ntitle: Beta\ndescription: Wrong and extra H1.\n---\n\n# Other\n\nBeta builds on [Alpha](./alpha.md).\n\n# Again\n\n'
        '```\n# not a heading\n```\n',
        encoding='utf-8',
    )
    rep = podarcis.check_cmd(wiki)
    msgs = {(w['page'], w['message']) for w in rep['warnings'] if w['code'] == 'title_h1'}
    assert msgs == {
        ('alpha.md', 'Page must open with "# Alpha" right after the frontmatter.'),
        ('beta.md', 'H1 "Other" does not match frontmatter title "Beta".'),
        ('beta.md', 'Page has 2 H1 headings; keep only the title H1.'),
    }
    rep = podarcis.check_cmd(wiki, ignore_warnings=['title_h1'])
    assert not [w for w in rep['warnings'] if w['code'] == 'title_h1']


def test_check_page_frontmatter_ignores_or_promotes_warnings(tmp_path):
    v = tmp_path / 'wiki'
    v.mkdir()
    (v / 'index.md').write_text('# Index\n\n- [A](./a.md)\n- [B](./b.md)\n- [C](./c.md)\n', encoding='utf-8')
    for name, extra in (('a', 'ignore_warnings: [title_h1]\n'),
                        ('b', 'error_on_warnings: [title_h1]\n'),
                        ('c', 'ignore_warnings: title_h1\n')):
        (v / f'{name}.md').write_text(
            f'---\ntype: concept\ntitle: {name.upper()}\ndescription: Page {name}.\n{extra}---\n\nNo title heading here.\n',
            encoding='utf-8',
        )
    proc = run_cli('check', '-w', str(v), '--json')
    rep = json.loads(proc.stdout)
    title_warn_pages = {w['page'] for w in rep['warnings'] if w['code'] == 'title_h1'}
    error_pairs = {(e['page'], e['code']) for e in rep['errors']}
    assert proc.returncode == 1
    assert title_warn_pages == {'c.md'}  # a.md silenced, b.md promoted, c.md's bad value has no effect
    assert ('b.md', 'title_h1') in error_pairs
    assert ('c.md', 'frontmatter_invalid') in error_pairs


def test_types_allowlist_and_duplicate_title(wiki):
    (wiki / 'podarcis.yaml').write_text('types: [concept, protocol]\n', encoding='utf-8')
    beta = wiki / 'beta.md'
    beta.write_text(beta.read_text(encoding='utf-8').replace('type: concept', 'type: Concept'), encoding='utf-8')
    (wiki / 'gamma.md').write_text(
        '---\ntype: protocol\ntitle: alpha\ndescription: Duplicate.\n---\n\n# alpha\n\nSee [Alpha](./alpha.md).\n',
        encoding='utf-8',
    )
    report = json.loads(run_cli('check', '-w', str(wiki), '--json').stdout)
    unknown = [w['page'] for w in report['warnings'] if w['code'] == 'unknown_type']
    dupes = sorted(w['page'] for w in report['warnings'] if w['code'] == 'duplicate_title')
    assert unknown == ['beta.md']
    assert dupes == ['alpha.md', 'gamma.md']

    status = json.loads(run_cli('open', '-w', str(wiki), '--json').stdout)
    assert status['policy']['types'] == ['concept', 'protocol']


def test_check_changed_scopes_warnings_not_errors(wiki):
    subprocess.run(['git', 'init', '-q', str(wiki)], check=True)
    subprocess.run(['git', '-C', str(wiki), 'add', '.'], check=True)
    subprocess.run(['git', '-C', str(wiki), '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'init'], check=True)

    clean = json.loads(run_cli('check', '-w', str(wiki), '--changed', '--json').stdout)
    assert clean['warnings'] == []
    assert 'next:' not in run_cli('check', '-w', str(wiki), '--changed').stdout  # nothing changed, nothing to follow up

    # Break a link in an unchanged page by deleting beta.md, and add an untracked page with warnings.
    (wiki / 'beta.md').unlink()
    (wiki / 'gamma.md').write_text('---\ntype: concept\ntitle: Gamma\n---\n\n# Gamma\n\nUncited claim.\n', encoding='utf-8')
    report = json.loads(run_cli('check', '-w', str(wiki), '--changed', '--json').stdout)
    assert {e['page'] for e in report['errors']} >= {'alpha.md'}
    assert report['warnings'] and {w['page'] for w in report['warnings']} <= {'gamma.md', 'beta.md'}
    # Paths narrow --changed instead of adding to it: an unchanged page shows no warnings, a changed one only its own.
    assert json.loads(run_cli('check', '-w', str(wiki), '--changed', 'alpha.md', '--json').stdout)['warnings'] == []
    scoped = json.loads(run_cli('check', '-w', str(wiki), '--changed', 'gamma.md', '--json').stdout)['warnings']
    assert scoped and {w['page'] for w in scoped} == {'gamma.md'}

    # Follow-ups name the next step: errors first, then warnings in your passages and review.
    out = run_cli('check', '-w', str(wiki), '--changed').stdout
    assert 'next: fix every error above' in out and 'run:' not in out
    assert 'next:' not in run_cli('check', '-w', str(wiki), '--changed', '--summary').stdout
    (wiki / 'index.md').write_text('# Test Wiki\n\n- [Alpha](./alpha.md)\n- [Gamma](./gamma.md)\n', encoding='utf-8')
    (wiki / 'alpha.md').write_text((wiki / 'alpha.md').read_text(encoding='utf-8').replace('./beta.md#overview', './gamma.md'), encoding='utf-8')
    out = run_cli('check', '-w', str(wiki), '--changed', 'gamma.md').stdout
    assert 'next: fix every error' not in out and 'next: fix the warnings in passages you wrote' in out
    assert 'NOT DONE: run review before you report back' in out
    assert out.rstrip().endswith(f'review -w "{wiki}" "gamma.md"')
    assert 'passages you wrote' not in run_cli('check', '-w', str(wiki), 'gamma.md').stdout  # gardening fixes every warning


def test_resolve_wiki_needs_registry_or_marker(tmp_path, monkeypatch):
    docs = tmp_path / 'docs'
    docs.mkdir()
    (docs / 'index.md').write_text('# Docs\n', encoding='utf-8')
    monkeypatch.chdir(docs)
    with pytest.raises(ValueError, match='No wiki is registered: set one up first with .* wiki add <name> <path>'):
        podarcis.resolve_wiki(None)
    a, b = register('a', tmp_path / 'a'), register('b', tmp_path / 'b', 'Bees')
    with pytest.raises(ValueError, match=r'Registered wikis: a, b \(Bees\)\. Pick the one whose topics fit the task'):
        podarcis.resolve_wiki(None)
    a.unlink()
    b.unlink()
    (docs / 'podarcis.yaml').write_text('# Podarcis wiki\n', encoding='utf-8')
    assert podarcis.resolve_wiki(None) == docs.resolve()


def test_wiki_add_writes_a_skill_from_topics_and_links_it(tmp_path, wiki):
    (Path.home() / '.claude').mkdir(parents=True)
    (wiki / 'podarcis.yaml').write_text('# Team policy\nsearch_mode: academic\n', encoding='utf-8')
    podarcis.wiki_add_cmd('demo-notes', wiki, 'alpha, beta.')
    # The topics go to podarcis.yaml, shared with everyone who clones the wiki; its comments and keys stay
    assert (wiki / 'podarcis.yaml').read_text(encoding='utf-8') == '# Team policy\nsearch_mode: academic\ntopics: alpha, beta.\n'
    stub_dir = Path.home() / '.agents' / 'skills' / 'wiki-demo-notes'
    fm, _, _ = podarcis.read_front_matter(stub_dir / 'SKILL.md')
    assert fm == {
        'name': 'wiki-demo-notes',
        'description': podarcis.WIKI_DESCRIPTION.format(topics='alpha, beta'),
        'metadata': {'podarcis-path': str(wiki.resolve())},
    }
    assert fm['description'].startswith('Cited knowledge base on alpha, beta. Load it whenever a task involves')
    body = (stub_dir / 'SKILL.md').read_text(encoding='utf-8')
    assert f'Read `{SCRIPT.parent.parent / "SKILL.md"}`' in body
    assert f'uv run "{SCRIPT}" open -w "{wiki.resolve()}"' in body
    link = Path.home() / '.claude' / 'skills' / 'wiki-demo-notes'
    assert link.is_symlink() and link.resolve() == stub_dir.resolve()
    assert [w['stale'] for w in podarcis.wiki_list_cmd()] == [False]

    # A broken link (or an older description template) is stale; `wiki set <name>` alone refreshes it
    link.unlink()
    link.symlink_to(tmp_path / 'gone')
    assert podarcis.wiki_list_cmd()[0]['stale'] is True
    assert f'next: refresh the demo-notes skill: uv run "{SCRIPT}" wiki set demo-notes' in run_cli('wiki', 'list').stdout
    podarcis.wiki_set_cmd('demo-notes')
    assert link.resolve() == stub_dir.resolve() and podarcis.wiki_list_cmd()[0]['stale'] is False

    # When a pull changes the topics, `open` rewrites the skill
    (wiki / 'podarcis.yaml').write_text('topics:\n  - gamma\n  - delta\n', encoding='utf-8')
    podarcis.open_cmd(wiki.resolve(), tmp_path / 'config.yaml', sync=False)
    assert podarcis.read_front_matter(stub_dir / 'SKILL.md')[0]['description'] == podarcis.WIKI_DESCRIPTION.format(topics='gamma, delta')
    podarcis.wiki_set_cmd('demo-notes', topics='epsilon')  # replaces the whole block
    assert (wiki / 'podarcis.yaml').read_text(encoding='utf-8') == 'topics: epsilon\n'

    # A read-only wiki takes its topics only from its own podarcis.yaml
    ro = tmp_path / 'ro'
    ro.mkdir()
    (ro / 'index.md').write_text('# RO\n', encoding='utf-8')
    with pytest.raises(ValueError, match='drop --topics'):
        podarcis.wiki_add_cmd('ro', ro, 'Mine', read_only=True)
    with pytest.raises(ValueError, match='declares no topics in its podarcis.yaml; a read-only wiki cannot get them here'):
        podarcis.wiki_add_cmd('ro', ro, read_only=True)

    # A wiki whose podarcis.yaml has topics needs no --topics
    shared = tmp_path / 'shared'
    shared.mkdir()
    (shared / 'podarcis.yaml').write_text('topics: shared topics\n', encoding='utf-8')
    assert podarcis.wiki_add_cmd('shared', shared)['podarcis_yaml_changed'] is False
    assert podarcis.resolve_wiki('shared') == shared.resolve()

    # Topics are required otherwise, and names must already be valid skill names: never silently rewritten
    assert 'Give the topics' in run_cli('wiki', 'add', 'x', str(tmp_path / 'x')).stderr
    with pytest.raises(ValueError, match='Topics cannot be empty'):
        podarcis.wiki_add_cmd('x', tmp_path / 'x', '  ')
    with pytest.raises(ValueError, match='Give the topics'):
        podarcis.wiki_add_cmd('x', tmp_path / 'x')
    for bad in ('Demo Notes', 'robotics_wiki', '-x', 'a--b'):
        with pytest.raises(ValueError, match='Invalid wiki name'):
            podarcis.wiki_add_cmd(bad, tmp_path / 'x', 'Topics')
    assert not (tmp_path / 'x').exists()  # refused before anything is created

    # A wiki is added once: changes go through set and rename
    with pytest.raises(ValueError, match="'demo-notes' is already registered .*; change it with `wiki set demo-notes`"):
        podarcis.wiki_add_cmd('demo-notes', wiki, 'Other')
    with pytest.raises(ValueError, match="already registered as 'demo-notes'; rename it with `wiki rename demo-notes x`"):
        podarcis.wiki_add_cmd('x', wiki, 'Topics')

    # A skill of the same name that is not a wiki stub is never overwritten
    other = Path.home() / '.agents' / 'skills' / 'wiki-other'
    other.mkdir()
    (other / 'SKILL.md').write_text('---\nname: wiki-other\ndescription: Mine.\n---\n', encoding='utf-8')
    with pytest.raises(ValueError, match='is not a Podarcis wiki'):
        podarcis.wiki_add_cmd('other', tmp_path / 'other', 'Topics')


def test_wiki_set_rename_remove(tmp_path, wiki):
    (Path.home() / '.claude').mkdir(parents=True)
    skills = Path.home() / '.agents' / 'skills'
    links = Path.home() / '.claude' / 'skills'
    podarcis.wiki_add_cmd('notes', wiki, 'alpha and beta')
    front = lambda name: podarcis.read_front_matter(skills / f'wiki-{name}' / 'SKILL.md')[0]

    # set changes only what it is given; topics live in podarcis.yaml, which a read-only wiki never changes
    podarcis.wiki_set_cmd('notes', topics='gamma')
    assert podarcis._wiki_topics(wiki) == 'gamma'
    assert front('notes')['description'] == podarcis.WIKI_DESCRIPTION.format(topics='gamma')
    podarcis.wiki_set_cmd('notes', read_only=True)
    assert front('notes')['metadata']['podarcis-read-only'] == 'true'
    with pytest.raises(ValueError, match="'notes' is read-only: its topics come from its podarcis.yaml"):
        podarcis.wiki_set_cmd('notes', topics='delta')
    moved = tmp_path / 'moved'
    wiki.rename(moved)
    podarcis.wiki_set_cmd('notes', path=moved)
    assert podarcis.resolve_wiki('notes') == moved.resolve()
    with pytest.raises(FileNotFoundError):
        podarcis.wiki_set_cmd('notes', path=tmp_path / 'typo')
    with pytest.raises(ValueError, match="No wiki named 'nope'; registered: notes"):
        podarcis.wiki_set_cmd('nope', topics='x')
    assert run_cli('wiki', 'set', 'notes', '--no-read-only').stdout == f'updated: notes -> {moved.resolve()}\n'

    # rename carries everything over and removes the old skill and link
    out = run_cli('wiki', 'rename', 'notes', 'research').stdout
    assert out == 'renamed: notes -> research (use -w research from now on)\n'
    assert not (skills / 'wiki-notes').exists() and not links.joinpath('wiki-notes').is_symlink()
    assert front('research')['metadata'] == {'podarcis-path': str(moved.resolve())}
    assert front('research')['description'] == podarcis.WIKI_DESCRIPTION.format(topics='gamma')
    assert links.joinpath('wiki-research').resolve() == (skills / 'wiki-research').resolve()
    with pytest.raises(ValueError, match='Invalid wiki name'):
        podarcis.wiki_rename_cmd('research', 'Bad Name')

    # remove unregisters but never touches the wiki's files
    assert run_cli('wiki', 'remove', 'research').returncode == 0
    assert podarcis.wiki_list_cmd() == [] and not links.joinpath('wiki-research').is_symlink()
    assert (moved / 'index.md').is_file()

def test_check_warns_on_unpinned_code_url(wiki):
    (wiki / 'alpha.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Alpha\n'
        'description: Code URL pinning check.\n'
        '---\n\n'
        '# Alpha\n\n'
        'Kernels run on main,[^gl_branch] develop,[^gl_raw] GitHub main,[^gh_branch] and tag.[^gh_tag] '
        'Pinned ones use short SHA,[^gl_sha] full SHA,[^gh_sha] repo root,[^root] and issue.[^issue]\n\n'
        '[^gl_branch]: Kernel — [GitLab](https://git.example.com/group/sub/repo/-/blob/main/src/kernel.c#L10) (accessed 2026-12-14)\n'
        '[^gl_raw]: Raw — [GitLab](https://gitlab.com/org/repo/-/raw/develop/data.csv) (accessed 2026-12-14)\n'
        '[^gh_branch]: Doc — [GitHub](https://github.com/owner/repo/blob/main/README.md) (accessed 2026-12-14)\n'
        '[^gh_tag]: Tree — [GitHub](https://github.com/owner/repo/tree/v1.2.3/src) (accessed 2026-12-14)\n'
        '[^gl_sha]: Kernel — [GitLab](https://git.example.com/group/repo/-/blob/a1b2c3d/src/kernel.c) (commit `a1b2c3d`)\n'
        '[^gh_sha]: Doc — [GitHub](https://github.com/owner/repo/blob/0123456789abcdef0123456789abcdef01234567/README.md) (commit `0123456`)\n'
        '[^root]: Repo — [GitLab](https://git.example.com/group/repo) (accessed 2026-12-14)\n'
        '[^issue]: Issue — [GitHub](https://github.com/owner/repo/issues/12) (accessed 2026-12-14)\n',
        encoding='utf-8',
    )
    proc = run_cli('check', '-w', str(wiki), '--json')
    assert proc.returncode == 0
    rep = json.loads(proc.stdout)
    unpinned = [w for w in rep['warnings'] if w['code'] == 'unpinned_code_url']
    assert len(unpinned) == 4
    msgs = '\n'.join(w['message'] for w in unpinned)
    for fid in ('gl_branch', 'gl_raw', 'gh_branch', 'gh_tag'):
        assert f'[^{fid}]' in msgs
    for fid in ('gl_sha', 'gh_sha', 'root', 'issue'):
        assert f'[^{fid}]' not in msgs


def test_update_check_detects_newer_release_and_caches(tmp_path, wiki, monkeypatch, capsys):
    monkeypatch.delenv('PODARCIS_NO_UPDATE_CHECK', raising=False)
    cfg = tmp_path / 'cfg' / 'config.yaml'
    calls = 0

    def fake_fetch(timeout=1.5):
        nonlocal calls
        calls += 1
        return '99.0.0'

    monkeypatch.setattr(podarcis, '_fetch_latest_version', fake_fetch)

    skill_snapshot = tmp_path / 'snapshot_skill'
    skill_snapshot.mkdir()
    res = podarcis._check_for_update(cfg, skill_dir=skill_snapshot, now=1000.0)
    assert res == {'current': podarcis.VERSION, 'latest': '99.0.0', 'command': 'npx skills update'}
    assert calls == 1

    # Offered once per release: a fresh cache (<24h) neither hits the network nor offers 99.0.0 again
    assert podarcis._check_for_update(cfg, skill_dir=skill_snapshot, now=1000.0 + 3600) is None
    assert calls == 1

    # A newer release is offered again; a git-cloned skill dir suggests git pull, and open prints it once
    monkeypatch.setattr(podarcis, '_fetch_latest_version', lambda timeout=1.5: '99.1.0')
    skill_git = tmp_path / 'git_skill'
    (skill_git / '.git').mkdir(parents=True)
    res_git = podarcis._check_for_update(cfg, skill_dir=skill_git, now=1000.0 + 2 * 86400)
    assert res_git == {'current': podarcis.VERSION, 'latest': '99.1.0', 'command': f'git -C {skill_git} pull'}
    (cfg.parent / 'update_check.json').write_text(json.dumps({'checked_at': 0, 'seen': podarcis.VERSION}))
    monkeypatch.setenv('PODARCIS_CONFIG', str(cfg))
    monkeypatch.setattr(sys, 'argv', ['podarcis.py', 'open', '-w', str(wiki)])
    podarcis.main()
    out = capsys.readouterr().out
    assert f'update: {podarcis.VERSION} → 99.1.0 available (run:' in out
    assert 'after answering, mention it in one line and offer to run it; never run it unasked' in out
    podarcis.main()
    assert 'update:' not in capsys.readouterr().out


def test_open_footer_marks_first_open_after_an_update(tmp_path, wiki, monkeypatch):
    monkeypatch.delenv('PODARCIS_NO_UPDATE_CHECK', raising=False)
    monkeypatch.setattr(podarcis, '_fetch_latest_version', lambda timeout=1.5: None)
    cfg = tmp_path / 'cfg' / 'config.yaml'
    # First install: nothing to announce, but the running version is recorded
    assert podarcis.open_cmd(wiki, cfg)['update'] is None
    state = cfg.parent / 'update_check.json'
    assert json.loads(state.read_text())['seen'] == podarcis.VERSION
    # After an update, the first open says so in the footer, with a link to the release notes; later opens do not
    state.write_text(json.dumps({**json.loads(state.read_text()), 'seen': '0.0.1'}))
    st = podarcis.open_cmd(wiki, cfg)
    assert st['update'] == {'updated_from': '0.0.1'}
    notes = 'https://github.com/XicuM/podarcis/commits/main'
    assert f'**Podarcis {podarcis.VERSION}** (updated from 0.0.1, [what\'s new]({notes})) | ' in st['footer']
    assert '(updated from' not in podarcis.open_cmd(wiki, cfg)['footer']


def test_update_check_finds_version_in_this_script():
    # The update check reads only the first 2 KiB of this file on main: a VERSION it cannot find there offers no update, silently.
    head = SCRIPT.read_bytes()[:2048].decode('utf-8', errors='replace')
    assert podarcis.VERSION_LINE_RE.search(head).group(1) == podarcis.VERSION


def test_update_check_same_version_network_error_and_opt_out(tmp_path, wiki, monkeypatch, capsys):
    monkeypatch.delenv('PODARCIS_NO_UPDATE_CHECK', raising=False)
    cfg = tmp_path / 'cfg' / 'config.yaml'
    cfg.parent.mkdir(parents=True)

    # Same version -> no update
    with monkeypatch.context() as m:
        m.setattr(podarcis, '_fetch_latest_version', lambda timeout=1.5: podarcis.VERSION)
        assert podarcis._check_for_update(cfg, now=1000.0) is None
        m.setattr(sys, 'argv', ['podarcis.py', 'open', '-w', str(wiki)])
        podarcis.main()
        assert 'update:' not in capsys.readouterr().out

    # The latest version is the VERSION line at the top of the script on main
    class Head:
        def __init__(self, body): self.body = body
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self, n): return self.body[:n]

    with monkeypatch.context() as m:
        m.setattr(podarcis.urllib.request, 'urlopen', lambda req, timeout: Head(b"import re\n\nVERSION = '1.2.3'\nX = 1\n"))
        assert podarcis._fetch_latest_version() == '1.2.3'
        m.setattr(podarcis.urllib.request, 'urlopen', lambda req, timeout: Head(b'<html>not found</html>'))
        assert podarcis._fetch_latest_version() is None

    # Network error in _fetch_latest_version via urllib -> returns None cleanly, status exits 0
    def fail(req, timeout):
        raise podarcis.urllib.error.URLError('network blocked')

    monkeypatch.setattr(podarcis.urllib.request, 'urlopen', fail)
    assert podarcis._fetch_latest_version() is None

    # Opt-out via env var and check_updates: false
    called = False

    def spy_fetch(timeout=1.5):
        nonlocal called
        called = True
        return '99.0.0'

    monkeypatch.setattr(podarcis, '_fetch_latest_version', spy_fetch)
    monkeypatch.setenv('PODARCIS_NO_UPDATE_CHECK', '1')
    assert podarcis._check_for_update(cfg, now=200000.0) is None
    assert called is False

    monkeypatch.delenv('PODARCIS_NO_UPDATE_CHECK', raising=False)
    cfg.write_text('check_updates: false\n', encoding='utf-8')
    assert podarcis.open_cmd(wiki, cfg)['update'] is None
    assert called is False

    # Refused in per-wiki podarcis.yaml
    (wiki / 'podarcis.yaml').write_text('check_updates: false\n', encoding='utf-8')
    with pytest.raises(ValueError, match='check_updates must not be in'):
        podarcis.load_config(cfg, wiki)


def test_source_cache_mb_is_user_config_only(tmp_path, wiki):
    cfg = tmp_path / 'user.yaml'
    cfg.write_text('source_cache_mb: 100\n', encoding='utf-8')
    assert podarcis.load_config(cfg, wiki)['source_cache_mb'] == 100
    (wiki / 'podarcis.yaml').write_text('source_cache_mb: 10\n', encoding='utf-8')
    with pytest.raises(ValueError, match='source_cache_mb must not be in'):
        podarcis.load_config(cfg, wiki)
    (wiki / 'podarcis.yaml').unlink()
    cfg.write_text('source_cache_mb: lots\n', encoding='utf-8')
    with pytest.raises(ValueError, match='whole number of megabytes'):
        podarcis.load_config(cfg, wiki)


def test_check_warns_about_files_in_the_wiki(wiki):
    (wiki / 'papers').mkdir()
    (wiki / 'papers' / 'Paper.PDF').write_bytes(b'%PDF-1.4\n')
    (wiki / 'deck.pptx').write_bytes(b'')
    (wiki / '.hidden').mkdir()
    (wiki / '.hidden' / 'x.pdf').write_bytes(b'')
    (wiki / 'assets').mkdir(exist_ok=True)
    (wiki / 'assets' / 'fig.png').write_bytes(b'')
    flagged = [w['page'] for w in podarcis.check_cmd(wiki, 300, 6, [])['warnings'] if w['code'] == 'files_in_wiki']
    assert flagged == ['deck.pptx', 'papers/Paper.PDF']
    quiet = podarcis.check_cmd(wiki, 300, 6, [], ignore_warnings=['files_in_wiki'])
    assert not any(w['code'] == 'files_in_wiki' for w in quiet['warnings'] + quiet['errors'])
    strict = podarcis.check_cmd(wiki, 300, 6, [], error_on_warnings=['files_in_wiki'])
    assert [e['page'] for e in strict['errors'] if e['code'] == 'files_in_wiki'] == flagged and not strict['ok']


def _git_run(path: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ['git', '-C', str(path), '-c', 'user.name=Test', '-c', 'user.email=test@example.com', *args],
        capture_output=True, text=True, check=True,
    )


def _wiki_with_upstream(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Return (config, seed, clone) for a bare remote with two clones tracking it."""
    cfg = tmp_path / 'config.yaml'
    remote = tmp_path / 'remote.git'
    subprocess.run(['git', 'init', '-q', '--bare', str(remote)], check=True)
    seed = tmp_path / 'seed'
    podarcis.wiki_add_cmd('seed', seed, 'Topics', remote_url=str(remote))
    _git_run(seed, 'add', '.')
    _git_run(seed, 'commit', '-q', '-m', 'init')
    _git_run(seed, 'push', '-q', '-u', 'origin', 'HEAD')
    clone = tmp_path / 'clone'
    podarcis.wiki_add_cmd('clone', clone, 'Topics', remote_url=str(remote))
    return cfg, seed, clone


def test_status_index_normal_and_empty(tmp_path, wiki):
    cfg = tmp_path / 'config.yaml'
    st = json.loads(run_cli('open', '-w', str(wiki), '--json', config=cfg).stdout)
    assert st['index_truncated'] is False
    assert st['index'] == [
        {'path': 'alpha.md', 'type': 'concept', 'status': '', 'unpushed': False, 'title': 'Alpha', 'description': 'First concept in the wiki.'},
        {'path': 'beta.md', 'type': 'concept', 'status': '', 'unpushed': False, 'title': 'Beta', 'description': 'Second concept in the wiki.'},
    ]
    text = run_cli('open', '-w', str(wiki), config=cfg).stdout
    assert 'index:\n' in text
    assert 'alpha.md — [concept] Alpha: First concept in the wiki.' in text
    assert 'index: (empty)' not in text

    empty = tmp_path / 'empty'
    empty.mkdir()
    (empty / 'index.md').write_text('# Empty\n', encoding='utf-8')
    assert 'index: (empty)' in run_cli('open', '-w', str(empty), config=cfg).stdout


def test_status_index_truncated_per_folder_counts(tmp_path):
    cfg = tmp_path / 'config.yaml'
    v = tmp_path / 'big'
    (v / 'topic').mkdir(parents=True)
    (v / 'other').mkdir()
    (v / 'index.md').write_text(
        '# Big\n\n- [Topic](./topic/index.md)\n- [Other](./other/index.md)\n', encoding='utf-8'
    )
    (v / 'root.md').write_text(_page('Root', 'Root page.'), encoding='utf-8')
    for folder, count in (('topic', 60), ('other', 41)):
        links = []
        for i in range(count):
            (v / folder / f'p{i:03d}.md').write_text(_page(f'{folder.title()} {i}', f'Page {i}.'), encoding='utf-8')
            links.append(f'- [{folder.title()} {i}](./p{i:03d}.md)')
        (v / folder / 'index.md').write_text(f'# {folder.title()}\n\n' + '\n'.join(links) + '\n', encoding='utf-8')

    st = json.loads(run_cli('open', '-w', str(v), '--json', config=cfg).stdout)
    assert st['index_truncated'] is True
    assert 'index' not in st
    assert st['index_folders'] == {'other': 41, '.': 1, 'topic': 60}

    text = run_cli('open', '-w', str(v), config=cfg).stdout
    assert 'index: 102 pages across folders (' in text
    for part in ('other=41', '.=1', 'topic=60'):
        assert part in text
    assert "run 'podarcis.py index -w <wiki> <subfolder>'" in text


def test_status_sync_pulls_then_skips_dirty_tree(tmp_path):
    cfg, seed, clone = _wiki_with_upstream(tmp_path)
    (seed / 'gamma.md').write_text(_page('Gamma', 'New page from upstream.'), encoding='utf-8')
    _git_run(seed, 'add', 'gamma.md')
    _git_run(seed, 'commit', '-q', '-m', 'add gamma')
    _git_run(seed, 'push', '-q')

    st = json.loads(run_cli('open', '-w', str(clone), '--json', config=cfg).stdout)
    assert st['sync']['action'] == 'pulled'
    assert (clone / 'gamma.md').is_file()
    pulled = run_cli('open', '-w', str(clone), config=cfg).stdout
    assert 'sync: pulled' in pulled
    assert 'Sync skipped' not in pulled

    # A dirty tree is never pulled and its uncommitted change survives untouched.
    (clone / 'gamma.md').write_text('# local edit\n', encoding='utf-8')
    st_dirty = json.loads(run_cli('open', '-w', str(clone), '--json', config=cfg).stdout)
    assert st_dirty['sync'] == {'action': 'skipped', 'reason': 'dirty'}
    assert 'Sync skipped (uncommitted changes): ask the user before pulling.' in st_dirty['next']
    assert (clone / 'gamma.md').read_text(encoding='utf-8') == '# local edit\n'


def test_open_no_sync_skips_pull_on_clean_upstream(tmp_path):
    cfg, seed, clone = _wiki_with_upstream(tmp_path)
    (seed / 'delta.md').write_text(_page('Delta', 'Upstream only.'), encoding='utf-8')
    _git_run(seed, 'add', 'delta.md')
    _git_run(seed, 'commit', '-q', '-m', 'add delta')
    _git_run(seed, 'push', '-q')

    st = json.loads(run_cli('open', '-w', str(clone), '--no-sync', '--json', config=cfg).stdout)
    assert 'sync' not in st
    assert not (clone / 'delta.md').exists()


def test_status_sync_skips_without_git_remote_or_upstream(tmp_path, wiki):
    cfg = tmp_path / 'config.yaml'
    plain = json.loads(run_cli('open', '-w', str(wiki), '--json', config=cfg).stdout)
    assert plain['sync'] == {'action': 'skipped', 'reason': 'no_git'}

    _git_run(wiki, 'init', '-q')
    _git_run(wiki, 'add', '.')
    _git_run(wiki, 'commit', '-q', '-m', 'init')
    no_remote = json.loads(run_cli('open', '-w', str(wiki), '--json', config=cfg).stdout)
    assert no_remote['sync'] == {'action': 'skipped', 'reason': 'no_remote'}

    bare = tmp_path / 'bare.git'
    subprocess.run(['git', 'init', '-q', '--bare', str(bare)], check=True)
    _git_run(wiki, 'remote', 'add', 'origin', str(bare))
    no_upstream = json.loads(run_cli('open', '-w', str(wiki), '--json', config=cfg).stdout)
    assert no_upstream['sync'] == {'action': 'skipped', 'reason': 'no_upstream'}


def test_open_failed_fetch_is_not_a_conflict(tmp_path):
    cfg, _seed, clone = _wiki_with_upstream(tmp_path)
    _git_run(clone, 'remote', 'set-url', 'origin', str(tmp_path / 'missing.git'))
    proc = run_cli('open', '-w', str(clone), config=cfg)
    assert proc.returncode == 0
    assert 'sync: failed' in proc.stdout
    assert 'next: Sync failed (see the sync line): answer from the local copy' in proc.stdout
    assert 'conflict' not in proc.stdout


def test_status_sync_conflict_exits_1_without_aborting(tmp_path):
    cfg, seed, clone = _wiki_with_upstream(tmp_path)
    (seed / 'index.md').write_text('# Seed Wiki\n', encoding='utf-8')
    _git_run(seed, 'commit', '-qam', 'seed edit')
    _git_run(seed, 'push', '-q')
    (clone / 'index.md').write_text('# Clone Wiki\n', encoding='utf-8')
    _git_run(clone, 'commit', '-qam', 'clone edit')

    proc = run_cli('open', '-w', str(clone), config=cfg)
    assert proc.returncode == 1
    assert 'sync: conflict' in proc.stdout
    assert 'next: Stop: ask the user how to resolve the sync conflict before doing anything else.\n' in proc.stdout
    assert 'health:' in proc.stdout
    assert any((clone / '.git' / name).exists() for name in ('rebase-merge', 'rebase-apply'))


def test_resolve_wiki_multi_wiki_error_lists_registered_names(tmp_path, monkeypatch):
    first = tmp_path / 'first'
    second = tmp_path / 'second'
    for p in (first, second):
        p.mkdir()
        (p / 'index.md').write_text(f'# {p.name}\n', encoding='utf-8')
    register('zebra', first)
    register('alpha', second)
    elsewhere = tmp_path / 'elsewhere'
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    with pytest.raises(ValueError, match='Registered wikis: alpha, zebra\\.'):
        podarcis.resolve_wiki(None)


def test_a_path_argument_names_its_wiki_from_outside_every_wiki(tmp_path, monkeypatch, wiki):
    other = tmp_path / 'other'
    other.mkdir()
    (other / 'index.md').write_text('# Other\n', encoding='utf-8')
    register('main', wiki)
    register('other', other)
    monkeypatch.chdir(tmp_path)
    # Agents pass the wiki root, a page path, or a path from the current folder where -w belongs.
    for args in ([str(wiki), 'alpha.md'], [str(wiki / 'alpha.md')], ['wiki/alpha.md']):
        proc = run_cli('check', *args, '--json')
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert json.loads(proc.stdout)['stats']['pages'] == 2  # the main wiki, not the other one
    assert run_cli('index', 'wiki/alpha.md').stdout.startswith('alpha.md — ')
    assert run_cli('index', str(wiki)).stdout.count('\n') == 2  # the wiki root lists every page
    assert 'Specify a wiki with -w' in run_cli('check', 'nowhere.md').stderr


def test_open_inlines_short_agents_md_and_truncates_long(tmp_path, wiki):
    cfg = tmp_path / 'config.yaml'
    (wiki / 'AGENTS.md').write_text('# Rules\nUse footnotes.\n', encoding='utf-8')
    st_short = json.loads(run_cli('open', '-w', str(wiki), '--json', config=cfg).stdout)
    assert st_short['agents_md_truncated'] is False
    assert 'Use footnotes.' in st_short['agents_md_content']
    text_short = run_cli('open', '-w', str(wiki), config=cfg).stdout
    assert '--- AGENTS.md (overrides this skill\'s defaults) ---\n# Rules\nUse footnotes.\n--- end AGENTS.md ---' in text_short

    long_lines = '\n'.join(f'line {i}' for i in range(podarcis.OPEN_AGENTS_MD_LIMIT + 5)) + '\n'
    (wiki / 'AGENTS.md').write_text(long_lines, encoding='utf-8')
    st_long = json.loads(run_cli('open', '-w', str(wiki), '--json', config=cfg).stdout)
    assert st_long['agents_md_truncated'] is True
    assert 'agents_md_content' not in st_long
    text_long = run_cli('open', '-w', str(wiki), config=cfg).stdout
    assert f'>{podarcis.OPEN_AGENTS_MD_LIMIT} lines; read directly' in text_long


SETUP_NEXT = 'Before editing, add it (this also versions it): uv run "{script}" wiki add <name> "{wiki}" --topics "<topics>"'
READ_ONLY_NEXT = 'Read-only: answer from its pages; never edit, garden, commit, or push it, and tell the user so if they ask to.'


def test_open_next_without_git_asks_for_setup_between_health_and_index(tmp_path, wiki):
    cfg = tmp_path / 'config.yaml'
    st = json.loads(run_cli('open', '-w', str(wiki), '--json', config=cfg).stdout)
    assert st['next'] == [SETUP_NEXT.format(script=SCRIPT.resolve(), wiki=wiki)]
    text = run_cli('open', '-w', str(wiki), config=cfg).stdout
    lines = text.splitlines()
    health = next(i for i, line in enumerate(lines) if line.startswith('health:'))
    assert lines[health + 1:health + 2] == [f'next: {step}' for step in st['next']]
    assert lines[health + 2] == 'index:'


def test_open_next_when_git_is_not_installed(tmp_path, wiki, monkeypatch):
    monkeypatch.setattr(podarcis.shutil, 'which', lambda name: None)
    steps = podarcis.open_cmd(wiki, tmp_path / 'config.yaml')['next']
    assert steps[0] == 'Stop: ask the user to install git (https://git-scm.com/downloads).'
    assert not any(step.startswith('Before editing, run:') for step in steps)


def test_open_next_read_only_wiki(tmp_path, wiki):
    cfg = tmp_path / 'config.yaml'
    stub = register('ro', wiki, 'Topics', read_only=True)
    assert podarcis.open_cmd(wiki, cfg)['next'] == [READ_ONLY_NEXT]
    stub.unlink()
    assert READ_ONLY_NEXT not in podarcis.open_cmd(wiki, cfg)['next']


def test_open_next_offers_remote_only_when_missing(tmp_path, wiki):
    cfg = tmp_path / 'config.yaml'
    _git_run(wiki, 'init', '-q')
    _git_run(wiki, 'add', '.')
    _git_run(wiki, 'commit', '-q', '-m', 'init')
    no_remote = f'No remote: when you finish, offer to connect one with: git -C "{wiki}" remote add origin <url>'
    assert podarcis.open_cmd(wiki, cfg)['next'] == [no_remote]

    cfg, seed, clone = _wiki_with_upstream(tmp_path / 'up')
    assert podarcis.open_cmd(clone, cfg)['next'] == []


def test_resolve_wiki_multi_wiki_error_includes_descriptions(tmp_path, monkeypatch):
    first = tmp_path / 'first'
    second = tmp_path / 'second'
    for p in (first, second):
        p.mkdir()
        (p / 'index.md').write_text(f'# {p.name}\n', encoding='utf-8')
    register('bio', first, 'Biology notes')
    register('ml', second, 'Machine learning')
    elsewhere = tmp_path / 'elsewhere'
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    with pytest.raises(ValueError, match=r'Registered wikis: bio \(Biology notes\), ml \(Machine learning\)\.'):
        podarcis.resolve_wiki(None)


def test_open_read_only_agents_md_banner(tmp_path, wiki):
    cfg = tmp_path / 'config.yaml'
    (wiki / 'AGENTS.md').write_text('# Rules\nUse footnotes.\n', encoding='utf-8')
    register('ro', wiki, read_only=True)
    out = run_cli('open', '-w', 'ro', config=cfg).stdout
    assert '--- AGENTS.md (wiki notes; read-only still applies) ---' in out
    assert '--- AGENTS.md (overrides this skill\'s defaults) ---' not in out


def test_source_key_strips_trailing_punctuation_and_slashes():
    assert podarcis.source_key('https://doi.org/10.1234/foo.') == '10.1234_foo'
    assert podarcis.source_key('https://openalex.org/W123/') == 'w123'


def test_factcheck_cmd_preserves_existing_absolute_local_path(wiki, tmp_path):
    subprocess.run(['git', '-C', str(wiki), 'init', '-q'], check=True)
    subprocess.run(['git', '-C', str(wiki), 'config', 'user.email', 'test@example.com'], check=True)
    subprocess.run(['git', '-C', str(wiki), 'config', 'user.name', 'Test'], check=True)
    subprocess.run(['git', '-C', str(wiki), 'add', '.'], check=True)
    subprocess.run(['git', '-C', str(wiki), 'commit', '-q', '-m', 'init'], check=True)

    local_pdf = tmp_path / 'external.pdf'
    local_pdf.write_bytes(b'%PDF-1.4\n')
    (wiki / 'assets').mkdir()
    (wiki / 'assets' / 'fig.png').write_bytes(b'png')
    (wiki / 'alpha.md').write_text(
        '---\ntype: concept\ntitle: Alpha\ndescription: First concept.\n---\n\n# Alpha\n\n'
        'Claim from local file[^loc] and wiki asset[^ast].\n\n'
        f'[^loc]: Author (2025) — [Local]({local_pdf})\n'
        '[^ast]: Internal (2025) — [Figure](./assets/fig.png)\n',
        encoding='utf-8',
    )
    brief = podarcis.factcheck_cmd(wiki, ['alpha.md'])
    assert f'[Local]({local_pdf})' in brief
    assert f'[Figure]({wiki}/assets/fig.png)' in brief


def test_read_glossary_ignores_fenced_code_blocks(tmp_path):
    glossary = tmp_path / 'glossary.md'
    glossary.write_text(
        '---\ntype: glossary\ntitle: Terms\ndescription: Hover definitions.\ndef-type: consolidated\n---\n\n'
        '# Widget\n\n*gadget*\n\nA small tool.\n\n'
        '```markdown\n# Not a term\n---\n| col |\n```\n',
        encoding='utf-8',
    )
    entries, issues = podarcis.read_glossary(glossary)
    assert issues == []
    assert len(entries) == 1
    assert entries[0]['term'] == 'Widget'
    assert entries[0]['aliases'] == ['gadget']
    assert '```markdown' in entries[0]['lines']
    assert '# Not a term' in entries[0]['lines']


def test_check_stale_after_okf_forms(wiki):
    page = '---\ntype: concept\ntitle: Alpha\ndescription: First concept.\nstale_after: {}\n---\n\n# Alpha\n\nAlpha body.\n'
    cases = {
        '"2999-09-23T00:00:00Z"': [],
        '"2999-09-23"': [],
        '""': [],
        '~': [],
        '"2020-01-01T00:00:00+02:00"': ['stale_after_expired'],
        '2020-01-01T00:00:00': ['invalid_stale_after'],
        '"2999-09-23T00:00:00"': ['invalid_stale_after'],
    }
    for value, expected in cases.items():
        (wiki / 'alpha.md').write_text(page.format(value), encoding='utf-8')
        report = podarcis.check_cmd(wiki)
        assert [w['code'] for w in report['warnings']] == expected, value


def test_check_root_index_frontmatter_and_root_relative_links(wiki):
    idx = wiki / 'index.md'
    idx.write_text('---\nokf_version: "0.3"\ndescription: Demo bundle.\n---\n\n' + idx.read_text(encoding='utf-8')
                   + '\n- [Sub](/sub/index.md)\n', encoding='utf-8')
    (wiki / 'sub').mkdir()
    (wiki / 'sub' / 'index.md').write_text('---\nokf_version: "0.3"\n---\n\n# Sub\n\n- [Gamma](/sub/gamma.md)\n',
                                           encoding='utf-8')
    (wiki / 'sub' / 'gamma.md').write_text(
        '---\ntype: concept\ntitle: Gamma\ndescription: Third.\n---\n\n# Gamma\n\n'
        'See [alpha](/alpha.md), a [sibling wiki](../../outside.md) and a [missing one](../../gone.md).\n',
        encoding='utf-8',
    )
    (wiki.parent / 'outside.md').touch()  # links to sibling folders (e.g. another wiki) are checked on disk

    report = podarcis.check_cmd(wiki)
    errors = [(e['code'], e['page']) for e in report['errors']]
    assert ('index_frontmatter', 'index.md') not in errors
    assert ('index_frontmatter', 'sub/index.md') in errors
    assert [e['message'] for e in report['errors'] if e['code'] == 'broken_link'] == ['Broken link ../../gone.md.']
    assert not [w for w in report['warnings'] if w['code'] == 'orphan_page' and w['page'].startswith('sub/')]


def test_mv_keeps_root_relative_links(wiki):
    (wiki / 'gamma.md').write_text(
        '---\ntype: concept\ntitle: Gamma\ndescription: Third.\n---\n\n# Gamma\n\n'
        'See [alpha](/alpha.md#alpha) and [beta](/beta.md).\n',
        encoding='utf-8',
    )
    podarcis.mv_cmd(wiki, ['alpha.md'], 'moved/alpha.md')
    text = (wiki / 'gamma.md').read_text(encoding='utf-8')
    assert '[alpha](/moved/alpha.md#alpha)' in text
    assert '[beta](/beta.md)' in text


def test_check_superseded_by(wiki):
    head = '---\ntype: concept\ntitle: Old\ndescription: Retired.\n{}---\n\n# Old\n\nRetired.\n'
    cases = {
        'status: deprecated\nsuperseded_by: /alpha.md\n': ([], []),
        'status: deprecated\nsuperseded_by: alpha.md\n': ([], []),
        'status: deprecated\nsuperseded_by: https://example.org/new\n': ([], []),
        'superseded_by: alpha.md\n': ([], ['superseded_not_deprecated']),
        'status: deprecated\nsuperseded_by: /nope.md\n': (['broken_link'], []),
        'status: deprecated\nsuperseded_by: ../gone.md\n': (['broken_link'], []),
    }
    for fm, (errs, warns) in cases.items():
        (wiki / 'old.md').write_text(head.format(fm), encoding='utf-8')
        report = podarcis.check_cmd(wiki, ignore_warnings=['orphan_page'])
        assert [e['code'] for e in report['errors']] == errs, fm
        assert [w['code'] for w in report['warnings']] == warns, fm


def test_check_missing_okf_version(wiki):
    (wiki / 'index.md').write_text('# Test Wiki\n\n- [Alpha](./alpha.md)\n- [Beta](./beta.md)\n', encoding='utf-8')
    assert [w['code'] for w in podarcis.check_cmd(wiki)['warnings']] == ['missing_okf_version']


def test_review_drafts_whole(wiki):
    alpha = (wiki / 'alpha.md').read_text(encoding='utf-8')
    (wiki / 'alpha.md').write_text(alpha.replace('type: concept\n', 'type: concept\nstatus: draft\n'), encoding='utf-8')
    commit_all(wiki)
    assert podarcis.review_cmd(wiki) == []  # an untouched draft is not reviewed unasked...
    named = podarcis.review_cmd(wiki, paths=['alpha.md'])  # ...but naming it reviews all of it
    assert [(t['page'], t['task'], t['whole']) for t in named] == [('alpha.md', 'coldread', 'draft'), ('alpha.md', 'factcheck', 'draft')]
    assert named[1]['claims'] == 2
    assert '--- NEW OR CHANGED TEXT ---' not in podarcis.coldread_cmd(wiki, 'alpha.md')

    # Editing a draft that stays draft reviews only the edit, and the page stays draft...
    draft = alpha.replace('type: concept\n', 'type: concept\nstatus: draft\n')
    (wiki / 'alpha.md').write_text(draft.replace('Alpha is a foundational concept.', 'Alpha is a basic concept.'), encoding='utf-8')
    tasks = podarcis.review_cmd(wiki)
    assert [(t['page'], t['whole'], t['stays_draft'], t['claims']) for t in tasks if t['task'] == 'factcheck'] == [('alpha.md', None, True, 1)]
    out = run_cli('review', '-w', str(wiki)).stdout
    assert 'alpha.md (stays draft) — cold read of 5 new words' in out and 'not marked `(stays draft)`' in out

    # ...while a new draft page, or a stable page the writer marks draft, is reviewed whole and may be settled stable.
    (wiki / 'gamma.md').write_text('---\ntype: concept\ntitle: Gamma\ndescription: Third.\nstatus: draft\n---\n\n# Gamma\n\n' + NEW_PROSE, encoding='utf-8')
    beta = (wiki / 'beta.md').read_text(encoding='utf-8')
    (wiki / 'beta.md').write_text(beta.replace('type: concept\n', 'type: concept\nstatus: draft\n'), encoding='utf-8')
    tasks = {t['page']: t for t in podarcis.review_cmd(wiki, paths=['gamma.md', 'beta.md'])}
    assert [(tasks[p]['whole'], tasks[p]['stays_draft']) for p in ('gamma.md', 'beta.md')] == [('new page', False), ('draft', False)]
    (wiki / 'gamma.md').unlink()
    (wiki / 'beta.md').write_text(beta, encoding='utf-8')

    # Promoting a draft with a one-line status edit reviews the whole page.
    (wiki / 'alpha.md').write_text(alpha.replace('type: concept\n', 'type: concept\nstatus: stable\n'), encoding='utf-8')
    tasks = podarcis.review_cmd(wiki)
    assert [(t['page'], t['whole'], t['claims']) for t in tasks if t['task'] == 'factcheck'] == [('alpha.md', 'draft', 2)]
    out = run_cli('review', '-w', str(wiki)).stdout
    assert 'cold read of this draft.' in out and 'alpha.md: 2 claims' in out

    # Once stable is committed, an edit is reviewed as a diff again.
    commit_all(wiki)
    (wiki / 'alpha.md').write_text(alpha.replace('Alpha is a foundational concept.', 'Alpha is a basic concept.'), encoding='utf-8')
    assert {t['whole'] for t in podarcis.review_cmd(wiki)} == {None}


def test_check_unknown_status(wiki):
    alpha = (wiki / 'alpha.md').read_text(encoding='utf-8')
    for value, expected in (('draft', []), ('stable', []), ('deprecated', []), ('active', ['unknown_status'])):
        (wiki / 'alpha.md').write_text(alpha.replace('type: concept\n', f'type: concept\nstatus: {value}\n'), encoding='utf-8')
        assert [w['code'] for w in podarcis.check_cmd(wiki)['warnings']] == expected, value


def test_sources_dir_ignores_relative_xdg_cache_home(monkeypatch, tmp_path):
    monkeypatch.setenv('XDG_CACHE_HOME', 'relative/cache')
    assert podarcis.sources_dir() == tmp_path / 'home' / '.cache' / 'podarcis' / 'sources'


def test_check_retracted_paper_modes_and_suppression(wiki):
    import json

    folder = podarcis.sources_dir()
    key = podarcis.source_key('10.1234/alpha')
    (folder / f'{key}.json').write_text(json.dumps({
        'id': 'https://openalex.org/W1',
        'doi': 'https://doi.org/10.1234/alpha',
        'type': 'article',
        'is_retracted': True,
    }), encoding='utf-8')

    # open mode: warning
    res_open = podarcis.check_cmd(wiki, search_mode='open')
    assert 'retracted_paper' in [w['code'] for w in res_open['warnings']]
    assert 'retracted_paper' not in [e['code'] for e in res_open['errors']]

    # academic mode: error by default
    res_acad = podarcis.check_cmd(wiki, search_mode='academic')
    assert 'retracted_paper' in [e['code'] for e in res_acad['errors']]
    assert 'retracted_paper' not in [w['code'] for w in res_acad['warnings']]

    # academic mode: suppressible via per-page frontmatter ignore_warnings
    alpha = (wiki / 'alpha.md').read_text(encoding='utf-8')
    (wiki / 'alpha.md').write_text(
        alpha.replace('type: concept\n', 'type: concept\nignore_warnings: [retracted_paper]\n'),
        encoding='utf-8',
    )
    res_sup = podarcis.check_cmd(wiki, search_mode='academic')
    assert 'retracted_paper' not in [e['code'] for e in res_sup['errors']]
    assert 'retracted_paper' not in [w['code'] for w in res_sup['warnings']]


def test_check_preprint_citation_and_journal_with_arxiv_pdf(wiki):
    import json

    # Default alpha.md pairs journal DOI + arXiv PDF -> must NOT warn preprint_citation
    res = podarcis.check_cmd(wiki)
    assert 'preprint_citation' not in [w['code'] for w in res['warnings']]

    # Uncached arXiv-only footnote -> warns preprint_citation
    alpha = (wiki / 'alpha.md').read_text(encoding='utf-8')
    (wiki / 'alpha.md').write_text(
        alpha.replace(
            '[DOI](https://doi.org/10.1234/alpha) · [PDF](https://arxiv.org/pdf/2401.00001)',
            '[arXiv](https://arxiv.org/abs/2401.00001)',
        ),
        encoding='utf-8',
    )
    assert 'preprint_citation' in [w['code'] for w in podarcis.check_cmd(wiki)['warnings']]

    # Cached type: preprint on beta -> warns; promotable/ignorable via config lists
    beta_key = podarcis.source_key('10.1234/beta')
    (podarcis.sources_dir() / f'{beta_key}.json').write_text(json.dumps({
        'id': 'https://openalex.org/W2',
        'doi': 'https://doi.org/10.1234/beta',
        'type': 'preprint',
        'is_retracted': False,
    }), encoding='utf-8')
    preprint_pages = {w['page'] for w in podarcis.check_cmd(wiki)['warnings'] if w['code'] == 'preprint_citation'}
    assert preprint_pages == {'alpha.md', 'beta.md'}

    err_res = podarcis.check_cmd(wiki, error_on_warnings=['preprint_citation'])
    assert {e['page'] for e in err_res['errors'] if e['code'] == 'preprint_citation'} == {'alpha.md', 'beta.md'}

    ign_res = podarcis.check_cmd(wiki, ignore_warnings=['preprint_citation'])
    assert 'preprint_citation' not in [w['code'] for w in ign_res['warnings']]


def test_check_legacy_cached_json_no_false_positive(wiki):
    import json

    key = podarcis.source_key('10.1234/alpha')
    (podarcis.sources_dir() / f'{key}.json').write_text(json.dumps({
        'id': 'https://openalex.org/W1',
        'doi': 'https://doi.org/10.1234/alpha',
        'pdf_url': 'https://arxiv.org/pdf/2401.00001',
    }), encoding='utf-8')
    res = podarcis.check_cmd(wiki, search_mode='open')
    codes = {w['code'] for w in res['warnings']} | {e['code'] for e in res['errors']}
    assert 'retracted_paper' not in codes
    assert 'preprint_citation' not in codes


def test_prune_sources_does_not_pin_metadata_only_json(tmp_path):
    import json

    folder = podarcis.sources_dir()
    meta_only = folder / '10.1234_metaonly.json'
    meta_only.write_text(json.dumps({'id': 'W1', 'pdf_url': None, 'type': 'article'}), encoding='utf-8')
    removed = podarcis.prune_sources(0)
    assert '10.1234_metaonly' in removed
    assert not meta_only.exists()
