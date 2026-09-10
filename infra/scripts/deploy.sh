#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 3 ]]; then
  echo "Usage: $0 <environment:dev|prod> <resource-group> <location>"
  exit 1
fi

ENVIRONMENT="$1"
RESOURCE_GROUP="$2"
LOCATION="$3"
PARAMS_FILE="infra/params/${ENVIRONMENT}.bicepparam"

if [[ ! -f "$PARAMS_FILE" ]]; then
  echo "Params file not found: $PARAMS_FILE" >&2
  exit 1
fi

if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

: "${APP_USERNAME:=admin}"
: "${APP_PASSWORD:=}"
: "${APP_PASSWORD_ALTERNATES:=}"
: "${IDEALISTA_LIST_URL:=}"
: "${AZURE_OPENAI_LOCATION:=swedencentral}"
: "${AZURE_OPENAI_DEPLOYMENT:=gpt-4-1-mini}"
: "${AZURE_OPENAI_API_VERSION:=2024-10-21}"

if [[ ${#APP_PASSWORD} -lt 12 ]]; then
  echo "APP_PASSWORD must be at least 12 characters." >&2
  exit 1
fi

az account show >/dev/null

az group create --name "$RESOURCE_GROUP" --location "$LOCATION" >/dev/null
DEPLOYMENT_NAME="housing-$(date +%Y%m%d%H%M%S)"

export AZURE_LOCATION="$LOCATION"
export APP_USERNAME APP_PASSWORD APP_PASSWORD_ALTERNATES
export IDEALISTA_LIST_URL
export AZURE_OPENAI_LOCATION AZURE_OPENAI_DEPLOYMENT AZURE_OPENAI_API_VERSION

echo "Deploying infrastructure to $RESOURCE_GROUP ..."
az deployment group create \
  --name "$DEPLOYMENT_NAME" \
  --resource-group "$RESOURCE_GROUP" \
  --template-file infra/main.bicep \
  --parameters "$PARAMS_FILE" \
  --output none

WEBAPP_NAME="$(
  az deployment group show \
    --name "$DEPLOYMENT_NAME" \
    --resource-group "$RESOURCE_GROUP" \
    --query "properties.outputs.webAppName.value" -o tsv
)"
WEBAPP_URL="$(
  az deployment group show \
    --name "$DEPLOYMENT_NAME" \
    --resource-group "$RESOURCE_GROUP" \
    --query "properties.outputs.webAppUrl.value" -o tsv
)"

echo "Infrastructure deployed."
echo "Web app name: $WEBAPP_NAME"
echo "Web app URL:  $WEBAPP_URL"
echo "Next: infra/scripts/deploy_app.sh $RESOURCE_GROUP $WEBAPP_NAME"
