#!/usr/bin/env bash
set -euo pipefail
# Run from approved AzureCLI@2 task on a network-connected agent. Never xtrace.
cd "$(dirname "$0")/../.."

need() { local var="$1"; if [[ -z "${!var:-}" ]]; then echo "Missing required configuration: $var" >&2; exit 2; fi; }
for var in ATOF_AZURE_RG ATOF_AZURE_LOCATION ATOF_ACR_NAME ATOF_VAULT_NAME ATOF_ENV_NAME ATOF_IDENTITY_NAME; do need "$var"; done
az group show --name "$ATOF_AZURE_RG" --output none

if [[ "${ATOF_DEPLOY_MODE:-}" == "foundation" ]]; then
  for var in ATOF_SUBNET_ID ATOF_VNET_ID ATOF_LOG_WORKSPACE; do need "$var"; done
  if [[ "$ATOF_SUBNET_ID" != "$ATOF_VNET_ID"/subnets/* ]]; then
    echo "Subnet must belong to approved VNet" >&2; exit 2
  fi
  az deployment group create --resource-group "$ATOF_AZURE_RG" --mode Incremental \
    --name atof-foundation --template-file deploy/azure/foundation.bicep \
    --parameters location="$ATOF_AZURE_LOCATION" acrName="$ATOF_ACR_NAME" vaultName="$ATOF_VAULT_NAME" \
      environmentName="$ATOF_ENV_NAME" identityName="$ATOF_IDENTITY_NAME" \
      logWorkspaceName="$ATOF_LOG_WORKSPACE" infrastructureSubnetId="$ATOF_SUBNET_ID" virtualNetworkId="$ATOF_VNET_ID" \
    --query properties.outputs --output json
  exit 0
fi

[[ "${ATOF_DEPLOY_MODE:-}" == "deploy" ]] || { echo "Choose foundation or deploy" >&2; exit 2; }
for var in ATOF_APP_NAME ATOF_CLIENTS_SECRET_URI ATOF_RELEASE_DIGEST ATOF_SMOKE_TOKEN; do need "$var"; done
[[ "$ATOF_SMOKE_TOKEN" =~ ^[A-Za-z0-9_-]{43}$ ]] || { echo "Invalid smoke credential format" >&2; exit 2; }
env_id=$(az containerapp env show -g "$ATOF_AZURE_RG" -n "$ATOF_ENV_NAME" --query id -o tsv)
internal=$(az resource show --ids "$env_id" --api-version 2024-03-01 --query properties.vnetConfiguration.internal -o tsv)
public=$(az resource show --ids "$env_id" --api-version 2024-03-01 --query properties.publicNetworkAccess -o tsv)
[[ "$internal" == "true" && "$public" == "Disabled" ]] || { echo "Refusing non-private environment" >&2; exit 2; }
vault_uri=$(az keyvault show -g "$ATOF_AZURE_RG" -n "$ATOF_VAULT_NAME" --query properties.vaultUri -o tsv)
[[ "$ATOF_CLIENTS_SECRET_URI" == "$vault_uri"secrets/* ]] || { echo "Secret URI must belong to approved vault" >&2; exit 2; }
secret_path="${ATOF_CLIENTS_SECRET_URI#"$vault_uri"secrets/}"
[[ "$secret_path" =~ ^[A-Za-z0-9-]+/[a-fA-F0-9]{32}$ ]] || { echo "Versioned Key Vault secret URI required" >&2; exit 2; }
if [[ "$ATOF_RELEASE_DIGEST" == "build" ]]; then
  commit=$(git rev-parse HEAD)
  [[ "$commit" =~ ^[a-f0-9]{40}$ ]] || exit 2
  tag="$commit"
  az acr build --registry "$ATOF_ACR_NAME" --image "atof-cloud:$tag" --file deploy/cloud/Dockerfile . --no-logs --output none
  digest=$(az acr repository show --name "$ATOF_ACR_NAME" --image "atof-cloud:$tag" --query digest -o tsv)
  release_ref="$commit"
else
  digest="$ATOF_RELEASE_DIGEST"
  release_ref="rollback-${digest:7:12}"
fi
[[ "$digest" =~ ^sha256:[a-f0-9]{64}$ ]] || { echo "Invalid image digest" >&2; exit 2; }
# Verify the immutable image exists before deployment.
az acr repository show --name "$ATOF_ACR_NAME" --image "atof-cloud@$digest" --output none
url=$(az deployment group create -g "$ATOF_AZURE_RG" --mode Incremental \
  --name "atof-app-${digest:7:12}" --template-file deploy/azure/app.bicep \
  --parameters location="$ATOF_AZURE_LOCATION" appName="$ATOF_APP_NAME" environmentName="$ATOF_ENV_NAME" \
    acrName="$ATOF_ACR_NAME" identityName="$ATOF_IDENTITY_NAME" imageDigest="$digest" \
    clientsSecretUri="$ATOF_CLIENTS_SECRET_URI" releaseRef="$release_ref" \
  --query properties.outputs.serviceUrl.value -o tsv)
printf 'ATOF private URL: %s\nImage digest: %s\n' "$url" "$digest"
# Run from private VNet-connected agent. Failure blocks pipeline, not automatic rollback.
python -m atof.cloud_smoke --url "$url" --wait 40
