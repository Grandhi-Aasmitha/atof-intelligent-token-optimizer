# Phase 15 — Azure deployment pilot

This implements deployment code, not an actual Azure subscription deployment.
It hosts the Phase 14 cloud candidate API, not local MCP or the local dashboard.
No model dispatch, Copilot interception, centralized durable analytics or
provider savings verification is introduced.

## Once-only setup (Azure administrator / DevOps)

1. Approve cost, subscription, dedicated DEV resource group, region, and
   existing VNet with an unused dedicated subnet (at least /27 for workload
   profiles, delegated to Microsoft.App/environments). Confirm routing,
   DNS, approved outbound access to Azure dependencies and build services.
   Register required resource providers. Use a private-network-connected
   Linux build agent with Python 3.11+, Azure CLI, Bicep and containerapp CLI
   extension. Use an isolated agent environment; avoid global pip installs.
2. Create an approved Azure DevOps workload-identity service connection
   (suggested name ATOF-DEV-AZURE). Scope rights to the DEV resource group
   and required VNet/DNS resources. Foundation requires role assignment
   write privileges at ACR and vault plus subnet permissions. Deploy
   requires ACR build/metadata permissions, Container Apps deployment
   and managed identity assignment. Do not grant Owner or subscription-wide
   privileges merely to run the pipeline.
3. Create the pipeline from pipelines/azure-cloud-deploy.yml and a variable
   group named atof-azure-dev. Authorize only this pipeline. Set up the
   atof-dev Azure DevOps environment and approval/check policies. Trigger
   is manual only, no automatic production changes.

Variables (names are examples; use approved values):

| Variable | Purpose |
|---|---|
| ATOF_AZURE_RG | Existing dedicated DEV resource group |
| ATOF_AZURE_LOCATION | Approved region |
| ATOF_ACR_NAME | Globally unique registry name |
| ATOF_VAULT_NAME | Globally unique vault name |
| ATOF_ENV_NAME | Internal Container Apps environment |
| ATOF_IDENTITY_NAME | Dedicated runtime identity |
| ATOF_SUBNET_ID | Existing delegated subnet resource ID |
| ATOF_VNET_ID | Existing VNet resource ID |
| ATOF_LOG_WORKSPACE | Log Analytics workspace name |
| ATOF_APP_NAME | Container App name |
| ATOF_CLIENTS_SECRET_URI | Versioned secret URI, added after foundation |
| ATOF_SMOKE_TOKEN | Secret variable: approved scoped test credential |

Run pipeline with mode=foundation first. This creates ACR, vault, identity,
role assignments, internal environment, Log Analytics and linked private DNS.
No secret values are generated or emitted by the template. ACR Basic and
Key Vault use authenticated public service endpoints for this pilot; they
are not private endpoints. Obtain approval for this network design or use
organization-provisioned private alternatives. The API itself has private
VNet ingress. The linked VNet needs DNS forwarding for peered/on-prem
clients; the deployment agent must resolve and reach its FQDN.

## Provision credentials once

Generate separate random 43-character tokens for smoke and approved clients
using python -m atof.enterprise generate-credential in a secure terminal.
Store the raw tokens securely, never in Git or build output. Use an approved
secret provisioning process to calculate lowercase SHA256 of each token and
write a JSON array to a new Key Vault secret. Example STRUCTURE (placeholders,
not a working credential):

    [{"id":"smoke","sha256":"<64 hex chars>","scopes":["read","optimize","compare"],"expires_at":<future Unix seconds>}]

Add IDE grants with only required scopes; receipt is optional. Use the
versioned secret URI in ATOF_CLIENTS_SECRET_URI and the corresponding raw
smoke token as secret pipeline variable. Allow RBAC propagation before app
deployment. Runtime identity reads Key Vault secret and pulls ACR image;
the service connection does not need plaintext Key Vault secret read rights
for deployment. Rotate by creating a new version and redeploying; no
automatic token rotation in this pilot.

## Deploy and validate

Run the same pipeline with mode=deploy and releaseDigest=build.
The pipeline runs tests, builds the cloud image from the checked-out commit,
resolves its digest, checks the environment is internal/public access
disabled, and deploys by immutable digest. It prints the private HTTPS URL
and digest, then runs the smoke check from the approved agent. No secret
values are printed. The default app is one warm 0.5-vCPU/1-GiB replica,
not HA; this avoids cross-replica in-memory receipt inconsistency.
There may be a short overlap during revision updates. Probes use
/health and /ready. Logs are platform/container logs with access logging
disabled in the application; check no organizational logging layer records
request bodies. Retention is 30 days. Configure budgets/alerts and
approved image scanning before production. CI container build is not
a vulnerability scan.

A successful smoke report checks health, readiness, auth, feature catalog,
feature detection, fidelity, ON/OFF reduction, no provider claim and
separation from the local dashboard/MCP. No paid calls are made. If smoke
fails, the pipeline fails but does not automatically undo deployed resources.
Record the last approved digest and rerun deploy with releaseDigest set to
that digest to roll back application code. Keep the prior digest available
in ACR; this does not restore old credentials, data, or policy. If the
failure is credentials or infrastructure, fix those separately. Review cost
and network policy before reruns; never delete the resource group as rollback.

## Simple user test

From a private-network-connected machine with installed ATOF, inject the
approved smoke token securely into ATOF_SMOKE_TOKEN, then run:

    python -m atof.cloud_smoke --url https://YOUR_PRIVATE_ATOF_FQDN

No manual Python backend startup is required after deployment. This command
is just a client. The existing Phase 13 local dashboard remains a separate
verification tool; Phase 16/17 will simplify cloud-connected IDE workflows,
and Phase 18 centralizes dashboard data.

CI compiles Bicep, checks shell syntax, builds and runs a real local Docker
container with scoped synthetic credentials. CI does not create Azure
resources, validate Azure policies/permissions, or prove private DNS/TLS
reachability. Azure acceptance is pending until the actual pipeline passes
in the approved subscription.
