#!/usr/bin/env python3
"""Verify this B synthetic evidence pair, including Chrome header-only pages."""
import hashlib
import json
import re
from pathlib import Path
import fitz

root = Path(__file__).resolve().parents[3] / 'storage/local/v08-b/evidence'
def normal(value):
    return re.sub(r'\s+', '', str(value))
def body_blocks(page):
    # Specific to these A4 Chrome artifacts, whose 14mm print margin keeps
    # body text between these limits; browser header/footer lie outside.
    return [b for b in page.get_text('blocks') if b[1] > 40 and b[3] < page.rect.height - 40 and b[4].strip()]

old = fitz.open(root / 'v1-short.pdf')
assert len(old) == 3 and not body_blocks(old[-1]), 'Original defect not reproduced'
for base in ('v1-short', 'v2-long'):
    old_json = json.loads((root / f'{base}.json').read_text())
    json_path = root / f'{base}-fixed.json'
    pdf_path = root / f'{base}-fixed.pdf'
    report = json.loads(json_path.read_text())
    assert report == old_json
    doc = fitz.open(pdf_path)
    assert all(abs(p.rect.width - 595) < 2 and abs(p.rect.height - 842) < 2 for p in doc)
    counts = [len(body_blocks(page)) for page in doc]
    assert all(counts), f'Page has no report body: {counts}'
    text = normal(''.join(p.get_text(clip=fitz.Rect(0, 40, p.rect.width, p.rect.height-40), sort=True) for p in doc))
    values = list(report['binding'].values()) + [report['revision']['savedAt'], report['source']['label'], report['source']['modelVersion'], report['source']['preprocessingVersion'], report['source']['inputSha256'], report['source']['savedSha256'], report['note'], report['check']['ruleVersion'], report['check']['coverage']] + report['limitations']
    for value in values:
        assert normal(value) in text, f'Missing field: {str(value)[:50]}'
    for item in report['items']:
        for value in (item['reference'], item['label'], item['originalText'], item['humanText'], item['opinion'], '缺失' if item['score']['value'] is None else item['score']['value']):
            assert normal(value) in text, f'Missing item: {str(value)[:50]}'
    assert report['check']['status'] == 'completed' and '已完成' in text
    if base == 'v2-long':
        assert re.findall(r'【长文-(\d{3})】', text) == [f'{i:03}' for i in range(1, 161)]
    for path in (json_path, pdf_path):
        print(path.name, hashlib.sha256(path.read_bytes()).hexdigest())
    print(base, 'A4 pages:', len(doc), 'body blocks:', counts)
