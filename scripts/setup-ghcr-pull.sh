#!/usr/bin/env bash
# Lets the kind cluster pull the pipeline's images from GitHub Container Registry (ghcr.io).
# Creates the Secret "ghcr-pull" (referenced by every Deployment) in the dev, acc and prod namespaces,
# using your GitHub CLI login. Not needed if you made the three packages public on GitHub.
# Usage: ./scripts/setup-ghcr-pull.sh
set -euo pipefail

command -v gh >/dev/null 2>&1 || { echo "Install the GitHub CLI first: brew install gh"; exit 1; }
if ! gh auth status 2>&1 | grep -q "read:packages"; then
  echo ">> Adding the read:packages permission to your GitHub CLI login (a browser window may open)"
  gh auth refresh -h github.com -s read:packages
fi
USER_NAME="$(gh api user --jq .login)"
TOKEN="$(gh auth token)"

for env in dev acc prod; do
  ns="food-delivery-$env"
  kubectl create namespace "$ns" --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  kubectl -n "$ns" create secret docker-registry ghcr-pull \
    --docker-server=ghcr.io --docker-username="$USER_NAME" --docker-password="$TOKEN" \
    --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  echo "   ✓ ghcr-pull secret in $ns"
done
echo "Done. The cluster can now pull ghcr.io/$(echo "$USER_NAME" | tr '[:upper:]' '[:lower:]')/food-delivery-* images."
