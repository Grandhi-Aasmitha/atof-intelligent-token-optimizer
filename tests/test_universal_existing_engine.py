"""Run on the complete ATOF checkout; skip only when the base source is absent."""
import importlib.util
import pytest
from fastapi.testclient import TestClient
from atof.integrations.universal import create_app
from atof.integrations.universal_security import Registry

@pytest.mark.skipif(importlib.util.find_spec('atof.service') is None,reason='Base ATOF checkout not present in overlay-only environment')
def test_existing_engine_through_http(tmp_path,monkeypatch):
    from atof.telemetry.analytics import history
    from atof.authentication.control import set_enabled
    monkeypatch.setenv('ATOF_CONTROL_DB',str(tmp_path/'control.db'))
    monkeypatch.setenv('ATOF_ANALYTICS_DB',str(tmp_path/'analytics.db'))
    monkeypatch.setenv('ATOF_ANALYTICS_ENABLED','1')
    root=tmp_path/'project';root.mkdir()
    raw='heartbeat ok\n'*150+'RuntimeError: database unavailable'
    (root/'application.log').write_text(raw)
    reg=Registry(tmp_path/'clients.db');token=reg.approve('vs','vscode',root,['application.log'])
    client=TestClient(create_app(reg),base_url='http://127.0.0.1:8081',client=('127.0.0.1',5555))
    headers={'Authorization':'Bearer '+token,'Accept':'application/json, text/event-stream','MCP-Protocol-Version':'2025-11-25'}
    body={'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'atof_read_context','arguments':{'task':'Analyze error diagnostics','kind':'error_output','paths':['application.log']}}}
    response=client.post('/mcp',json=body,headers=headers).json()['result']
    assert not response['isError']
    reduced=response['content'][0]['text']
    assert len(reduced)<len(raw) and 'RuntimeError: database unavailable' in reduced
    record=history()['records'][0]
    assert record['delivery_status']=='mcp_tool_result_returned' and record['reduction_estimate']>0
    assert 'coding.error_context' in [f['id'] for f in record['features']]
    set_enabled(False)
    assert 'OFF' in client.post('/mcp',json=body,headers=headers).json()['result']['content'][0]['text']
    assert len(history()['records'])==1
