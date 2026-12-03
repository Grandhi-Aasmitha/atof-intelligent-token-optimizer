import json
import os
from pathlib import Path
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from atof.integrations.universal import create_app
from atof.integrations.universal_security import Registry, normalize
from atof.integrations.universal_cli import configuration

class ControlledEngine:
    """Only validates transport, scope and delivery mechanics; not ATOF engine."""
    active=True
    calls=0
    def enabled(self):return self.active
    def optimize(self,task,kind,files):
        self.calls+=1
        source=files[0]['content']
        return {'text':source.splitlines()[-1],'request_id':str(uuid4()),'before':100,'after':10,'features':['coding.error_context'],'reason':'fixture','accepted':True}

@pytest.fixture
def env(tmp_path):
    workspace=tmp_path/'project';workspace.mkdir()
    (workspace/'application.log').write_text('heartbeat ok\n'*150+'RuntimeError: database unavailable')
    (workspace/'other.log').write_text('not approved')
    (workspace/'secret.txt').write_text('not approved')
    (workspace/'service.py').write_text('def service(): return 1')
    (workspace/'sensitive.log').write_text('password=sample_private_value')
    registry=Registry(tmp_path/'private'/'clients.db')
    token=registry.approve('vs','vscode',workspace,['application.log','sensitive.log','service.py'])
    jet=registry.approve('ij','intellij',workspace,['application.log'])
    engine=ControlledEngine()
    client=TestClient(create_app(registry,engine),base_url='http://127.0.0.1:8081',client=('127.0.0.1',50500))
    headers=lambda key:{'Authorization':'Bearer '+key,'Accept':'application/json, text/event-stream','MCP-Protocol-Version':'2025-11-25'}
    def rpc(method,params=None,*,key=token,extra=None,notification=False):
        body={'jsonrpc':'2.0','method':method,'params':params or {}}
        if not notification:body['id']=1
        return client.post('/mcp',json=body,headers={**headers(key),**(extra or {})})
    return workspace,registry,engine,client,rpc,token,jet,headers

def call(rpc,paths,**kwargs):
    return rpc('tools/call',{'name':'atof_read_context','arguments':{'task':'Explain the error','kind':'error_output','paths':paths}},**kwargs)

def test_two_clients_one_endpoint(env):
    root,reg,engine,c,rpc,token,jet,headers=env
    for key in (token,jet):
        assert rpc('initialize',{'protocolVersion':'2025-11-25'},key=key).json()['result']['protocolVersion']=='2025-11-25'
        assert rpc('notifications/initialized',key=key,notification=True).status_code==202
        assert len(rpc('tools/list',key=key).json()['result']['tools'])==2
        outcome=call(rpc,['application.log'],key=key).json()['result']
        assert not outcome['isError'] and outcome['content'][0]['text']=='RuntimeError: database unavailable'
    assert engine.calls==2
    data=c.get('/v1/universal/status').json()
    assert {a['client_id'] for a in data['activity'] if a['event']=='candidate_returned'}=={'vs','ij'}
    assert not data['provider_savings_verified']
    assert 'database unavailable' not in json.dumps(data) and token not in json.dumps(data)
    assert token.encode() not in reg.path.read_bytes()

def test_auth_origin_protocol_and_revoke(env):
    root,reg,engine,c,rpc,token,jet,headers=env
    assert c.post('/mcp',json={}).status_code==401
    assert rpc('ping',key='x'*43).status_code==401
    assert rpc('ping',extra={'Origin':'https://untrusted.example'}).status_code==403
    assert rpc('ping',extra={'Host':'evil.example'}).status_code==403
    assert rpc('ping',extra={'MCP-Protocol-Version':'invalid'}).status_code==400
    assert rpc('ping',extra={'Accept':'application/json'}).status_code==406
    assert c.get('/mcp',headers=headers(token)).status_code==405
    assert c.post('/mcp',headers={**headers(token),'Content-Type':'application/json'},content=b'x'*64001).status_code==413
    assert reg.revoke('vs')
    assert rpc('ping').status_code==401 and rpc('ping',key=jet).status_code==200
    assert engine.calls==0

def test_scope_off_and_secret(env):
    root,reg,engine,c,rpc,token,jet,headers=env
    for p in ['../other.log','other.log','secret.txt','sensitive.log','C:\\temp\\file.log']:
        assert call(rpc,[p]).json()['result']['isError']
    assert call(rpc,['sensitive.log'],key=jet).json()['result']['isError']
    engine.active=False
    answer=call(rpc,['application.log']).json()['result']['content'][0]['text']
    assert 'OFF' in answer and engine.calls==0
    engine.active=True
    assert rpc('tools/call',{'name':'atof_read_context','arguments':{'task':'test','paths':['application.log']}},notification=True).status_code==202
    assert engine.calls==0

def test_path_replacement_and_hardlinks(env,tmp_path):
    root,reg,engine,c,rpc,token,jet,headers=env
    target=tmp_path/'outside.log';target.write_text('outside')
    (root/'application.log').unlink()
    try:(root/'application.log').symlink_to(target)
    except OSError:pytest.skip('Symlink privileges unavailable')
    assert call(rpc,['application.log']).json()['result']['isError']
    (root/'application.log').unlink()
    try:os.link(target,root/'application.log')
    except OSError:pytest.skip('Hardlinks unavailable')
    assert call(rpc,['application.log']).json()['result']['isError']
    assert engine.calls==0

def test_client_config(env):
    shared=configuration('vscode','vs',shared=True)
    legacy=configuration('vscode','vs')
    ij=configuration('intellij','ij')
    assert shared['mcpServers']['atof-vs']['url']==ij['servers']['atof-ij']['url']==legacy['servers']['atof-vs']['url']
    assert 'ATOF_MCP_TOKEN_' in shared['mcpServers']['atof-vs']['headers']['Authorization']
    assert ij['servers']['atof-ij']['requestInit']['headers']['Authorization']=='Bearer REPLACE_WITH_ATOF_LOCAL_TOKEN'
    assert legacy['inputs'][0]['password'] is True

@pytest.mark.parametrize('name',['../a.py','C:/a.py','/a.py','folder/.env','folder/token.txt','a.txt:stream','CON.txt','a.exe','a.py '])
def test_path_policy(name):
    with pytest.raises(ValueError):normalize(name)
