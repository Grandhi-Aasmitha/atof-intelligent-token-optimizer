# Phase 8 — Optimized context delivery (0.17.0)

The existing engine and fidelity/reduction/ON-OFF gates remain authoritative.
No second optimizer, external AI request or private Copilot API is introduced.

## Delivery boundaries

1. The adapter receives eligible evidence via the approved VS Code hook or
   authenticated MCP tool call. Unsupported, unsafe and OFF requests retain
   the existing fallback.
2. The engine generates a reducing candidate and the final delivery guard
   measures the actual compared wire payload. A server record is not proof
   the client received it.
3. For a recorded positive Copilot candidate, the server creates a random,
   five-minute request-scoped challenge. Only its digest and bounded metadata
   are persisted. The native hook receives it outside the hook output; MCP
   receives it in local HTTP headers outside the JSON-RPC result.
4. The supported adapter validates the reply and writes and flushes the
   original protocol envelope to stdout. Only afterwards does it acknowledge
   the request. This is a client-reported local output emission, not proof
   that Copilot read, accepted, or used the output. ACKs are idempotent,
   scoped to the request and channel, and MCP also requires the same grant.
   No retry of model requests. Receipt failures do not block the optimized
   output. Old/direct HTTP clients have no emission acknowledgement.
5. The dashboard distinguishes prepared from locally emitted output.
   IntelliJ's client activity also reports the scoped MCP delivery stage.
   No challenge, raw evidence or prompt is added to history or model output.
   A maximum of 2,000 receipt rows is retained; expired unacknowledged rows
   are cleared on issuance. Analytics OFF means no delivery receipt.

## Validation

Run python -m pytest -q. Tests exercise real local HTTP and stdio bridge
boundaries, stdout flush failure, wrong grant/challenge, expiry, duplicate
acknowledgement, analytics OFF and the native hook subprocess. They simulate
host payloads; they do not prove live Copilot model consumption. The existing
MCP activity event candidate_returned is a server-side event for compatibility.

After installing matching 0.17.0 packages, run a normal eligible Copilot
request. Inspect GET /v1/analytics/history?limit=20 for delivery_stage,
handoff_emitted_at, native_session_ref and native_turn_ref if supplied.
For IntelliJ use GET /v1/universal/clients/{client_id}/activity. A
server_candidate_prepared record means handoff is not confirmed;
adapter_output_emitted means only local emission was reported.

Do not interpret candidate estimates or emission receipts as billed savings.
Model consumption and verified provider savings remain false until an
independent, supported host/provider correlation and matched usage evidence
are available. Direct HTTP MCP clients cannot provide this stdio receipt
unless they implement the authenticated acknowledgement contract.
