using '../main.bicep'

param appNamePrefix = 'housing'
param environment = 'prod'
param location = readEnvironmentVariable('AZURE_LOCATION', 'westeurope')
param aiLocation = readEnvironmentVariable('AZURE_OPENAI_LOCATION', 'swedencentral')
param appServiceSkuName = 'B1'
param appServiceSkuTier = 'Basic'
param appUsername = readEnvironmentVariable('APP_USERNAME', 'admin')
param appPassword = readEnvironmentVariable('APP_PASSWORD')
param appPasswordAlternates = readEnvironmentVariable('APP_PASSWORD_ALTERNATES', '')
param idealistaListUrl = readEnvironmentVariable('IDEALISTA_LIST_URL', '')
param azureOpenAIDeployment = readEnvironmentVariable('AZURE_OPENAI_DEPLOYMENT', 'gpt-4-1-mini')
param azureOpenAIAPIVersion = readEnvironmentVariable('AZURE_OPENAI_API_VERSION', '2024-10-21')
