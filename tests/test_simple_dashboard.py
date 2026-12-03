from html.parser import HTMLParser
from fastapi.testclient import TestClient
from atof.api.api import app
from atof.integrations.universal import create_app
from atof.integrations.universal_security import Registry

class Structure(HTMLParser):
    def __init__(self):
        super().__init__();self.ids=[];self.details={}
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if 'id' in a:self.ids.append(a['id'])
        if tag=='details' and 'id' in a:self.details[a['id']]='open' in a

def test_compact_dashboard_keeps_controls_and_report():
    html=TestClient(app).get('/dashboard').text
    structure=Structure();structure.feed(html)
    assert len(structure.ids)==len(set(structure.ids))
    assert {'connections','before','after','removed','percent','control-on','control-off','preferred-ide','preferred-agent','features','features-used','feature-count','feature-list'}.issubset(structure.ids)
    assert structure.details['features'] is False
    assert {'catalog','recorded-usage','hybrid-paths','rows'}.isdisjoint(structure.ids)
    assert 'ATOF Control Center' in html
    assert 'ATOF — Optimization Report' in html

def test_universal_alias_redirects_to_single_dashboard(tmp_path):
    c=TestClient(create_app(Registry(tmp_path/'clients.db')),base_url='http://127.0.0.1:8080',client=('127.0.0.1',5555))
    r=c.get('/universal',follow_redirects=False)
    assert r.status_code==307
    assert r.headers['location']=='/dashboard#connections'
    assert 'no-store' in r.headers['cache-control']
