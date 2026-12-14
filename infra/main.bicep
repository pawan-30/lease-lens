targetScope = 'resourceGroup'

@description('Azure region for all LeaseLens resources.')
param location string = resourceGroup().location

@description('Base application name (lowercase letters/numbers only).')
param appName string = 'leaselens'

@description('Deployment environment label.')
param environmentName string = 'prod'

@description('Set false during Pass 1 bootstrap to create ACR and Environment before pushing the image.')
param deployApp bool = true

@description('Full container image reference in ACR (set during Pass 2 after docker push).')
param containerImage string = 'mcr.microsoft.com/azuredocs/containerapps-helloworld:latest'

@description('LLM provider for LeaseLens runtime.')
param llmProvider string = 'gemini'

@secure()
@description('Gemini API key stored safely as a Container App secret.')
param geminiApiKey string = ''

var uniqueSuffix = uniqueString(resourceGroup().id)
var cleanAppName = toLower(replace(appName, '-', ''))
var acrName = toLower(take('acr${cleanAppName}${uniqueSuffix}', 50))
var logAnalyticsName = 'log-${appName}-${environmentName}-${take(uniqueSuffix, 6)}'
var envName = 'cae-${appName}-${environmentName}'
var containerAppName = 'ca-${appName}-${environmentName}'

resource acr 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: acrName
  location: location
  sku: {
    name: 'Basic'
  }
  properties: {
    adminUserEnabled: true
  }
}

resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: logAnalyticsName
  location: location
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
  }
}

resource containerEnv 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: envName
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logAnalytics.properties.customerId
        sharedKey: logAnalytics.listKeys().primarySharedKey
      }
    }
  }
}

var baseSecrets = [
  {
    name: 'acr-password'
    value: acr.listCredentials().passwords[0].value
  }
]

var appSecrets = empty(geminiApiKey)
  ? baseSecrets
  : concat(baseSecrets, [
      {
        name: 'gemini-api-key'
        value: geminiApiKey
      }
    ])

var baseEnvVars = [
  {
    name: 'PORT'
    value: '8000'
  }
  {
    name: 'LLM_PROVIDER'
    value: empty(geminiApiKey) ? 'mock' : llmProvider
  }
]

var appEnvVars = empty(geminiApiKey)
  ? baseEnvVars
  : concat(baseEnvVars, [
      {
        name: 'GEMINI_API_KEY'
        secretRef: 'gemini-api-key'
      }
    ])

resource containerApp 'Microsoft.App/containerApps@2024-03-01' = if (deployApp) {
  name: containerAppName
  location: location
  properties: {
    managedEnvironmentId: containerEnv.id
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 8000
        transport: 'auto'
        allowInsecure: false
      }
      registries: [
        {
          server: acr.properties.loginServer
          username: acr.listCredentials().username
          passwordSecretRef: 'acr-password'
        }
      ]
      secrets: appSecrets
    }
    template: {
      containers: [
        {
          name: 'lease-lens'
          image: containerImage
          resources: {
            cpu: json('1.0')
            memory: '2Gi'
          }
          env: appEnvVars
          probes: [
            {
              type: 'Readiness'
              httpGet: {
                path: '/api/health'
                port: 8000
              }
              initialDelaySeconds: 5
              periodSeconds: 15
            }
          ]
        }
      ]
      scale: {
        minReplicas: 0
        maxReplicas: 3
        rules: [
          {
            name: 'http-scaling'
            http: {
              metadata: {
                concurrentRequests: '20'
              }
            }
          }
        ]
      }
    }
  }
}

output acrName string = acr.name
output acrLoginServer string = acr.properties.loginServer
output containerAppName string = containerAppName
output appUrl string = deployApp ? 'https://${containerApp.properties.configuration.ingress.fqdn}' : ''
