"""Vault and PDF fixtures for Podarcis tests."""

import pytest


@pytest.fixture
def vault(tmp_path):
    v = tmp_path / 'vault'
    wiki = v / 'wiki'
    wiki.mkdir(parents=True)
    (wiki / 'index.md').write_text(
        '# Test Wiki\n\n- [Alpha](./alpha.md)\n- [Beta](./beta.md)\n',
        encoding='utf-8',
    )
    (wiki / 'alpha.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Alpha\n'
        'description: First concept in the vault.\n'
        '---\n\n'
        'Alpha is a foundational concept.[^s1]\n\n'
        '## Details\n\n'
        'See [Beta](./beta.md#overview) for related material.[^s1]\n\n'
        '[^s1]: Smith (2024) — [Paper](https://doi.org/10.1234/alpha) (p. 2, full-text)\n',
        encoding='utf-8',
    )
    (wiki / 'beta.md').write_text(
        '---\n'
        'type: concept\n'
        'title: Beta\n'
        'description: Second concept in the vault.\n'
        '---\n\n'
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
