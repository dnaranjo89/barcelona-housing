targetScope = 'resourceGroup'

@description('Short lowercase prefix used for resource names.')
@minLength(3)
@maxLength(16)
param appNamePrefix string = 'housing'

@allowed([
  'dev'
  'prod'
])
param environment string

param location string = resourceGroup().location
param aiLocation string = 'swedencentral'
param appServiceSkuName string = 'B1'
param appServiceSkuTier string = 'Basic'
param appUsername string = 'admin'

@secure()
@minLength(12)
param appPassword string

@secure()
param appPasswordAlternates string = ''

@secure()
param idealistaListUrl string = ''

param azureOpenAIDeployment string = 'gpt-4-1-mini'
param azureOpenAIAPIVersion string = '2024-10-21'

var suffix = toLower(take(uniqueString(subscription().subscriptionId, resourceGroup().id, appNamePrefix, environment), 6))
var planName = '${appNamePrefix}-${environment}-plan-${suffix}'
var webAppName = toLower('${appNamePrefix}-${environment}-${suffix}')
var appInsightsName = '${appNamePrefix}-${environment}-appi-${suffix}'
var openAIName = toLower('${appNamePrefix}-${environment}-openai-${suffix}')
var openAIUserRoleDefinitionId = subscriptionResourceId(
  'Microsoft.Authorization/roleDefinitions',
  '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'
)

resource appServicePlan 'Microsoft.Web/serverfarms@2023-12-01' = {
  name: planName
  location: location
  sku: {
    name: appServiceSkuName
    tier: appServiceSkuTier
  }
  kind: 'linux'
  properties: {
    reserved: true
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: appInsightsName
  location: location
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: null
  }
}

resource openAI 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: openAIName
  location: aiLocation
  kind: 'OpenAI'
  sku: {
    name: 'S0'
  }
  properties: {
    customSubDomainName: openAIName
    disableLocalAuth: true
    publicNetworkAccess: 'Enabled'
    networkAcls: {
      defaultAction: 'Allow'
    }
  }
}

resource openAIModel 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: openAI
  name: azureOpenAIDeployment
  sku: {
    name: 'GlobalStandard'
    capacity: 10
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'gpt-4.1-mini'
      version: '2025-04-14'
    }
    versionUpgradeOption: 'OnceCurrentVersionExpired'
  }
}

resource webApp 'Microsoft.Web/sites@2023-12-01' = {
  name: webAppName
  location: location
  kind: 'app,linux'
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    serverFarmId: appServicePlan.id
    httpsOnly: true
    siteConfig: {
      linuxFxVersion: 'PYTHON|3.12'
      appCommandLine: 'gunicorn -w 1 -k uvicorn.workers.UvicornWorker --timeout 300 --access-logfile - "app.main:create_app()"'
      ftpsState: 'Disabled'
      minTlsVersion: '1.2'
      http20Enabled: true
      healthCheckPath: '/health'
      alwaysOn: true
    }
  }
}

resource openAIUserRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(openAI.id, webApp.id, openAIUserRoleDefinitionId)
  scope: openAI
  properties: {
    roleDefinitionId: openAIUserRoleDefinitionId
    principalId: webApp.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

resource webAppSettings 'Microsoft.Web/sites/config@2023-12-01' = {
  parent: webApp
  name: 'appsettings'
  properties: {
    SCM_DO_BUILD_DURING_DEPLOYMENT: 'true'
    ENABLE_ORYX_BUILD: 'true'
    WEBSITES_CONTAINER_START_TIME_LIMIT: '600'
    APPLICATIONINSIGHTS_CONNECTION_STRING: appInsights.properties.ConnectionString
    APPINSIGHTS_INSTRUMENTATIONKEY: appInsights.properties.InstrumentationKey
    APP_USERNAME: appUsername
    APP_PASSWORD: appPassword
    APP_PASSWORD_ALTERNATES: appPasswordAlternates
    IDEALISTA_LIST_URL: idealistaListUrl
    APP_DATABASE_PATH: '/home/data/housing.db'
    MARKET_DATA_PATH: 'datasets.json'
    APP_LOG_LEVEL: 'INFO'
    MAX_UPLOAD_MB: '12'
    AZURE_OPENAI_ENDPOINT: openAI.properties.endpoint
    AZURE_OPENAI_DEPLOYMENT: azureOpenAIDeployment
    AZURE_OPENAI_API_VERSION: azureOpenAIAPIVersion
    AZURE_OPENAI_API_KEY: ''
    AZURE_OPENAI_USE_MANAGED_IDENTITY: 'true'
  }
}

output webAppName string = webApp.name
output webAppUrl string = 'https://${webApp.properties.defaultHostName}'
output healthUrl string = 'https://${webApp.properties.defaultHostName}/health'
output openAIName string = openAI.name
output openAIEndpoint string = openAI.properties.endpoint
