import json,uuid
from concurrent.futures import ThreadPoolExecutor
from v081_real import SamplePermit
from medical_vision_api.run_contract import evidence_items

class Connection:
    def __init__(self,row):self.row=row
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def execute(self,*args):return self
    def mappings(self):return self
    def first(self):return self.row
class Engine:
    def __init__(self,row):self.row=row
    def connect(self):return Connection(self.row)

def setup(tmp_path):
    (tmp_path/'real-authorized.json').write_text('{}')
    items=evidence_items([.1,.2,.3,.4,.5]);row={'source_kind':'sample','input_sha256':'approved','is_synthetic':False,'status':'running','current_attempt_id':uuid.uuid4(),'items':items}
    return row,items

def test_same_attempt_consumed_once_even_concurrently_and_after_restart(tmp_path):
    row,items=setup(tmp_path);run=uuid.uuid4()
    def call(_):return SamplePermit(tmp_path,Engine(row),['approved']).consume(run,items)
    with ThreadPoolExecutor(max_workers=8) as pool:assert sum(pool.map(call,range(16)))==1
    assert call(1) is False
    ledger=json.loads((tmp_path/'external-ledger.json').read_text());assert len(ledger)==1 and ledger[0]['image_sent'] is False
    assert (tmp_path/'external-ledger.json').stat().st_mode & 0o777==0o600

def test_unapproved_or_upload_or_different_evidence_denied(tmp_path):
    row,items=setup(tmp_path);run=uuid.uuid4()
    for field,value in [('source_kind','upload'),('input_sha256','other'),('is_synthetic',True),('status','succeeded')]:
        changed={**row,field:value};assert SamplePermit(tmp_path,Engine(changed),['approved']).consume(run,items) is False
    assert SamplePermit(tmp_path,Engine(row),['approved']).consume(run,evidence_items([.6,.2,.3,.4,.5])) is False
    assert not (tmp_path/'external-ledger.json').exists()

def test_no_authorization_file_no_grant(tmp_path):
    row,items=setup(tmp_path);(tmp_path/'real-authorized.json').unlink()
    assert SamplePermit(tmp_path,Engine(row),['approved']).consume(uuid.uuid4(),items) is False
