# Universal Phase 12 – Enterprise deployment pilot

Status: **incremental implementation; single-tenant pilot, not production release.**
Phase 11 baseline b2abcdea06b03f010bc0e6a7b9600afd21391d47:
278 Python tests passed, 32/48 local feature checks, 16 blocked, security scan
workflow passed. Live Copilot and actual provider savings remain unverified.

## Boundaries

The separate enterprise service never mounts the local optimizer, MCP bridge,
dashboard, repository retrieval API or Copilot hooks. It offers a single
administrator credential, distinct generated per-device credentials (30-day
expiry), revocation, revision-checked global policy, bounded audit history and
optional latest metadata snapshots. New policies start OFF with telemetry OFF.
The administrator explicitly enables them. Client credentials cannot read
other devices or mutate policy. No prompt, code, file path, hostname, token
content, model call or billing assertion is accepted by telemetry.

Local runtime remains unchanged unless ATOF_ENTERPRISE_POLICY_FILE is configured.
An opted-in managed runtime requires a valid short lease (120 seconds); central
OFF or absent/expired lease disables optimization on shared policy paths.
Central ON never overrides the user's saved local OFF. Normal host workflow
remains available through its existing fallback. Developer diagnostics remain
isolated from the switch. Revocation and connectivity failure take effect by
lease expiry, not instant recall of prior output. Device and administrator
credentials are not Copilot credentials. Existing local MCP grant rules remain.

This is not tamper-proof endpoint management: the device account can change
its environment or local lease. Enterprise-managed OS provisioning and stronger
signed policy/identity attestation are follow-up work. Use a single service
process and private SQLite volume. TLS must terminate at this service; do not
enable forwarded header trust or publish the local port 8080. Production
SSO/RBAC, tenant isolation, HA storage, ingress rate limits, backup/recovery,
signed deployment, egress policy and full API security remain pending.

## Deploy on a private VM

Use a valid organization-issued server certificate with matching DNS and
trusted CA, provisioned outside Git. Restrict ingress to approved clients.
Set ATOF_ENTERPRISE_ADMIN_TOKEN through an approved secret store. Generate
the credential with python -m atof.enterprise generate-credential; do not
record it in logs or repository files.

    python -m atof.enterprise serve --host 0.0.0.0 --port 8443 --db /data/enterprise.db --cert /tls/server.crt --key /tls/server.key

Optional container from repository root:

    docker build -f deploy/enterprise/Dockerfile -t atof-enterprise:pilot .

Run with one replica, private writable /data owned by UID 10001, read-only
/tls accessible to UID 10001, injected admin secret, and approved firewall.
The Dockerfile is supplied, not a deployed image; verify build and scan it
in the organization's approved registry before use.

## Admin CLI (HTTPS and private credential in process environment)

    python -m atof.enterprise status --url https://atof.example.org:8443 --ca /path/to/ca.pem
    python -m atof.enterprise enroll --url https://atof.example.org:8443 --ca /path/to/ca.pem
    python -m atof.enterprise policy --url https://atof.example.org:8443 --ca /path/to/ca.pem --revision 1 --enabled on --telemetry off

Use actual revision from status. Enrollment prints a private credential once;
deliver it through an approved secret channel. Revoke with:
    
    python -m atof.enterprise revoke --url https://atof.example.org:8443 --ca /path/to/ca.pem --device DEVICE_ID

## Local Windows runtime pilot

Install the existing ATOF runtime and plugins. Set ATOF_ENTERPRISE_DEVICE_TOKEN
in the sync process using your approved credential store; never reuse admin
credentials. Configure the local runtime and all its managed adapters with
the same ATOF_ENTERPRISE_POLICY_FILE environment variable before startup.
For example, in PowerShell use an account-private directory:

    $env:ATOF_ENTERPRISE_POLICY_FILE = "$env:USERPROFILE\.atof\enterprise\lease.json"
    python -m atof.enterprise sync --url https://atof.example.org:8443 --ca C:\approved\ca.pem --lease "$env:ATOF_ENTERPRISE_POLICY_FILE" --watch

Run this foreground sync process under the approved account. Start/restart
the local runtime and IDE from a process environment with the same policy
file path (not the device/admin secret). Existing installed processes must
restart to inherit configuration. For telemetry, explicitly add --telemetry
and enable it centrally. Local analytics must already be enabled.
Reporting snapshots are replaced, not accumulated: they summarize at most
200 retained local records, may include tests, and may overlap over time.
They are device-reported estimates, not independently verified or billable
token savings. Snapshots expire after 24 hours and are purged when telemetry
is disabled or device access revoked. Admin status is JSON, not a new UI.

## Validation

    python -m pytest -q tests/test_enterprise_phase12.py
    python -m pytest -q
    python -m atof.phase11_acceptance --output-dir phase11-out

These tests use simulated HTTPS requests and temporary databases, not a
live certificate handshake, Azure deployment, actual managed Windows policy
propagation or Copilot. No cloud resources are provisioned by this phase.
Existing Maven/IDE packaging is untouched. Before pilot rollout, run TLS,
firewall, device provisioning, storage permissions, policy expiry, restart,
revocation, metadata consent and actual IDE OFF/ON acceptance on a private VM.
