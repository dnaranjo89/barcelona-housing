#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 2 ]]; then
  echo "Usage: $0 <resource-group> <webapp-name>"
  exit 1
fi

RESOURCE_GROUP="$1"
WEBAPP_NAME="$2"
ZIP_PATH="$(mktemp /tmp/housing-XXXXXX.zip)"
trap 'rm -f "$ZIP_PATH"' EXIT

python3 - "$ZIP_PATH" <<'PY'
import os
import runpy
import sys
import zipfile

zip_path = sys.argv[1]
map_files = runpy.run_path("app/map_site.py")["MAP_FILES"]
include_roots = ["app", "requirements.txt", "pyproject.toml", *map_files]
exclude_dirs = {"__pycache__", ".pytest_cache", ".mypy_cache"}

with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
    for root in include_roots:
        if not os.path.exists(root):
            raise FileNotFoundError(f"Deployment asset is missing: {root}")
        if os.path.isfile(root):
            archive.write(root, root)
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [name for name in dirnames if name not in exclude_dirs]
            for name in filenames:
                if name.endswith((".pyc", ".pyo")):
                    continue
                full = os.path.join(dirpath, name)
                archive.write(full, os.path.relpath(full, "."))
PY

echo "Deploying application package ..."
az webapp deploy \
  --resource-group "$RESOURCE_GROUP" \
  --name "$WEBAPP_NAME" \
  --src-path "$ZIP_PATH" \
  --type zip \
  --track-status false \
  --timeout 900000 \
  --output none

HOSTNAME="$(
  az webapp show -g "$RESOURCE_GROUP" -n "$WEBAPP_NAME" \
    --query defaultHostName -o tsv
)"
echo "Deployed. Waiting for the app to start ..."
for attempt in $(seq 1 40); do
  if curl -fsS --max-time 15 "https://$HOSTNAME/health" >/dev/null 2>&1; then
    echo "Health check passed: https://$HOSTNAME/health"
    echo "Dashboard: https://$HOSTNAME"
    exit 0
  fi
  sleep 10
done

echo "Health check did not pass in time." >&2
echo "Inspect logs with: az webapp log tail -g $RESOURCE_GROUP -n $WEBAPP_NAME" >&2
exit 1
