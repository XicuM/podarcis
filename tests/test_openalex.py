"""Adapted upstream CLI behavior with controlled HTTP responses."""

import argparse
import json
import logging
import os
import time
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

import openalex_cli as openalex
import podarcis


def test_search_parameters_and_environment_key(monkeypatch, capsys):
    requests = []

    def fetch(url, **kwargs):
        requests.append(url)
        return SimpleNamespace(json=lambda: {'results': []})

    monkeypatch.setattr(openalex._API_CLIENT, 'fetch', fetch)
    monkeypatch.setenv('OPENALEX_API_KEY', 'test-key')
    openalex.main([
        'openalex', 'filter', 'works', '--search', 'A & B?',
        '--select', 'id,display_name', '--per-page', '5',
    ])
    assert json.loads(capsys.readouterr().out) == {'results': []}
    params = parse_qs(urlsplit(requests[0]).query)
    assert params['search'] == ['A & B?']
    assert params['api_key'] == ['test-key']
    assert params['select'] == ['id,display_name']
    assert params['per_page'] == ['5']


def test_api_key_from_podarcis_user_config(monkeypatch, tmp_path):
    requests = []
    monkeypatch.setattr(
        openalex._API_CLIENT, 'fetch',
        lambda url, **kwargs: requests.append(url) or SimpleNamespace(json=lambda: {'results': []}),
    )
    cfg = tmp_path / 'user-config.yaml'
    cfg.write_text('openalex_api_key: config-key\n', encoding='utf-8')
    monkeypatch.setenv('PODARCIS_CONFIG', str(cfg))
    monkeypatch.delenv('OPENALEX_API_KEY', raising=False)
    openalex.main(['openalex', 'filter', 'works', '--search', 'x'])
    assert parse_qs(urlsplit(requests[-1]).query)['api_key'] == ['config-key']

    # The environment variable takes precedence over the config file.
    monkeypatch.setenv('OPENALEX_API_KEY', 'env-key')
    openalex.main(['openalex', 'filter', 'works', '--search', 'x'])
    assert parse_qs(urlsplit(requests[-1]).query)['api_key'] == ['env-key']


def test_plan_restriction_is_not_retried_and_credentials_are_redacted(
    monkeypatch, caplog
):
    calls = []

    def fetch(url, **kwargs):
        calls.append(url)
        raise openalex.http_client.HttpError(
            f'Failed {url}', status_code=429, body=b'Plan upgrade required'
        )

    monkeypatch.setattr(openalex._API_CLIENT, 'fetch', fetch)
    with pytest.raises(SystemExit) as error:
        openalex.fetch_with_retry(
            openalex.BASE_URL + '/works', {}, api_key='secret-test-key'
        )
    assert error.value.code == 1
    assert len(calls) == 1
    assert 'paid plan' in caplog.text
    assert 'secret-test-key' not in caplog.text


def test_api_error_is_nonzero_and_does_not_expose_key(monkeypatch, caplog):
    def fetch(url, **kwargs):
        raise openalex.http_client.HttpError(f'Failed {url}', status_code=401)

    monkeypatch.setattr(openalex._API_CLIENT, 'fetch', fetch)
    with pytest.raises(SystemExit):
        openalex.fetch_with_retry(
            openalex.BASE_URL + '/works', {}, api_key='secret-test-key'
        )
    assert '401' in caplog.text
    assert 'secret-test-key' not in caplog.text


class _FakeResponse:
    def __init__(self, url, chunks):
        self._url = url
        self._chunks = iter(chunks)
        self._buf = bytearray()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def geturl(self):
        return self._url

    def read(self, size=-1):
        if size is None or size < 0:
            for chunk in self._chunks:
                self._buf.extend(chunk)
            data = bytes(self._buf)
            self._buf.clear()
            return data
        while not self._buf:
            chunk = next(self._chunks, None)
            if chunk is None:
                return b''
            self._buf.extend(chunk)
        data = bytes(self._buf[:size])
        del self._buf[:size]
        return data


def test_pdf_download_is_atomic_and_never_overwrites(monkeypatch, tmp_path, pdf):
    requests = []

    def fake_urlopen(url, **kwargs):
        assert kwargs.get('context') is None
        requests.append(url)
        return _FakeResponse(url, [pdf.read_bytes()])

    monkeypatch.setattr(openalex.urllib.request, 'urlopen', fake_urlopen)
    output = tmp_path / 'download.pdf'
    assert openalex._try_download_url('https://example.org/paper', str(output))
    assert output.read_bytes() == pdf.read_bytes()
    with pytest.raises(FileExistsError):
        openalex._try_download_url('https://example.org/paper', str(output))
    assert len(requests) == 1
    assert not list(tmp_path.glob('.download_*'))


@pytest.mark.parametrize('response_type', ['html', 'oversized', 'interrupted', 'http'])
def test_failed_download_leaves_no_partial_file(
    monkeypatch, tmp_path, response_type, caplog
):
    def chunks():
        yield b'%PDF-'
        if response_type == 'interrupted':
            raise OSError('Interrupted')
        for _ in range(51):
            yield b'x' * (1024 * 1024)

    def fake_urlopen(url, **kwargs):
        if response_type == 'http':
            raise urllib.error.HTTPError(url, 403, 'Forbidden', {}, None)
        if response_type == 'html':
            return _FakeResponse(url, [b'<html>Not a PDF</html>'])
        return _FakeResponse(url, chunks())

    monkeypatch.setattr(openalex.urllib.request, 'urlopen', fake_urlopen)
    output = tmp_path / 'download.pdf'
    assert not openalex._try_download_url('https://example.org/paper', str(output))
    assert list(tmp_path.iterdir()) == []
    assert caplog.text


def test_https_and_redirect_boundaries(monkeypatch, tmp_path):
    def fake_urlopen(url, **kwargs):
        return _FakeResponse('http://example.org/pdf', [b'%PDF-fixture'])

    monkeypatch.setattr(openalex.urllib.request, 'urlopen', fake_urlopen)
    output = tmp_path / 'paper.pdf'
    assert not openalex._try_download_url('http://example.org/pdf', str(output))
    assert not openalex._try_download_url('https://example.org/pdf', str(output))
    assert list(tmp_path.iterdir()) == []


WORK = {
    'id': 'https://openalex.org/W123',
    'doi': 'https://doi.org/10.1234/x',
    'display_name': 'A paper',
    'best_oa_location': {'pdf_url': 'https://example.org/blocked.pdf'},
    'primary_location': {'pdf_url': None, 'landing_page_url': 'https://example.org/landing'},
    'locations': [
        {'pdf_url': 'https://example.org/blocked.pdf'},
        {'pdf_url': 'https://example.org/working.pdf'},
    ],
}


def _download(monkeypatch, pdf, api_key, ok, work_id='W123'):
    attempted = []
    monkeypatch.setattr(openalex, 'fetch_with_retry', lambda *a, **kw: WORK)

    def fake_download(url, output):
        attempted.append(url)
        if ok(url):
            Path(output).write_bytes(pdf.read_bytes())
            return True
        return False

    monkeypatch.setattr(openalex, '_try_download_url', fake_download)
    openalex.handle_fetch(argparse.Namespace(ids=[work_id], api_key=api_key))
    return attempted


def _printed(out):
    """The metadata line fetch prints before the text outline."""
    return json.loads(out.split('\n\n', 1)[0])


def test_keyless_download_tries_locations_once_and_reports_served_url(
    monkeypatch, pdf, capsys
):
    attempted = _download(
        monkeypatch, pdf, None, lambda url: url.endswith('working.pdf')
    )
    assert attempted == [
        'https://example.org/blocked.pdf', 'https://example.org/working.pdf',
    ]
    out = capsys.readouterr().out
    folder = podarcis.sources_dir()
    printed = _printed(out)
    assert printed.pop('checked_at')
    assert printed == {
        'id': 'https://openalex.org/W123',
        'doi': 'https://doi.org/10.1234/x',
        'title': 'A paper',
        'publication_year': None,
        'authors': [],
        'pdf_url': 'https://example.org/working.pdf',
        'type': None,
        'is_retracted': False,
        'venue': None,
        'venue_type': None,
        'cited_by_count': None,
        'pdf': str(folder / '10.1234_x.pdf'),
        'text': str(folder / '10.1234_x.md'),
    }
    assert 'Synthetic research workflow test.' in (folder / '10.1234_x.md').read_text(encoding='utf-8')
    assert '## Headings & Figures' in out


def test_download_reuses_the_shared_copy(monkeypatch, pdf, capsys):
    _download(monkeypatch, pdf, None, lambda url: url.endswith('working.pdf'))
    first = _printed(capsys.readouterr().out)
    # A DOI input finds the copy without any request; a W-number needs only the metadata lookup.
    monkeypatch.setattr(openalex, 'fetch_with_retry', lambda *a, **kw: pytest.fail('unexpected request'))
    monkeypatch.setattr(openalex, '_try_download_url', lambda *a: pytest.fail('unexpected download'))
    openalex.handle_fetch(argparse.Namespace(ids=['10.1234/X'], api_key=None))
    assert _printed(capsys.readouterr().out) == first
    assert _download(monkeypatch, pdf, None, lambda url: True) == []
    assert _printed(capsys.readouterr().out) == first
    os.utime(first['pdf'], (0, 0))  # a cache hit marks the paper as used
    openalex.handle_fetch(argparse.Namespace(ids=['10.1234/X'], api_key=None))
    assert os.stat(first['pdf']).st_mtime > time.time() - 60


def test_download_uses_a_supplied_local_pdf(monkeypatch, pdf, capsys):
    monkeypatch.setattr(openalex, 'fetch_with_retry', lambda *a, **kw: WORK)
    monkeypatch.setattr(openalex, '_try_download_url', lambda *a: pytest.fail('unexpected download'))
    openalex.handle_fetch(argparse.Namespace(ids=['W123'], api_key='key', file=str(pdf)))
    printed = _printed(capsys.readouterr().out)
    assert Path(printed['pdf']).read_bytes() == pdf.read_bytes()
    assert Path(printed['pdf']).parent == podarcis.sources_dir()  # where fact-checkers look


def test_download_links_files_under_other_names_of_the_work(monkeypatch, pdf, capsys):
    monkeypatch.setitem(WORK['locations'][1], 'pdf_url', 'https://arxiv.org/pdf/2401.00001')
    _download(monkeypatch, pdf, None, lambda url: url.endswith('2401.00001'))
    folder = podarcis.sources_dir()
    assert (folder / '10.48550_arxiv.2401.00001.md').read_bytes() == (folder / '10.1234_x.md').read_bytes()
    assert (folder / 'w123.pdf').is_file()  # the W-number the call was given


def test_content_server_download_reports_public_oa_url(
    monkeypatch, pdf, capsys
):
    attempted = _download(monkeypatch, pdf, 'key', lambda url: 'content' in url)
    assert len(attempted) == 3
    assert attempted[:2] == [
        'https://example.org/blocked.pdf',
        'https://example.org/working.pdf',
    ]
    assert 'content' in attempted[2]
    assert _printed(capsys.readouterr().out)['pdf_url'] == (
        'https://example.org/blocked.pdf'
    )


def test_download_failure_is_nonzero_and_lists_landing_pages(
    monkeypatch, pdf, caplog
):
    caplog.set_level(logging.INFO)
    with pytest.raises(SystemExit) as error:
        _download(monkeypatch, pdf, None, lambda url: False)
    assert error.value.code == 1
    assert 'https://example.org/landing' in caplog.text


def test_download_of_several_works_prints_a_line_each_and_skips_failures(monkeypatch, pdf, capsys, caplog):
    works = {'W123': WORK, 'W456': None}  # W456: OpenAlex has no record
    monkeypatch.setattr(openalex, 'fetch_with_retry', lambda url, *a, **kw: works[url.rsplit('/', 1)[-1]])
    monkeypatch.setattr(openalex, '_try_download_url', lambda url, out: Path(out).write_bytes(pdf.read_bytes()) > 0)
    with pytest.raises(SystemExit) as error:
        openalex.handle_fetch(argparse.Namespace(ids=['W456', 'W123'], api_key=None))
    assert error.value.code == 1
    lines = capsys.readouterr().out.splitlines()
    assert [json.loads(line)['doi'] for line in lines] == ['https://doi.org/10.1234/x']  # no outline in a batch
    assert 'Could not fetch 1 of 2 works: W456' in caplog.text
    with pytest.raises(ValueError, match='single id'):
        openalex.handle_fetch(argparse.Namespace(ids=['W123', 'W456'], api_key=None, file=str(pdf)))


def test_authenticated_download_does_not_log_key(monkeypatch, caplog):
    def fake_urlopen(url, **kwargs):
        if 'content.openalex.org' not in url:
            raise urllib.error.HTTPError(url, 403, 'Forbidden', {}, None)
        return _FakeResponse(url, [b'%PDF-fixture'])

    monkeypatch.setattr(openalex.urllib.request, 'urlopen', fake_urlopen)
    monkeypatch.setattr(openalex, 'fetch_with_retry', lambda *a, **kw: WORK)
    caplog.set_level(logging.INFO)
    openalex.handle_fetch(argparse.Namespace(ids=['W123'], api_key='secret-test-key'))
    assert 'secret-test-key' not in caplog.text
    assert 'Successfully downloaded' in caplog.text
    assert 'Text extraction failed' in caplog.text  # the fixture is not a real PDF; the download is kept


def test_resolve_and_get_commands(monkeypatch, capsys):
    requests = []

    def fetch(url, **kwargs):
        requests.append(url)
        return SimpleNamespace(json=lambda: {
            'results': [{'id': 'https://openalex.org/A1', 'display_name': 'Ada Lovelace', 'works_count': 10}],
            'id': 'https://openalex.org/W2741809807',
        })

    monkeypatch.setattr(openalex._API_CLIENT, 'fetch', fetch)

    openalex.main(['openalex', 'resolve', 'authors', 'Ada', '--per-page', '200'])
    resolve_out = json.loads(capsys.readouterr().out)
    assert resolve_out == [{'id': 'https://openalex.org/A1', 'display_name': 'Ada Lovelace', 'hint': 10}]
    assert parse_qs(urlsplit(requests[0]).query)['per_page'] == ['100']

    openalex.main(['openalex', 'get', 'works', 'W2741809807', '--select', 'id,title'])
    get_out = json.loads(capsys.readouterr().out)
    assert get_out['id'] == 'https://openalex.org/W2741809807'
    assert urlsplit(requests[1]).path == '/works/W2741809807'
    assert parse_qs(urlsplit(requests[1]).query)['select'] == ['id,title']
    openalex.main(['openalex', 'get', 'works', '10.1234/abc'])  # a bare DOI, as fetch takes it
    assert urlsplit(requests[2]).path == '/works/https://doi.org/10.1234/abc'

    assert openalex._is_valid_entity_id('W2741809807')
    assert openalex._is_valid_entity_id('https://openalex.org/W2741809807')
    assert openalex._is_valid_entity_id('https://doi.org/10.1234/abc')
    assert not openalex._is_valid_entity_id('bad-id')

    with pytest.raises(SystemExit) as err:
        openalex.main(['openalex', 'get', 'works', 'bad-id'])
    assert err.value.code == 1


def test_rate_limit_command(monkeypatch, capsys):
    def fetch(url, **kwargs):
        return SimpleNamespace(
            json=lambda: {'meta': {'notice': 'ok'}},
            headers={
                'X-RateLimit-Limit': '100',
                'X-RateLimit-Remaining': '99',
                'X-RateLimit-Reset': '60',
                'X-RateLimit-Limit-USD': '1.00',
                'X-RateLimit-Remaining-USD': '0.95',
            },
        )

    monkeypatch.setattr(openalex._API_CLIENT, 'fetch', fetch)
    openalex.main(['openalex', '--api-key', 'k', 'rate-limit'])
    out = json.loads(capsys.readouterr().out)
    assert out == {
        'rate_limits': {
            'authenticated': True,
            'x-ratelimit-limit': '100',
            'x-ratelimit-remaining': '99',
            'x-ratelimit-reset': '60',
            'x-ratelimit-limit-usd': '1.00',
            'x-ratelimit-remaining-usd': '0.95',
            'notice': 'ok',
        }
    }


def test_filter_sample_sort_and_group_by(monkeypatch, capsys, caplog):
    requests = []

    def fetch(url, **kwargs):
        requests.append(url)
        return SimpleNamespace(json=lambda: {'results': []})

    monkeypatch.setattr(openalex._API_CLIENT, 'fetch', fetch)

    openalex.main([
        'openalex', 'filter', 'works',
        '--sample', '5', '--seed', '42', '--sort', 'cited_by_count:desc',
    ])
    capsys.readouterr()
    assert '--sort is ignored when --sample is used' in caplog.text
    params_sample = parse_qs(urlsplit(requests[0]).query)
    assert params_sample['sample'] == ['5']
    assert params_sample['seed'] == ['42']
    assert 'sort' not in params_sample
    assert 'per_page' not in params_sample
    assert 'page' not in params_sample

    openalex.main(['openalex', 'filter', 'works', '--group-by', 'publication_year'])
    capsys.readouterr()
    params_group = parse_qs(urlsplit(requests[1]).query)
    assert params_group['group_by'] == ['publication_year']
    assert 'per_page' not in params_group
    assert 'page' not in params_group


def test_transient_retry_succeeds_and_exhausts(monkeypatch):
    monkeypatch.setattr(openalex._API_CLIENT, 'wait', lambda **kwargs: None)
    monkeypatch.setattr(openalex, '_retry_delay_secs', lambda attempt: 0.0)

    attempts = []

    def fetch_recover(url, **kwargs):
        attempts.append(url)
        if len(attempts) == 1:
            raise openalex.http_client.HttpError('Service Unavailable', status_code=503)
        return SimpleNamespace(json=lambda: {'ok': True})

    monkeypatch.setattr(openalex._API_CLIENT, 'fetch', fetch_recover)
    assert openalex.fetch_with_retry(openalex.BASE_URL + '/works', {}, max_retries=2) == {'ok': True}
    assert len(attempts) == 2

    exhaust_attempts = []

    def fetch_fail(url, **kwargs):
        exhaust_attempts.append(url)
        raise openalex.http_client.HttpError('Service Unavailable', status_code=503)

    monkeypatch.setattr(openalex._API_CLIENT, 'fetch', fetch_fail)
    with pytest.raises(SystemExit) as err:
        openalex.fetch_with_retry(openalex.BASE_URL + '/works', {}, max_retries=1)
    assert err.value.code == 1
    assert len(exhaust_attempts) == 2


@pytest.mark.parametrize('bad_id', [
    'A123', 'not-a-doi', 'https://example.com/paper',
    'https://doi.org/not-a-doi', '10.1234',
])
def test_fetch_rejects_invalid_id(tmp_path, bad_id):
    with pytest.raises(ValueError, match='W-number, work URL, DOI, or arXiv URL'):
        openalex.handle_fetch(argparse.Namespace(ids=[bad_id], api_key=None))


@pytest.mark.parametrize('work_input,expected_ref', [
    ('https://doi.org/10.1234/x', 'https://doi.org/10.1234/x'),
    ('http://doi.org/10.1234/x', 'https://doi.org/10.1234/x'),
    ('10.1234/x', 'https://doi.org/10.1234/x'),
    ('https://openalex.org/W123', 'W123'),
])
def test_fetch_accepts_doi_and_openalex_url(monkeypatch, tmp_path, pdf, capsys, work_input, expected_ref):
    requested_urls = []

    def fake_fetch(url, params, api_key=None, exit_on_error=True):
        requested_urls.append(url)
        return {
            'id': 'https://openalex.org/W123',
            'doi': 'https://doi.org/10.1234/x',
            'display_name': 'Paper',
            'publication_year': 2024,
            'authorships': [
                {'author': {'display_name': 'Ada Lovelace'}},
                {'author': {'display_name': 'Alan Turing'}},
            ],
            'best_oa_location': {'pdf_url': 'https://arxiv.org/pdf/2401.00001.pdf'},
            'primary_location': None,
            'locations': [],
        }

    download_urls = []

    def fake_download(url, output_path):
        download_urls.append(url)
        Path(output_path).write_bytes(pdf.read_bytes())
        return True

    monkeypatch.setattr(openalex, 'fetch_with_retry', fake_fetch)
    monkeypatch.setattr(openalex, '_try_download_url', fake_download)
    openalex.handle_fetch(argparse.Namespace(ids=[work_input], api_key='secret-key'))
    assert requested_urls == [f'{openalex.BASE_URL}/works/{expected_ref}']
    assert download_urls == ['https://arxiv.org/pdf/2401.00001.pdf']
    printed = _printed(capsys.readouterr().out)
    assert printed['id'] == 'https://openalex.org/W123'
    assert printed['publication_year'] == 2024
    assert printed['authors'] == ['Ada Lovelace', 'Alan Turing']
    assert printed['pdf_url'] == 'https://arxiv.org/pdf/2401.00001.pdf'


def test_fetch_handles_null_locations_and_concurrent_file_exists(monkeypatch, pdf, capsys):
    work = {
        'id': 'https://openalex.org/W456',
        'doi': 'https://doi.org/10.1234/null-loc',
        'display_name': 'Concurrent Paper',
        'publication_year': 2025,
        'authorships': [],
        'best_oa_location': {'pdf_url': 'https://arxiv.org/pdf/2501.00001.pdf'},
        'primary_location': None,
        'locations': None,
    }
    monkeypatch.setattr(openalex, 'fetch_with_retry', lambda *a, **kw: work)

    def race_download(url, output_path):
        Path(output_path).write_bytes(pdf.read_bytes())
        raise FileExistsError(f'Destination already exists: {output_path}.')

    monkeypatch.setattr(openalex, '_try_download_url', race_download)
    real_link = openalex.os.link

    def race_link(src, dst):
        real_link(src, dst)
        raise FileExistsError(f'Alias already exists: {dst}')

    monkeypatch.setattr(openalex.os, 'link', race_link)
    openalex.handle_fetch(argparse.Namespace(ids=['W456'], api_key=None))
    printed = _printed(capsys.readouterr().out)
    assert printed['doi'] == 'https://doi.org/10.1234/null-loc'
    assert printed['pdf_url'] == 'https://arxiv.org/pdf/2501.00001.pdf'


def test_try_download_url_propagates_os_link_file_exists_error(monkeypatch, tmp_path, pdf):
    output = tmp_path / 'race.pdf'
    monkeypatch.setattr(
        openalex.urllib.request, 'urlopen',
        lambda url, **kwargs: _FakeResponse(url, [pdf.read_bytes()]),
    )
    real_link = openalex.os.link

    def racing_link(src, dst):
        Path(dst).write_bytes(pdf.read_bytes())
        real_link(src, dst)

    monkeypatch.setattr(openalex.os, 'link', racing_link)
    with pytest.raises(FileExistsError):
        openalex._try_download_url('https://example.org/paper.pdf', str(output))


def test_fetch_preserves_existing_pdf_without_json_and_links_wid_alias(monkeypatch, pdf, capsys):
    folder = podarcis.sources_dir()
    key = podarcis.source_key('10.1234/existing')
    existing_pdf = folder / f'{key}.pdf'
    existing_pdf.write_bytes(pdf.read_bytes())

    work = {
        'id': 'https://openalex.org/W789',
        'doi': 'https://doi.org/10.1234/existing',
        'display_name': 'Existing PDF Paper',
        'publication_year': 2025,
        'authorships': [],
        'best_oa_location': {'pdf_url': 'https://example.org/existing.pdf'},
        'primary_location': None,
        'locations': [],
    }
    monkeypatch.setattr(openalex, 'fetch_with_retry', lambda *a, **kw: work)
    monkeypatch.setattr(
        openalex, '_try_download_url',
        lambda *a, **kw: pytest.fail('should not re-download when PDF already exists'),
    )
    openalex.handle_fetch(argparse.Namespace(ids=['10.1234/existing'], api_key=None))
    printed = _printed(capsys.readouterr().out)
    assert printed['pdf_url'] == 'https://example.org/existing.pdf'
    assert (folder / f'{key}.json').is_file()
    assert (folder / f'{key}.md').is_file()
    assert (folder / 'w789.pdf').is_file()
    assert (folder / 'w789.md').is_file()
    assert (folder / 'w789.json').is_file()


def test_download_by_doi_hard_links_files_under_the_openalex_id(monkeypatch, pdf, capsys):
    _download(monkeypatch, pdf, None, lambda url: url.endswith('working.pdf'), work_id='10.1234/x')
    folder = podarcis.sources_dir()
    printed = _printed(capsys.readouterr().out)
    assert printed['pdf'] == str(folder / '10.1234_x.pdf')  # still reported under its DOI name
    for ext in ('pdf', 'md', 'json'):
        main, alias = folder / f'10.1234_x.{ext}', folder / f'w123.{ext}'
        assert alias.is_file()
        assert alias.stat().st_ino == main.stat().st_ino  # hard-linked, not copied
        assert alias.stat().st_nlink >= 2


def test_fetch_caches_retraction_and_publication_metadata(monkeypatch, pdf, capsys, caplog):
    work = {
        'id': 'https://openalex.org/W999',
        'doi': 'https://doi.org/10.1234/retracted',
        'display_name': 'Retracted Study',
        'publication_year': 2021,
        'type': 'article',
        'is_retracted': True,
        'cited_by_count': 42,
        'primary_location': {'source': {'display_name': 'Example Journal', 'type': 'journal'}},
        'authorships': [{'author': {'display_name': 'A. Author'}}],
        'best_oa_location': {'pdf_url': 'https://example.org/retracted.pdf'},
        'locations': [],
    }
    monkeypatch.setattr(openalex, 'fetch_with_retry', lambda *a, **kw: work)
    monkeypatch.setattr(openalex, '_try_download_url', lambda url, dst: Path(dst).write_bytes(pdf.read_bytes()) or True)

    with caplog.at_level(logging.WARNING):
        openalex.handle_fetch(argparse.Namespace(ids=['10.1234/retracted'], api_key=None))

    printed = _printed(capsys.readouterr().out)
    cached = json.loads((podarcis.sources_dir() / '10.1234_retracted.json').read_text(encoding='utf-8'))
    for obj in (printed, cached):
        assert obj['type'] == 'article'
        assert obj['is_retracted'] is True
        assert obj['venue'] == 'Example Journal'
        assert obj['venue_type'] == 'journal'
        assert obj['cited_by_count'] == 42
        assert obj['checked_at']
    assert 'RETRACTED' in caplog.text


def test_refresh_batches_preserves_pdf_url_and_reports_findings(monkeypatch, wiki, capsys):
    folder = podarcis.sources_dir()
    existing_key = podarcis.source_key('10.1234/alpha')
    (folder / f'{existing_key}.json').write_text(json.dumps({
        'id': 'https://openalex.org/W1',
        'doi': 'https://doi.org/10.1234/alpha',
        'title': 'Alpha',
        'publication_year': 2024,
        'authors': [],
        'pdf_url': 'https://saved.example/alpha.pdf',
        'is_retracted': False,
    }), encoding='utf-8')

    batches = []

    def fake_fetch(url, params, **kwargs):
        batches.append(params)
        filt = params['filter']
        if filt.startswith('doi:'):
            dois = filt[4:].split('|')
            results = []
            for d in dois:
                if d == 'https://doi.org/10.1234/alpha':
                    results.append({
                        'id': 'https://openalex.org/W1',
                        'doi': d,
                        'display_name': 'Alpha',
                        'publication_year': 2024,
                        'type': 'article',
                        'is_retracted': True,
                        'cited_by_count': 10,
                        'primary_location': {'source': {'display_name': 'J1', 'type': 'journal'}},
                        'best_oa_location': {'pdf_url': 'https://other.example/alpha.pdf'},
                        'authorships': [],
                    })
                elif d == 'https://doi.org/10.1234/beta':
                    results.append({
                        'id': 'https://openalex.org/W2',
                        'doi': d,
                        'display_name': 'Beta',
                        'publication_year': 2025,
                        'type': 'preprint',
                        'is_retracted': False,
                        'cited_by_count': 0,
                        'primary_location': {'source': {'display_name': 'arXiv', 'type': 'repository'}},
                        'best_oa_location': None,
                        'authorships': [],
                    })
            return {'results': results}
        return {'results': []}

    monkeypatch.setattr(openalex, 'fetch_with_retry', fake_fetch)
    extra_dois = [f'10.5555/item{i}' for i in range(52)]
    openalex.handle_refresh(argparse.Namespace(ids=extra_dois, wiki=str(wiki), api_key=None))

    out = json.loads(capsys.readouterr().out)
    assert len(batches) == 2  # 55 DOIs -> batches of 50 and 5
    assert batches[0]['per_page'] == 50
    assert batches[1]['per_page'] == 5
    assert out['updated'] == 2
    assert [r['doi'] for r in out['retracted']] == ['https://doi.org/10.1234/alpha']
    assert out['retracted'][0]['newly_retracted'] is True
    assert [p['doi'] for p in out['preprints']] == ['https://doi.org/10.1234/beta']
    assert 'https://doi.org/10.48550/arxiv.2401.00001' in out['not_found']

    updated_alpha = json.loads((folder / f'{existing_key}.json').read_text(encoding='utf-8'))
    assert updated_alpha['pdf_url'] == 'https://saved.example/alpha.pdf'
    assert updated_alpha['is_retracted'] is True
    assert updated_alpha['type'] == 'article'


def test_reconstruct_abstract_handles_order_truncation_and_empty():
    assert openalex._reconstruct_abstract(None) is None
    assert openalex._reconstruct_abstract({}) is None
    inv = {'No': [0], 'effect': [1], 'was': [2], 'found': [3, 6], 'in': [4], 'trials': [5]}
    assert openalex._reconstruct_abstract(inv) == 'No effect was found in trials found'
    long_inv = {f'word{i}': [i] for i in range(40)}
    truncated = openalex._reconstruct_abstract(long_inv, max_chars=25)
    assert truncated is not None
    assert truncated.endswith('…')
    assert len(truncated) <= 26


def test_followup_skips_citing_queries_when_uncited(monkeypatch, capsys):
    calls = []

    def fake_fetch(url, params, **kwargs):
        calls.append((url, params))
        return {
            'id': 'https://openalex.org/W500',
            'doi': 'https://doi.org/10.1234/new',
            'display_name': 'Brand New Paper',
            'publication_year': 2026,
            'type': 'article',
            'is_retracted': False,
            'cited_by_count': 0,
        }

    monkeypatch.setattr(openalex, 'fetch_with_retry', fake_fetch)
    openalex.handle_followup(argparse.Namespace(id='10.1234/new', per_page=3, api_key=None))

    assert len(calls) == 1
    out = json.loads(capsys.readouterr().out)
    assert out['reviews_and_corrections'] == []
    assert out['critiques_and_syntheses'] == []
    assert out['work']['cited_by_count'] == 0


def test_followup_queries_reviews_and_critiques_and_deduplicates(monkeypatch, capsys):
    calls = []
    review_work = {
        'id': 'https://openalex.org/W201',
        'doi': 'https://doi.org/10.1234/rev',
        'display_name': 'Meta-analysis of X',
        'publication_year': 2024,
        'type': 'review',
        'is_retracted': False,
        'cited_by_count': 15,
        'primary_location': {'source': {'display_name': 'Lancet'}},
        'best_oa_location': None,
        'abstract_inverted_index': {'No': [0], 'consistent': [1], 'effect.': [2]},
    }
    critique_work = {
        'id': 'https://openalex.org/W202',
        'doi': 'https://doi.org/10.1234/rep',
        'display_name': 'Failed replication of X',
        'publication_year': 2023,
        'type': 'article',
        'is_retracted': False,
        'cited_by_count': 8,
        'primary_location': {'source': {'display_name': 'PLOS One'}},
        'best_oa_location': {'pdf_url': 'https://example.org/rep.pdf'},
        'abstract_inverted_index': {'We': [0], 'failed': [1], 'to': [2], 'reproduce': [3], 'X.': [4]},
    }

    def fake_fetch(url, params, **kwargs):
        calls.append((url, params))
        if url.endswith('/works/https://doi.org/10.1234/orig'):
            return {
                'id': 'https://openalex.org/W100',
                'doi': 'https://doi.org/10.1234/orig',
                'display_name': 'Original Claim',
                'publication_year': 2016,
                'type': 'article',
                'is_retracted': False,
                'cited_by_count': 200,
            }
        if 'type:review|erratum|retraction|letter' in params.get('filter', ''):
            return {'results': [review_work]}
        return {'results': [review_work, critique_work]}

    monkeypatch.setattr(openalex, 'fetch_with_retry', fake_fetch)
    openalex.handle_followup(argparse.Namespace(id='10.1234/orig', per_page=3, api_key=None))

    assert len(calls) == 3
    assert calls[1][1]['filter'] == 'cites:W100,type:review|erratum|retraction|letter'
    assert calls[1][1]['sort'] == 'publication_year:desc'
    assert calls[2][1]['filter'] == 'cites:W100'
    assert 'replication' in calls[2][1]['search']

    out = json.loads(capsys.readouterr().out)
    assert len(out['reviews_and_corrections']) == 1
    assert out['reviews_and_corrections'][0]['pdf_url'] is None
    assert out['reviews_and_corrections'][0]['abstract'] == 'No consistent effect.'
    assert len(out['critiques_and_syntheses']) == 1  # duplicate W201 removed
    assert out['critiques_and_syntheses'][0]['id'] == 'https://openalex.org/W202'
    assert out['critiques_and_syntheses'][0]['pdf_url'] == 'https://example.org/rep.pdf'
    assert out['critiques_and_syntheses'][0]['abstract'] == 'We failed to reproduce X.'
