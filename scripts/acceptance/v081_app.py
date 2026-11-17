"""Isolated review assembly. No external inference, fixture hashes only."""
import hashlib
import json
import os
from pathlib import Path
from medical_vision_api import research, main
from medical_vision_api.cv_adapter import CVUnavailable
from v081_fixtures import check_runtime


def create_fixture():
    root=Path(os.environ['VISION_REVIEW_ROOT'])
    check_runtime(root)
    allowed=set(json.loads((root/'synthetic-hashes.json').read_text()))
    original=research.is_test_input
    research.is_test_input=lambda row: original(row) or row['input_sha256'] in allowed
    # Unknown uploads must not silently enter a synthetic or external chain.
    def unavailable(row): raise CVUnavailable('not_configured_for_local_review')
    real = os.environ.get('VISION_REVIEW_REAL') == '1'
    if real:
        cfg=json.loads((root/'real-config.json').read_text()); approved=set(cfg['sample_hashes']); original_cv=research.run_cv
        def gated_cv(row):
            if row['source_kind']!='sample' or row['input_sha256'] not in approved:raise CVUnavailable('not_authorized_sample')
            return original_cv(row)
        research.run_cv=gated_cv
    else:research.run_cv=unavailable
    original_stage=research.run_stage
    def stage(name,row,prior,**kwargs):
        if research.is_test_input(row):kwargs['explanation_service']=None
        return original_stage(name,row,prior,**kwargs)
    research.run_stage=stage
    original_check=main.check_work
    def check(engine,work):
        flag=root/'faults/version-check-fail'
        if flag.exists():
            flag.unlink()
            raise RuntimeError('synthetic_test_failure')
        return original_check(engine,work)
    main.check_work=check
    app=main.create_app()
    if real:
        from sqlalchemy import create_engine
        from v081_real import service
        # The assembly-owned engine is used only for a read-only grant check.
        permit_engine=create_engine(os.environ['VISION_DATABASE_URL'])
        app.state.explanation_service=service(root,permit_engine)
    return app
