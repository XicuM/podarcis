"""Tests for podarcis.lock: which text passed review, and what is still pending."""

import re
import subprocess

import pytest
from test_podarcis import NEW_PROSE, commit_all, register, run_cli

import podarcis

GAMMA = '---\ntype: concept\ntitle: Gamma\ndescription: Third.\nstatus: draft\n---\n\n# Gamma\n\n' + NEW_PROSE


def git(wiki, *args):
    return subprocess.run(['git', '-C', str(wiki), '-c', 'user.name=t', '-c', 'user.email=t@t', *args],
                          check=True, capture_output=True, text=True).stdout


def edit(path, *pairs):
    text = path.read_text(encoding='utf-8')
    for old, new in pairs:
        assert old in text
        text = text.replace(old, new)
    path.write_text(text, encoding='utf-8')


def brief_ids(brief):
    return re.findall(r'^([0-9a-f]{8})\. ', brief, re.M)


def pages(wiki, **kw):
    return [(t['page'], t['task']) for t in podarcis.review_cmd(wiki, **kw)]


@pytest.fixture
def locked(wiki):
    commit_all(wiki)
    podarcis.init_lock_cmd(wiki)
    commit_all(wiki)
    return wiki


def test_init_counts_committed_stable_pages_as_reviewed(wiki):
    edit(wiki / 'beta.md', ('type: concept\n', 'type: concept\nstatus: draft\n'))
    commit_all(wiki)
    edit(wiki / 'alpha.md', ('foundational', 'basic'))
    with pytest.raises(ValueError, match='has no podarcis.lock'):
        podarcis.reviewed_cmd(wiki, ['alpha.md'])
    out = run_cli('reviewed', '--init', '-w', str(wiki)).stdout
    assert '2 pages (drafts and uncommitted edits) still need a review' in out and 'WARN' not in out
    lock = (wiki / 'podarcis.lock').read_text(encoding='utf-8')
    assert lock.startswith(podarcis.LOCK_HEADER) and 'beta.md' not in lock
    assert podarcis.pending_reviews(wiki) == {
        'alpha.md': {'words': 5, 'statements': 1, 'flagged': 0, 'draft': False},
        'beta.md': {'words': 7, 'statements': 2, 'flagged': 0, 'draft': True},
    }
    with pytest.raises(ValueError, match='already exists'):
        podarcis.init_lock_cmd(wiki)


def test_init_warns_when_the_lock_is_ignored(wiki):
    (wiki / '.gitignore').write_text('*.lock\n', encoding='utf-8')
    commit_all(wiki)
    assert 'WARN: .gitignore excludes podarcis.lock' in run_cli('reviewed', '--init', '-w', str(wiki)).stdout


def test_committed_edits_stay_pending_until_recorded(locked):
    assert pages(locked) == [] and podarcis.pending_reviews(locked) == {}
    edit(locked / 'alpha.md', ('foundational', 'basic'))
    commit_all(locked)
    assert pages(locked) == [('alpha.md', 'coldread')]
    assert '--- NEW OR CHANGED TEXT ---\n\n- Alpha is a basic concept.' in podarcis.coldread_cmd(locked, 'alpha.md')
    assert podarcis.reviewed_cmd(locked, ['alpha.md']) == {'alpha.md': {}}
    assert pages(locked) == []
    edit(locked / 'alpha.md', ('(p. 2,', '(p. 3,'))  # a new locator re-opens the claims, not the prose
    assert pages(locked) == [('alpha.md', 'factcheck')]
    podarcis.reviewed_cmd(locked, ['alpha.md'])
    edit(locked / 'alpha.md', ('concept.[^s1]', 'concept.'))  # so does dropping a citation
    assert [(t['claims'], t['uncited']) for t in podarcis.review_cmd(locked)] == [(0, 1)]


def test_recheck_covers_only_rewritten_statements(locked):
    (locked / 'gamma.md').write_text(GAMMA, encoding='utf-8')
    commit_all(locked)
    ids = brief_ids(podarcis.factcheck_cmd(locked, 'gamma.md'))
    assert len(ids) == 3
    left = podarcis.reviewed_cmd(locked, ['gamma.md'], flagged=ids[:2])
    assert left == {'gamma.md': {'words': 0, 'statements': 0, 'flagged': 2, 'draft': True}}
    assert pages(locked) == []  # the same text would get the same verdict again
    with pytest.raises(ValueError, match='no new claims'):
        podarcis.factcheck_cmd(locked, 'gamma.md')

    edit(locked / 'gamma.md', ('about a third', 'about a quarter'))
    again = brief_ids(podarcis.factcheck_cmd(locked, 'gamma.md'))
    assert len(again) == 1 and again[0] not in ids
    with pytest.raises(ValueError, match='Record verdicts before you edit'):
        podarcis.reviewed_cmd(locked, ['gamma.md'], flagged=ids[:1])
    out = run_cli('reviewed', '-w', str(locked), 'gamma.md').stdout  # the other statement stays flagged
    assert out == 'gamma.md: 1 statement flagged by a fact check and not fixed; keep it draft until fixed\n'

    task, = podarcis.review_cmd(locked, paths=['gamma.md'])  # naming the page checks what is flagged again
    assert (task['task'], task['claims'] + task['uncited']) == ('factcheck', 1) and 'factcheck --flagged -w' in task['message']
    assert brief_ids(run_cli('factcheck', '--flagged', '-w', str(locked), 'gamma.md').stdout) == [ids[1]]
    assert run_cli('reviewed', '-w', str(locked), 'gamma.md', '--cleared', ids[1]).stdout == 'gamma.md: nothing left to review\n'


def test_flagged_statements_are_handed_on_after_a_cold_read(locked):
    (locked / 'gamma.md').write_text(GAMMA, encoding='utf-8')
    ids = brief_ids(podarcis.factcheck_cmd(locked, 'gamma.md'))
    podarcis.reviewed_cmd(locked, ['gamma.md'], flagged=ids[:1])
    edit(locked / 'gamma.md', ('Engineers tuned', 'Staff tuned'))
    task, = podarcis.review_cmd(locked, paths=['gamma.md'])
    assert task['task'] == 'coldread' and 'coldread --flagged' in task['message']
    assert 'factcheck --flagged -w' in podarcis.coldread_cmd(locked, 'gamma.md', flagged=True)
    assert 'factcheck -w' in podarcis.coldread_cmd(locked, 'gamma.md')


def test_moved_pages_and_text_stay_reviewed(locked):
    podarcis.mv_cmd(locked, 'alpha.md', 'topic/')
    assert podarcis.pending_reviews(locked) == {}
    podarcis.reviewed_cmd(locked, [])
    lock = (locked / 'podarcis.lock').read_text(encoding='utf-8')
    assert '\ntopic/alpha.md: ' in lock and '\nalpha.md: ' not in lock
    assert podarcis.pending_reviews(locked) == {}


def test_recording_one_page_keeps_text_missing_from_another(locked):
    beta = (locked / 'beta.md').read_text(encoding='utf-8')
    edit(locked / 'beta.md', ('Details about Beta.[^s2]\n', ''))
    podarcis.reviewed_cmd(locked, ['alpha.md'])
    (locked / 'beta.md').write_text(beta, encoding='utf-8')
    assert podarcis.pending_reviews(locked) == {}


def test_reviews_survive_a_squash_merge(locked):
    git(locked, 'switch', '-q', '-c', 'work')
    edit(locked / 'alpha.md', ('foundational', 'basic'))
    commit_all(locked)
    podarcis.reviewed_cmd(locked, ['alpha.md'])
    commit_all(locked)
    git(locked, 'switch', '-q', '-')
    git(locked, 'merge', '-q', '--squash', 'work')
    commit_all(locked)
    git(locked, 'branch', '-D', 'work')
    assert podarcis.pending_reviews(locked) == {}


def test_merge_conflict_keeps_both_sides(locked):
    git(locked, 'switch', '-q', '-c', 'work')
    edit(locked / 'alpha.md', ('foundational', 'basic'))
    podarcis.reviewed_cmd(locked, ['alpha.md'])
    commit_all(locked)
    git(locked, 'switch', '-q', '-')
    edit(locked / 'alpha.md', ('for related material', 'for more'))
    podarcis.reviewed_cmd(locked, ['alpha.md'])
    commit_all(locked)
    with pytest.raises(subprocess.CalledProcessError):
        git(locked, 'merge', '-q', 'work')
    edit(locked / 'alpha.md', *[(m, '') for m in re.findall(r'^(?:<{7}|={7}|>{7}).*\n', (locked / 'alpha.md').read_text(), re.M)])
    assert 'lock_conflict' in [e['code'] for e in podarcis.check_cmd(locked)['errors']]
    assert podarcis.pending_reviews(locked) == {}
    podarcis.reviewed_cmd(locked, [])
    assert '<<<' not in (locked / 'podarcis.lock').read_text(encoding='utf-8')
    assert podarcis.check_cmd(locked)['errors'] == [] and podarcis.pending_reviews(locked) == {}


def test_check_gates_unreviewed_text_but_not_drafts(locked):
    codes = lambda kind, **kw: [i['code'] for i in podarcis.check_cmd(locked, **kw)[kind]]
    (locked / 'assets').mkdir()
    (locked / 'assets' / 'lee.pdf').write_bytes(b'%PDF-1.4\n')
    (locked / 'gamma.md').write_text(GAMMA, encoding='utf-8')
    assert 'unreviewed_claims' not in codes('warnings')
    edit(locked / 'alpha.md', ('foundational', 'basic'))
    assert codes('warnings').count('unreviewed_claims') == 1
    assert codes('errors', error_on_warnings=['unreviewed_claims']) == [*codes('errors'), 'unreviewed_claims']
    podarcis.reviewed_cmd(locked, ['alpha.md'])
    assert 'unreviewed_claims' not in codes('errors', error_on_warnings=['unreviewed_claims'])
    edit(locked / 'alpha.md', ('basic', 'simple'))
    off = {'coldread': False, 'factcheck': False}  # a read that is switched off is not asked for
    assert 'unreviewed_claims' not in codes('warnings', subagents=off)


def test_a_deleted_lock_is_an_error_and_is_not_started_again(locked):
    (locked / 'podarcis.lock').unlink()
    commit_all(locked)
    assert [e['code'] for e in podarcis.check_cmd(locked)['errors']] == ['lock_missing']
    with pytest.raises(ValueError, match='restore it from Git'):
        podarcis.init_lock_cmd(locked)


def test_a_wiki_that_gates_on_reviews_needs_a_lock(wiki):  # a shallow CI clone cannot see that it was deleted
    assert podarcis.check_cmd(wiki)['errors'] == []
    assert [e['code'] for e in podarcis.check_cmd(wiki, error_on_warnings=['unreviewed_claims'])['errors']] == ['lock_missing']


def test_check_asks_to_commit_and_defers_the_review(locked):
    edit(locked / 'alpha.md', ('foundational', 'basic'))
    out = run_cli('check', '--changed', '-w', str(locked)).stdout
    assert 'NOT DONE' not in out and 'next: commit only the files you changed' in out
    assert 'pages with text no review has passed: 1. Commits do not wait for it' in out
    assert 'fix the warnings in passages you wrote' not in out  # a pending review is not a defect to fix now
    assert ' · Unreviewed: 1 page_' in out.splitlines()[-1]
    commit_all(locked)
    st = run_cli('open', '-w', str(locked)).stdout
    assert 'unreviewed: pages with edits no review has passed: 1 | drafts: 0' in st
    assert 'alpha.md — [concept · unreviewed edits] Alpha' in st and 'beta.md — [concept] Beta' in st


def test_review_output_with_a_lock(locked):
    (locked / 'gamma.md').write_text(GAMMA, encoding='utf-8')
    out = run_cli('review', '-w', str(locked)).stdout
    assert 'gamma.md — one reviewer: cold read of this page, then fact check of 1 claim and 2 uncited sentences.' in out
    assert f'reviewed -w "{locked.resolve()}" <page> --flagged <id>,<id>`' in out and '{' not in out
    assert 'Stop: this needs' not in out
    for i in range(podarcis.MAX_REVIEWERS):
        (locked / f'p{i}.md').write_text(GAMMA.replace('Gamma', f'Page{i}'), encoding='utf-8')
    assert f'Stop: this needs {podarcis.MAX_REVIEWERS + 1} reviewers' in run_cli('review', '-w', str(locked)).stdout


def test_drafts_pushed_earlier_are_backlog(locked, tmp_path):
    (locked / 'gamma.md').write_text(GAMMA, encoding='utf-8')
    commit_all(locked)
    assert pages(locked) == [('gamma.md', 'coldread')]
    git(tmp_path, 'init', '--bare', '-q', 'remote.git')
    git(locked, 'remote', 'add', 'origin', str(tmp_path / 'remote.git'))
    git(locked, 'push', '-q', '-u', 'origin', 'HEAD')
    edit(locked / 'alpha.md', ('foundational', 'basic'))  # a stable page is listed even when it was pushed unreviewed
    commit_all(locked)
    git(locked, 'push', '-q')
    assert pages(locked) == [('alpha.md', 'coldread'), ('gamma.md', 'backlog')]
    assert 'drafts pushed earlier, not listed (name one to review it): 1' in run_cli('review', '-w', str(locked)).stdout
    assert pages(locked, paths=['gamma.md']) == [('gamma.md', 'coldread')]
    edit(locked / 'gamma.md', ('Engineers', 'Staff'))
    assert ('gamma.md', 'coldread') in pages(locked)


def test_only_reads_that_are_on_are_recorded(locked):
    edit(locked / 'alpha.md', ('foundational', 'basic'))
    podarcis.reviewed_cmd(locked, ['alpha.md'], factcheck=False)
    assert podarcis.pending_reviews(locked) == {'alpha.md': {'words': 0, 'statements': 1, 'flagged': 0, 'draft': False}}
    assert pages(locked) == [('alpha.md', 'factcheck')]


def test_reviewed_refuses_bad_pages_and_read_only_wikis(locked):
    for bad in ('nope.md', 'index.md'):
        with pytest.raises(ValueError, match='not a concept page'):
            podarcis.reviewed_cmd(locked, [bad])
    register('ro', locked, 'Topics', read_only=True)
    assert 'read-only' in run_cli('reviewed', '-w', str(locked), 'alpha.md').stderr


def test_new_wikis_start_with_a_lock(tmp_path):
    podarcis.wiki_add_cmd('fresh', tmp_path / 'fresh', topics='Things')
    assert (tmp_path / 'fresh' / 'podarcis.lock').read_text(encoding='utf-8') == podarcis.LOCK_HEADER
    assert podarcis.check_cmd(tmp_path / 'fresh')['errors'] == []
