from contextlib import closing
from fastapi.testclient import TestClient
from atof.integrations.universal import create_app
from atof.integrations.universal_security import Registry, Grant
from pathlib import Path

def test_empty_usage_not_zero(tmp_path):
    r=Registry(tmp_path/'registry.db')
    result=r.usage()
    assert result['latest'] is None
    assert result['windows']['five_hours']['saved'] is None
    assert not result['provider_quota_available']
    assert not result['provider_savings_verified']

def test_retained_windows_and_no_nonreducing_events(tmp_path):
    r=Registry(tmp_path/'registry.db')
    g=Grant('fixture','vscode',Path('.'),(),())
    for before,after,age,event in [(100,50,'-1 hour','candidate_returned'),(200,100,'-1 day','candidate_returned'),(900,10,'-8 days','candidate_returned'),(100,100,'-1 hour','original_returned'),(10,20,'-1 hour','candidate_returned')]:
        r.event(g,event,before=before,after=after,features=['coding.error_context'])
        with closing(r.connect()) as db,db:
            db.execute("UPDATE activity SET at=datetime('now',?) WHERE id=(SELECT max(id) FROM activity)",(age,))
    result=r.usage()
    assert result['windows']['five_hours']['saved']==50
    assert result['windows']['seven_days']['saved']==150
    assert result['windows']['seven_days']['requests']==2
    assert result['retained_events']==5
    assert result['latest']['saved']==890 # most recently recorded valid candidate, independent of artificial clock change
    c=TestClient(create_app(r),base_url='http://127.0.0.1:8080',client=('127.0.0.1',5555))
    assert c.get('/v1/universal/usage').json()['windows']['seven_days']['saved']==150
    assert c.get('/v1/universal/usage',headers={'Origin':'https://example.org'}).status_code==403
