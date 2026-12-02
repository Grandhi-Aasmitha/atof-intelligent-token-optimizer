from html.parser import HTMLParser
from fastapi.testclient import TestClient
from atof.api import app
from atof.universal import create_app
from atof.universal_security import Registry

class Structure(HTMLParser):
    def __init__(self):
        super().__init__();self.ids=[];self.details={}
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if 'id' in a:self.ids.append(a['id'])
        if tag=='details' and 'id' in a:self.details[a['id']]='open' in a

def test_compact_dashboard_keeps_diagnostics():
    html=TestClient(app).get('/dashboard').text
    structure=Structure();structure.feed(html)
    assert len(structure.ids)==len(set(structure.ids))
    assert {'connections','ide-vscode','ide-intellij','universal-events','before','after','removed','percent','applied','control-on','control-off','catalog','recorded-usage','hybrid-paths','rows'}.issubset(structure.ids)
    assert structure.details['advanced-panel'] is False
    assert structure.details['request-history'] is False
    assert '/v1/universal/status' in html
    assert 'No Copilot activity yet' in html
    assert '/v1/control/enabled' in html

def test_universal_alias_redirects_to_single_dashboard(tmp_path):
    c=TestClient(create_app(Registry(tmp_path/'clients.db')),base_url='http://127.0.0.1:8080',client=('127.0.0.1',5555))
    r=c.get('/universal',follow_redirects=False)
    assert r.status_code==307
    assert r.headers['location']=='/dashboard#connections'
    assert 'no-store' in r.headers['cache-control']
