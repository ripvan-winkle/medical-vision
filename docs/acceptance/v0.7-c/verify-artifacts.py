#!/usr/bin/env python3
"""Compare locally saved, synthetic report exports; requires PyMuPDF (fitz)."""
import hashlib
import json
import re
from pathlib import Path

import fitz

root = Path(__file__).resolve().parents[3]
artifacts = root / 'storage/local/v07-c-accept/artifacts'
marker = re.compile(r'【(?:机器E[1-5]|E[1-5]|备注)-第\d{3}段】')

def body_blocks(page):
    return [block for block in page.get_text('blocks')
            if block[1] > 45 and block[3] < page.rect.height - 45 and block[4].strip()]

for attempt in (1, 2):
    json_path = artifacts / f'frozen-v1-check{attempt}-final.json'
    pdf_path = artifacts / ('frozen-v1-check1-final.pdf' if attempt == 1 else 'frozen-v1-check2.pdf')
    report = json.loads(json_path.read_text())
    pdf = fitz.open(pdf_path)
    contents = '\n'.join(page.get_text(sort=True) for page in pdf)
    json_markers = marker.findall(json.dumps(report, ensure_ascii=False))
    pdf_markers = marker.findall(contents)
    assert len(pdf) == 30
    assert all(abs(page.rect.width - 595) < 2 and abs(page.rect.height - 842) < 2 for page in pdf)
    assert all(body_blocks(page) for page in pdf)
    assert len(json_markers) == 1280 and json_markers == pdf_markers
    assert report['binding']['attemptId'] == f'check-1-{attempt}'
    assert report['check']['status'] == ('failed' if attempt == 1 else 'completed')
    for value in list(report['binding'].values()) + [report['source']['modelVersion'], report['source']['inputSha256'], report['check']['ruleVersion'], '0.123456789012345']:
        assert str(value) in contents, value
    if attempt == 1:
        assert report['check']['errorCode'] == 'synthetic-failure' and 'synthetic-failure' in contents
    else:
        assert report['check']['errorCode'] is None and 'numeric_text_review' in contents
    for file in (json_path, pdf_path):
        print(file.name, hashlib.sha256(file.read_bytes()).hexdigest())
    print(f'attempt {attempt}: 30 A4 pages; 1280 ordered markers; selected fields match')

# Repair regression: do not mistake Chrome's running header/footer for body.
# 45 points is inside the 14 mm report page margin for this saved evidence.
def normalized(value):
    return re.sub(r'\s+', '', str(value))

old_pdf = fitz.open(artifacts.parent / 'real-backend/c-real-v2-check1.pdf')
assert not body_blocks(old_pdf[-1]), 'Historical regression reproduction no longer matches'

real_dir = artifacts.parent / 'real-backend'
real_json = json.loads((real_dir / 'c-fixed-v2-check1.json').read_text())
assert real_json == json.loads((real_dir / 'c-real-v2-check1.json').read_text())
for json_path, pdf_path, long_report in [
    (real_dir / 'c-fixed-v2-check1.json', real_dir / 'c-fixed-v2-check1.pdf', False),
    (artifacts / 'c-fixed-long-check2.json', artifacts / 'c-fixed-long-check2.pdf', True),
]:
    report = json.loads(json_path.read_text())
    pdf = fitz.open(pdf_path)
    counts = [len(body_blocks(page)) for page in pdf]
    assert all(counts), f'Page without report body: {counts}'
    assert all(abs(page.rect.width - 595) < 2 and abs(page.rect.height - 842) < 2 for page in pdf)
    pdf_text = '\n'.join(page.get_text(clip=fitz.Rect(0, 45, page.rect.width, page.rect.height - 45), sort=True) for page in pdf)
    flat_text = normalized(pdf_text)
    for value in list(report['binding'].values()) + [report['revision']['savedAt'], report['source']['label'], report['source']['kind'], report['source']['modelVersion'], report['source']['preprocessingVersion'], report['source']['inputSha256'], report['source']['savedSha256'], report['note'], report['check']['ruleVersion'], report['check']['coverage']] + report['limitations']:
        assert normalized(value) in flat_text, value
    for item in report['items']:
        for key in ('reference', 'label', 'originalText', 'humanText', 'opinion'):
            assert normalized(item[key]) in flat_text, (item['reference'], key)
        value = item['score']['value']
        assert normalized('缺失' if value is None else value) in flat_text
    if long_report:
        expected = marker.findall(json.dumps(report, ensure_ascii=False))
        assert len(expected) == 1280 and expected == marker.findall(pdf_text)
    else:
        assert report['check']['status'] == 'queued' and '等待' in pdf_text
        assert [item['score']['value'] for item in report['items']] == [0.123456789, 0.234567891, None, 0.456789123, 0.567891234]
    for file in (json_path, pdf_path):
        print(file.name, hashlib.sha256(file.read_bytes()).hexdigest())
    print(f'{pdf_path.name}: A4; report body blocks per page {counts}; bindings and content checked')
