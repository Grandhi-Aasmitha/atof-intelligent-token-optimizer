# Cloud candidate pilot and measurement verification

## Local startup fix

Stop the old ATOF process you own, pull the branch, then run
python scripts/start_atof.py --port 8080. The launcher now uses
atof.universal:combined_app --factory rather than atof.api:app.
Check http://127.0.0.1:8080/health and /v1/universal/status before
opening /dashboard. Empty clients/activity means registration/invocation
has not yet occurred; it is different from 404. Select Follow latest in history.
Historical candidates remain historical and are not a live connection.

## Measurement contract

Level 1 = local estimated before/after same comparison boundary and fidelity.
Level 2 = correlated adapter emission acknowledgment, not host consumption.
Level 3 = independent evidence of host/model consumption.
Level 4 = matched actual provider usage receipts and quality validation.
A cloud candidate reports only Level 1, actual_provider_tokens_saved=null,
provider_savings_verified=false. No model call is made by the cloud service.

Run python -m atof.verify_features, python -m atof.detection and
python -m atof.phase11_acceptance --output-dir phase11-out. For live Copilot,
approve a synthetic error log (150 heartbeat ok lines and RuntimeError:
database unavailable), enable ATOF, use a new normal Copilot Agent session,
inspect tool calls, /v1/universal/status and /v1/analytics/history?limit=20.
Repeat OFF in a new equivalent conversation. Record actual host usage only
if supported, correlated and authorized. Candidate counts alone cannot
establish total input/output or billed savings.

For controlled owned-model tests run python -m atof.benchmark_cli --provider
synthetic --require-term "Synthetic reply" (one line). Actual approved provider
tests require --provider openai or gemini, --model, --accept-paid-calls, and
the appropriate API credential via approved environment injection. Repeat
AB and BA with synthetic data and quality assertions. Never present these
as native Copilot usage.

## Azure pilot deployment (not provisioned)

Phase 14 adds scoped credential configuration and additional API contracts; see [Phase 14 guide](UNIVERSAL_PHASE_14_CLOUD_API.md). The original shared-token mode is retained for compatible pilot testing.

The Dockerfile deploy/cloud/Dockerfile hosts a minimal separate candidate
service, not the local MCP API or Phase 12 control plane. It accepts only
authenticated explicit evidence (no file paths, no model calls, no metrics
persistence). It assumes a private trusted ingress TLS boundary; do not
expose its plain HTTP container port directly. It is a single shared pilot
credential, not Entra identity, tenant isolation, or production RBAC.
Use an approved source-data policy before transmitting code.

1. Provision approved Azure Container Registry and Container Apps environment
   with private connectivity; configure internal app ingress, HTTPS-only at
   the platform boundary and target port 8080. Restrict access to pilot users.
2. Build via approved pipeline or az acr build --registry YOUR_ACR --image
   atof-cloud:COMMIT --file deploy/cloud/Dockerfile . (one line).
3. Generate a random credential (python -m atof.enterprise generate-credential).
   Store in approved Key Vault; configure Container Apps secret reference and
   managed identity with least privilege. Set ATOF_CLOUD_API_TOKEN from that
   reference, never a Git file or CLI history. Configure registry pull identity.
4. Deploy the immutable image to the app. Validate /health from the approved
   network, authenticated /v1/features and /v1/cloud/optimize, 401 without
   credentials, TLS, no raw request logging, and OFF behavior. Set a minimum
   replica count if required; availability and cost depend on configuration.
5. Build/install updated VSIX and matching IntelliJ Maven ZIP.

VS Code: configure machine setting atof.cloudUrl; run ATOF: Optimize Selection
(Cloud Candidate), enter the approved credential once (VS Code SecretStorage),
select evidence type, and explicitly approve transmission. Forget Cloud
Credential removes the stored entry. This is not normal Copilot interception.
IntelliJ: provision ATOF_CLOUD_URL and ATOF_CLOUD_API_TOKEN into the IDE process
environment through approved secret provisioning, restart the IDE and choose
ATOF: Optimize Selection (Cloud Candidate) from the editor menu. It sends only
the explicitly selected text, with confirmation, and shows a candidate.
Neither command requires local Python for the cloud candidate itself. Both
retain existing local commands. Both are explicit pilots, not automatic
normal-chat cloud integration. No remote MCP endpoint, central cloud analytics,
enterprise SSO, deployed Azure resources or live Copilot provider savings
are claimed. Normal Copilot integration remains separate.

## API check

POST /v1/cloud/optimize with Authorization: Bearer (private credential),
Content-Type: application/json, and task, context, context_type (context,
error_output, test_output, diff, tool_output), ide (api, vscode, intellij),
authorized:true, optimization_enabled:true. Compare the same input with
optimization_enabled:false. The cloud service rejects unknown fields and
likely secrets/injection patterns; detection is heuristic not full DLP.
The API preserves the original workflow on error by returning no candidate.
