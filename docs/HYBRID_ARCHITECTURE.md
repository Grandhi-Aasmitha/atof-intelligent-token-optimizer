# Hybrid ATOF architecture
Three adapters share the existing deterministic engine and the final delivery guard:
- Applications: explicit authorized SDK or REST preparation. The ApplicationRuntime owns one approved Responses-format sender, model and identity. ApplicationRequest accepts typed retrieval chunks, factual records or existing OptimizeRequest evidence (one contract per request).
- Codex: approved local Responses gateway, fresh provenance-correlated diagnostic outputs only; unknown or historical envelopes pass unchanged.
- Workspace: supported Copilot native hook result replacement and Copilot/Codex/Claude MCP. The host decides acceptance. Legacy VS Code Local hook contracts do not support the same result replacement as the shared Copilot harness.
The shared Copilot transformed-prompt hook supports a narrow explicit diagnostic prompt with a repeated heartbeat-only log and one final exception. It preserves the task and unknown or host-added content. All preserve original on rejected fidelity, nonreducing wire payload, unsupported capability or disabled policy. No unrestricted native interception. Provider receipts, runtime controls and input estimates are distinct.

## SDK example
```python
from atof.application import ApplicationRequest, ApplicationRuntime
from atof.review_runtime import live_sender
import os
# Explicit paid API consent, approved model and credential. Do not commit secrets.
runtime = ApplicationRuntime(live_sender(os.environ["OPENAI_API_KEY"]),
    "YOUR_APPROVED_MODEL", "your-single-authorized-application",
    supports_prompt_cache=True, supports_output_cap=True)
req = ApplicationRequest(task="Explain database timeout", authorized=True,
    retrieval=[{"id":"required","text":"Database connection timed out"},
        {"id":"optional","text":"Unrelated office supplies "*100,"optional":True,"score":0.01}],
    top_k=1, required_terms=["database","timeout"], output_cap=96)
answer = runtime.dispatch(req, authorized=True)
print(answer["report"], answer["runtime"])
```
Only enable provider controls supported by the selected model. Response cache additionally requires cacheable=True, a stable revision and quality terms, and is only for pure authorized stable queries. Same process/identity only; scope is not shared. On a cache hit no model call is counted, and no input candidate is attributed to delivery. Output caps are controls, not proved savings. Required terms are a limited quality gate, not semantic equivalence.

REST POST /v1/applications/prepare with X-ATOF-Adapter: 1 and authorized=true returns the complete prompt; the caller submits it and owns usage reporting. GET /v1/hybrid/status exposes metadata-only activity per path. Dashboard displays runtime effects separately. No raw evidence, cache entries, credentials or answers are stored in analytics.

## Acceptance
Run python -m pytest -q; python -m atof.review_runtime. Live acceptance requires approved IDE sessions and provider receipts; run matched OFF/ON with identical workload/model/settings and compare complete session usage. All 48 feature definitions remain; runtime-required features not supported by these adapters stay unverified.
