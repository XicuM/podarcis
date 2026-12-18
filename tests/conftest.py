"""Wiki and PDF fixtures for Podarcis tests."""

import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'scripts'))


@pytest.fixture(autouse=True)
def isolate_user_config(monkeypatch, tmp_path):
    """Keep the developer's ~/.config/podarcis files and wiki skills out of every test (and CLI subprocess)."""
    monkeypatch.setenv('PODARCIS_CONFIG', str(tmp_path / 'user-config.yaml'))
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))  # wiki skill stubs go to ~/.agents/skills
    monkeypatch.setenv('PODARCIS_NO_UPDATE_CHECK', '1')
    monkeypatch.setattr(tempfile, 'tempdir', str(tmp_path))  # the shared sources folder lives in the temp folder


@pytest.fixture
def wiki(tmp_path):
    v = tmp_path / 'wiki'
    v.mkdir(parents=True)
    (v / 'index.md').write_text(
        '---\nokf_version: "0.3"\n---\n\n# Test Wiki\n\n- [Alpha](./alpha.md)\n- [Beta](./beta.md)\n',
        encoding='utf-8',
    )
    (v / 'alpha.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Alpha\n'
        'description: First concept in the wiki.\n'
        '---\n\n# Alpha\n\n'
        'Alpha is a foundational concept.[^s1]\n\n'
        '## Details\n\n'
        'See [Beta](./beta.md#overview) for related material.[^s1]\n\n'
        '[^s1]: Smith (2024) — [DOI](https://doi.org/10.1234/alpha) · [PDF](https://arxiv.org/pdf/2401.00001) (p. 2, full-text)\n',
        encoding='utf-8',
    )
    (v / 'beta.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Beta\n'
        'description: Second concept in the wiki.\n'
        '---\n\n# Beta\n\n'
        'Beta builds on [Alpha](./alpha.md).\n\n'
        '## Overview\n\n'
        'Details about Beta.[^s2]\n\n'
        '[^s2]: Jones (2025) — [Paper](https://doi.org/10.1234/beta) (abstract-only)\n',
        encoding='utf-8',
    )
    return v


@pytest.fixture
def pdf(tmp_path):
    text = b'BT /F1 12 Tf 72 720 Td (Synthetic research workflow test.) Tj ET'
    objects = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        (
            b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] '
            b'/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>'
        ),
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
        b'<< /Length '
        + str(len(text)).encode()
        + b' >>\nstream\n'
        + text
        + b'\nendstream',
    ]
    body = b'%PDF-1.4\n'
    offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(body))
        body += f'{i} 0 obj\n'.encode() + obj + b'\nendobj\n'
    xref = len(body)
    body += b'xref\n0 6\n0000000000 65535 f \n'
    body += b''.join(f'{offset:010d} 00000 n \n'.encode() for offset in offsets[1:])
    body += f'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF'.encode()
    path = tmp_path / 'sample.pdf'
    path.write_bytes(body)
    return path
