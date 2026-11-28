#!/usr/bin/env bash
# Deletes the local kind cluster (and everything deployed in it).
# Usage: ./scripts/teardown.sh
set -euo pipefail

CLUSTER="food-delivery"

if kind get clusters 2>/dev/null | grep -qx "$CLUSTER"; then
  read -r -p "Delete kind cluster '$CLUSTER' and all apps in it? [y/N] " ans
  if [[ "${ans:-N}" =~ ^[Yy]$ ]]; then
    kind delete cluster --name "$CLUSTER"
    echo "Cluster deleted."
    echo "The /etc/hosts entries were left in place; remove the food-delivery.local line by hand if you want."
  else
    echo "Cancelled."
  fi
else
  echo "No kind cluster named '$CLUSTER' found."
fi
