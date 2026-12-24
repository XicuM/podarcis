"""Timeline tables: detection, row checks, and the SVG that check draws and keeps in step."""

import datetime

import podarcis
import timeline

TODAY = datetime.date(2026, 12, 24)
PAGE = """---
type: concept
title: Plan
description: A plan.
---
# Plan

Alpha started and Beta branched from it.[^a]

![Plan milestones (original).](./assets/plan_timeline.svg)

| Date | Track | Milestone | Builds on |
| --- | --- | --- | --- |
| 2025-01 | Alpha | Started.[^a] | |
| 2025-06 | Beta | Branched.[^a] | Alpha |
| 2027-01 | Beta | Target.[^a] | [Gamma](./gamma.md) |

[^a]: Team meeting, 2025-01-10 (original).
"""


def make_wiki(tmp_path, page=PAGE):
    (tmp_path / 'index.md').write_text('---\nokf_version: "0.3"\n---\n# W\n\n- [Plan](./plan.md)\n', encoding='utf-8')
    (tmp_path / 'plan.md').write_text(page, encoding='utf-8')
    return tmp_path


def codes(report):
    return [w['code'] for w in report['warnings'] if w['code'].startswith('timeline')]


def test_check_draws_once_then_warns_when_table_changes(tmp_path):
    wiki = make_wiki(tmp_path)
    first = podarcis.check_cmd(wiki, render_timelines=True)
    assert first['rendered'] == ['assets/plan_timeline.svg'] and codes(first) == []
    assert not [w for w in first['warnings'] if w['code'].startswith('figure')]
    svg = (wiki / 'assets/plan_timeline.svg').read_text(encoding='utf-8')
    assert '<!-- podarcis-timeline ' in svg and 'Beta' in svg
    assert podarcis.check_cmd(wiki, render_timelines=True)['rendered'] == []
    (wiki / 'plan.md').write_text(PAGE.replace('Target.', 'New target.'), encoding='utf-8')
    assert codes(podarcis.check_cmd(wiki)) == ['timeline_stale']  # open's check never writes
    assert podarcis.check_cmd(wiki, render_timelines=True)['rendered'] == ['assets/plan_timeline.svg']


def test_row_issues():
    page = PAGE.replace('| 2025-06 | Beta | Branched.[^a] | Alpha |', '| 2024-06 | Beta | Branched. | Alfa |')
    found = {code for _, code, _ in timeline.issues(timeline.tables(page)[0])}
    assert found == {'timeline_order', 'timeline_uncited', 'timeline_builds_on'}
    bad = timeline.tables(PAGE.replace('2025-01', 'Jan 2025'))[0]
    assert [code for _, code, _ in timeline.issues(bad)] == ['timeline_date']


def test_only_date_and_track_tables_outside_fences_are_timelines():
    assert timeline.tables('| Week | Date | Milestone |\n| --- | --- | --- |\n| W1 | 2025-01 | x |\n') == []
    assert timeline.tables('```\n| Date | Track |\n| --- | --- |\n```\n') == []
    t = timeline.tables('| date | TRACK | Note |\n|:-:|---|---|\n| 2025 | A | n |\n')[0]
    assert t['head'] == ['Date', 'Track', 'Note'] and [r['Track'] for r in t['rows']] == ['A']


def test_unlinked_table_and_future_rows_dashed(tmp_path):
    page = PAGE.replace('![Plan milestones (original).](./assets/plan_timeline.svg)\n', '')
    found, _ = timeline.sync(tmp_path / 'plan.md', page, TODAY, write=False)
    assert 'timeline_unlinked' in [code for _, code, _ in found]
    t = timeline.tables(PAGE)[0]
    assert 'stroke-dasharray="4 4"' in timeline.render(t, TODAY)  # Beta's lane runs dashed into its 2027 target
    past = timeline.tables(PAGE.replace('| 2027-01 | Beta | Target.[^a] | [Gamma](./gamma.md) |\n', ''))[0]
    assert 'stroke-dasharray="4 4"' not in timeline.render(past, TODAY)
    # A planned row that has since passed changes the stamp, so check redraws the figure.
    later = datetime.date(2027, 2, 1)
    assert timeline.sync(tmp_path / 'plan.md', PAGE, TODAY, write=True)[1]
    assert timeline.sync(tmp_path / 'plan.md', PAGE, TODAY, write=True)[1] == []
    assert timeline.sync(tmp_path / 'plan.md', PAGE, later, write=True)[1]
