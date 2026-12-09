# Phase 14 — secure reusable cloud API

Reuses the existing FastAPI cloud candidate service and shared optimizer.
No new per-IDE engine or model calls. The local dashboard/MCP launcher stays
unchanged. Phase 13 Verify ATOF remains the local one-click test.

## Routes and permissions

GET /health and /ready: minimal public probes (readiness checks local
control availability and registry, not end-to-end Azure availability).
GET /v1/features, /v1/cloud/capabilities, /v1/policy: read scope.
POST /v1/cloud/detect or /v1/detect: read scope; plan only.
POST /v1/cloud/optimize or /v1/optimize: optimize scope; returns candidate
only when reducing and fidelity-passed.
POST /v1/cloud/compare or /v1/compare: compare scope; two local estimate
arms, no policy bypass, no model calls, no raw payload in response.
POST /v1/delivery/ack and GET /v1/analytics/summary: receipt scope.

The existing IDE clients and shared-token mode continue to work. The
request fields are unchanged plus record_metadata (default false).
Set record_metadata=true to allow a bounded in-memory candidate record
for that client. The same credential can acknowledge local adapter
emission; duplicate acknowledgments are idempotent. No model consumption
or provider savings attestation. Records expire after 10 minutes, are
limited to 2000 per service process, disappear on restart, and cannot
be queried by another client. This is not durable analytics or an audit.
No prompt, evidence, source path, model credentials or output text are
persisted. Incoming text is processed only after explicit authorization;
secret/injection checks are heuristic and not a full DLP system.

## Authentication and deployment

For the existing single shared-token pilot, inject ATOF_CLOUD_API_TOKEN
from a private secret source. For scoped mode instead inject
ATOF_CLOUD_CLIENTS_JSON (not both). It is a JSON array of objects:
id (unique safe identifier), sha256 (lowercase SHA256 of randomly generated
43-character URL-safe credential), scopes (read/optimize/compare/receipt),
expires_at (Unix epoch seconds). Provision credentials out of band;
never commit plaintext credentials. Replace configuration and restart all
instances for revocation/rotation. The shared-token mode has no expiry.
Scopes isolate receipt metadata by credential, not organizational tenancy.

Example for authorized local testing:
    python -m atof.enterprise generate-credential
    # securely inject the generated credential as ATOF_CLOUD_API_TOKEN
    python -m uvicorn atof.cloud_api:create_app --factory --host 127.0.0.1 --port 8082 --no-proxy-headers --no-access-log

Do not expose this HTTP listener directly. Azure private HTTPS ingress
must enforce TLS, network boundaries, distributed rate limits and access
logging without request bodies. Authenticated per-process admission defaults:
120 requests/minute/client and 8 in flight, 256 KiB body, 10s body-read
deadline. These are conservative pilot limits, not load-tested SLOs.
Optimizer execution is bounded by input and concurrency, not a hard
cancellable execution timeout. No public remote filesystem, remote MCP,
structured candidate API, SSE, SSO, database-backed tenants or durable
analytics are introduced. Those require separate authorization and
integration designs. No Azure infrastructure has been deployed here.

## Simple verification

    python -m pytest -q tests/test_cloud_candidate.py tests/test_phase14_cloud.py

Then run the existing Phase 13 dashboard Verify ATOF button for local engine
checks. CI runs both suites; neither calls a real model. All candidate and
comparison results are Level 1 supplied-evidence estimates. Adapter receipt
is a client report, not Level 3. Actual provider usage/cost remains unverified.

Phase 15: deploy approved immutable cloud image via Azure with Key Vault,
managed identities, private HTTPS connectivity, probes and validation.
Phase 16/17: adapt supported IDE integration paths and receipt reporting.
Phase 18: durable centralized telemetry with explicit consent and isolation.
