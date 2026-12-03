from fastapi.testclient import TestClient
from atof.api.api import app, DASHBOARD_REVISION


def test_observation_does_not_hide_latest_reducing_candidate():
    import json
    import re
    import shutil
    import subprocess
    from pathlib import Path
    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("Node is required to exercise the dashboard JavaScript")
    html = (Path(__file__).resolve().parents[1] / "src" / "atof" / "ui" / "dashboard.html").read_text(encoding="utf-8")
    function = re.search(r"function defaultReport\(state\)\{.*?\n\}", html, re.S).group()
    observed = {"request_id": "observation", "native_event": "postToolUse",
                "delivery_status": "observed_only", "source_kind": "agent_tool"}
    candidate = {"request_id": "candidate", "source_kind": "agent_tool",
                 "delivery_status": "payload_returned_to_client", "reduction_estimate": 25, "after_estimate": 100}
    test_record = {**candidate, "request_id": "test", "source_kind": "developer_test"}
    latest_request = {**candidate, "request_id": "latest", "reduction_estimate": None, "after_estimate": None}
    cases = [
        ({"latest": observed, "history": [observed, test_record, candidate]}, "candidate"),
        ({"latest": observed, "history": [observed, test_record]}, "observation"),
        ({"latest": latest_request, "history": [latest_request, candidate]}, "latest"),
        ({"latest": None, "history": []}, None),
    ]
    script = function + "\nconst cases = " + json.dumps(cases) + ";\n" + """
for (const [state, expected] of cases) {
    if ((defaultReport(state)?.request_id ?? null) !== expected) process.exit(1);
}
"""
    subprocess.run([node, "-e", script], check=True)


def test_dashboard_revision_and_cache():
    client = TestClient(app)
    page = client.get('/dashboard')
    assert page.status_code == 200
    assert page.headers['X-ATOF-Dashboard-Revision'] == DASHBOARD_REVISION
    assert 'no-store' in page.headers['Cache-Control']
    assert client.get('/health').json()['dashboard_revision'] == DASHBOARD_REVISION
    assert f'content="{DASHBOARD_REVISION}"' in page.text
    for text in ('Test an optimization request', 'Manual optimization test',
                 'Authorized evidence type', 'id="task"', 'id="evidence"'):
        assert text not in page.text
    assert 'ATOF — Optimization Report' in page.text
    for text in ('ATOF Control Center', 'Original estimated tokens', 'Optimized estimated tokens',
                 'Estimated tokens saved', 'Reduction', 'Integration details'):
        assert text in page.text
    for text in ('Hybrid integration paths', 'Five-feature review test',
                 'Recorded model usage', 'Request history and comparison', 'Developer diagnostics'):
        assert text not in page.text


def test_feature_catalog_renders_used_status():
    import json
    import re
    import shutil
    import subprocess
    from pathlib import Path
    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("Node is required to exercise the dashboard JavaScript")
    html = (Path(__file__).resolve().parents[1] / "src" / "atof" / "ui" / "dashboard.html").read_text(encoding="utf-8")
    function = re.search(r"function renderFeatures\(features\)\{.*?\n\}", html, re.S).group()
    from atof.core.registry import FeatureRegistry
    features = [{"id": f.id, "name": f.name, "used": f.id == "coding.error_context",
                 "state": "used" if f.id == "coding.error_context" else "planned"}
                for f in FeatureRegistry().all()]
    script = """
class Element {
  constructor(){this.children=[];this.textContent='';this.className='';this.dataset={};this.open=false}
  replaceChildren(){this.children=[]}
  append(...items){this.children.push(...items)}
  querySelectorAll(){return this.children.filter(child=>child.dataset.category)}
}
const nodes={'feature-list':new Element(),'feature-count':new Element(),'features-used':new Element(),'category-counts':new Element()};
const $=id=>nodes[id];
const document={createElement:()=>new Element()};
let featureSignature=null,openFeatureGroups=new Set();
""" + function + "\nrenderFeatures(" + json.dumps(features) + ");\n" + """
if(nodes['feature-count'].textContent !== '1 used · 48 total') process.exit(1);
if(nodes['features-used'].textContent !== 'Error Context Optimizer') process.exit(5);
const groups=nodes['feature-list'].children;
if(groups.length !== 7 || groups.map(g=>g.children[1].children.length).join(',') !== '10,6,6,6,8,4,8') process.exit(2);
if(groups.some(g=>g.open) || !groups[3].children[0].textContent.includes('1 used in this report') || !groups[0].children[0].textContent.includes('0 used in this report')) process.exit(10);
const used=groups[3].children[1].children[5];
if(used.className !== 'used' || used.children[1].textContent !== 'Used in this report') process.exit(3);
if(!groups[6].children[0].textContent.startsWith('G. Advanced Context Engineering — 8 additional features') || groups[6].children[1].start !== 41) process.exit(7);
if(!groups[6].children[1].children[0].children[1].textContent.includes('Compresses long conversations')) process.exit(8);
if(nodes['category-counts'].children.length !== 8 || nodes['category-counts'].children[7].children[1].textContent !== 48) process.exit(9);
groups[3].open=true;
const changed = """ + json.dumps(features) + """;
renderFeatures(changed);
if(nodes['feature-list'].children[3] !== groups[3]) process.exit(11);
changed[0].used=true;changed[0].state='used';
renderFeatures(changed);
if(!nodes['feature-list'].children[3].open || nodes['feature-list'].children[0].open || !nodes['feature-list'].children[0].children[0].textContent.includes('1 used in this report')) process.exit(12);
renderFeatures(null);
if(nodes['feature-count'].textContent !== 'Unavailable') process.exit(4);
if(nodes['features-used'].textContent !== 'Unavailable') process.exit(6);
renderFeatures(changed);
if(!nodes['feature-list'].children[3].open) process.exit(13);
"""
    subprocess.run([node, "-e", script], check=True)


def test_launcher_detects_wrong_checkout_and_busy_port(tmp_path, monkeypatch):
    import importlib.util
    import socket
    from pathlib import Path
    import pytest

    source = Path(__file__).resolve().parents[1] / 'scripts' / 'start_atof.py'
    spec = importlib.util.spec_from_file_location('atof_launcher_test', source)
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    assert launcher.validate_dashboard_source().is_file()
    monkeypatch.setattr(launcher, 'ROOT', tmp_path)
    old = tmp_path / 'src' / 'atof' / 'ui' / 'dashboard.html'
    old.parent.mkdir(parents=True)
    old.write_text('Test an optimization request', encoding='utf-8')
    with pytest.raises(RuntimeError, match='Wrong dashboard revision'):
        launcher.validate_dashboard_source()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(('127.0.0.1', 0))
        listener.listen(1)
        with pytest.raises(RuntimeError, match='already in use or unavailable'):
            launcher.require_free_port(listener.getsockname()[1])
