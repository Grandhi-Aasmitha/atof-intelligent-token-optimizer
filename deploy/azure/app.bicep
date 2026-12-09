targetScope = 'resourceGroup'

param location string = resourceGroup().location
param appName string
param environmentName string
param acrName string
param identityName string
@description('Immutable SHA256 digest resolved from the approved registry.')
param imageDigest string
@description('Versioned Key Vault secret URI containing the Phase 14 scoped client JSON. Not a secret value.')
param clientsSecretUri string
@allowed([
  '0.25'
  '0.5'
  '1.0'
])
param cpu string = '0.5'
@allowed([
  '0.5Gi'
  '1Gi'
  '2Gi'
])
param memory string = '1Gi'
param releaseRef string

resource registry 'Microsoft.ContainerRegistry/registries@2025-11-01' existing = {
  name: acrName
}

resource environment 'Microsoft.App/managedEnvironments@2025-07-01' existing = {
  name: environmentName
}

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  name: identityName
}

resource app 'Microsoft.App/containerApps@2024-03-01' = {
  name: appName
  location: location
  tags: {
    application: 'atof'
    environment: 'dev'
    release: releaseRef
  }
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identity.id}': {}
    }
  }
  properties: {
    managedEnvironmentId: environment.id
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      maxInactiveRevisions: 10
      ingress: {
        // External to the app environment, NOT public internet: the
        // deployment script first validates the environment is internal.
        external: true
        targetPort: 8080
        transport: 'auto'
        allowInsecure: false
        traffic: [
          {
            latestRevision: true
            weight: 100
          }
        ]
      }
      registries: [
        {
          server: registry.properties.loginServer
          identity: identity.id
        }
      ]
      secrets: [
        {
          name: 'scoped-clients'
          keyVaultUrl: clientsSecretUri
          identity: identity.id
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'atof-cloud'
          image: '${registry.properties.loginServer}/atof-cloud@${imageDigest}'
          resources: {
            cpu: json(cpu)
            memory: memory
          }
          env: [
            {
              name: 'ATOF_CLOUD_CLIENTS_JSON'
              secretRef: 'scoped-clients'
            }
            {
              name: 'ATOF_ANALYTICS_ENABLED'
              value: '0'
            }
            {
              name: 'PYTHONDONTWRITEBYTECODE'
              value: '1'
            }
          ]
          probes: [
            {
              type: 'Startup'
              httpGet: {
                path: '/health'
                port: 8080
              }
              periodSeconds: 3
              failureThreshold: 40
            }
            {
              type: 'Liveness'
              httpGet: {
                path: '/health'
                port: 8080
              }
              periodSeconds: 15
              failureThreshold: 3
            }
            {
              type: 'Readiness'
              httpGet: {
                path: '/ready'
                port: 8080
              }
              periodSeconds: 5
              failureThreshold: 3
            }
          ]
        }
      ]
      scale: {
        // Single warm replica: Phase 14 receipts and limits are process-local.
        minReplicas: 1
        maxReplicas: 1
      }
    }
  }
}

output serviceUrl string = 'https://${app.properties.configuration.ingress.fqdn}'
output deployedImage string = app.properties.template.containers[0].image
