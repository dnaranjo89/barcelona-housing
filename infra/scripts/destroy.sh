#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 <resource-group>"
  exit 1
fi

az group delete --name "$1" --yes --no-wait
