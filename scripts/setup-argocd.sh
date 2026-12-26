#!/usr/bin/env bash
# Install Argo CD (Helm) into the kind cluster and point it at your Git repo.
#
# Usage:
#   ./scripts/setup-argocd.sh <repo-url> [branch]
#   e.g. ./scripts/setup-argocd.sh https://github.com/<you>/food-delivery.git main
#
# Private repo: export GITHUB_TOKEN=<token with read access to the repo> before running.
# Re-running is safe (helm upgrade --install, kubectl apply).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REPO_URL="${1:-$(git -C "$ROOT" remote get-url origin 2>/dev/null || true)}"
# Each environment has a separate Git revision.
REVISION="${2:-main}"
DEV_REVISION="${DEV_REVISION:-dev}"
PREPROD_REVISION="${PREPROD_REVISION:-preprod}"
HOSTNAME_ARGO="argocd.food-delivery.local"

step() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
ok()   { printf '\033[0;32m    ✓ %s\033[0m\n' "$*"; }
fail() { printf '\033[0;31m    ✗ %s\033[0m\n' "$*"; exit 1; }

[ -n "$REPO_URL" ] || fail "Give the repo URL: ./scripts/setup-argocd.sh https://github.com/<you>/<repo>.git [branch]"
# Argo CD reads the repo over HTTPS; turn an SSH remote (git@github.com:org/repo.git) into HTTPS
if [[ "$REPO_URL" =~ ^git@([^:]+):(.+)$ ]]; then REPO_URL="https://${BASH_REMATCH[1]}/${BASH_REMATCH[2]}"; fi
[[ "$REPO_URL" == *.git ]] || REPO_URL="${REPO_URL}.git"
export REPO_URL REVISION DEV_REVISION PREPROD_REVISION

step "Checking prerequisites"
kubectl config use-context kind-food-delivery >/dev/null 2>&1 || fail "kind cluster 'food-delivery' not found. Run ./scripts/setup-cluster.sh first."
ok "kubectl context kind-food-delivery"
if ! command -v helm >/dev/null 2>&1; then
  command -v brew >/dev/null 2>&1 || fail "Helm is not installed. Install it from https://helm.sh/docs/intro/install/"
  read -r -p "    Helm is missing. Install it with Homebrew now? [Y/n] " ans
  [[ "${ans:-Y}" =~ ^[Yy]$ ]] || fail "Helm is required."
  brew install helm
fi
ok "helm $(helm version --short)"
ok "repo: $REPO_URL (dev: $DEV_REVISION, acceptance: $PREPROD_REVISION, prod: $REVISION)"

step "Installing Argo CD with Helm"
helm repo add argo https://argoproj.github.io/argo-helm >/dev/null 2>&1 || true
helm repo update argo >/dev/null
helm upgrade --install argocd argo/argo-cd \
  --namespace argocd --create-namespace \
  --values "$ROOT/argocd/values.yaml" \
  --wait --timeout 10m
ok "Argo CD $(helm list -n argocd -o json | sed -n 's/.*"app_version":"\([^"]*\)".*/\1/p') is running"

if [ -n "${GITHUB_TOKEN:-}" ]; then
  step "Registering private repo credentials"
  kubectl -n argocd create secret generic food-delivery-repo \
    --from-literal=type=git --from-literal=url="$REPO_URL" \
    --from-literal=username=git --from-literal=password="$GITHUB_TOKEN" \
    --dry-run=client -o yaml \
    | kubectl label --local -f - argocd.argoproj.io/secret-type=repository -o yaml \
    | kubectl apply -f - >/dev/null
  ok "Repo credentials stored as a Kubernetes Secret in the argocd namespace"
fi

step "Creating the food-delivery project and apps"
render() { sed -e "s|\${REPO_URL}|$REPO_URL|g" -e "s|\${REVISION}|$REVISION|g" -e "s|\${DEV_REVISION}|$DEV_REVISION|g" -e "s|\${PREPROD_REVISION}|$PREPROD_REVISION|g" "$1"; }
render "$ROOT/argocd/project.yaml" | kubectl apply -f -
render "$ROOT/argocd/applicationset.yaml" | kubectl apply -f -
ok "Apps: food-delivery-dev (auto), food-delivery-acc (auto), food-delivery-prod (manual sync)"

step "Configuring /etc/hosts"
if grep -q "$HOSTNAME_ARGO" /etc/hosts; then ok "$HOSTNAME_ARGO already present"
else
  echo "    (sudo will ask for your Mac password)"
  echo "127.0.0.1 $HOSTNAME_ARGO" | sudo tee -a /etc/hosts >/dev/null; ok "$HOSTNAME_ARGO added"
fi

step "Done"
PASS="$(kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' 2>/dev/null | base64 -d || true)"
echo "    Argo CD UI:  http://$HOSTNAME_ARGO"
echo "    Username:    admin"
echo "    Password:    ${PASS:-(see: kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d)}"
echo
echo "    Status:      kubectl -n argocd get applications"
echo "    Deploy:      git push  -> dev and acc sync within about a minute; prod: click Sync in the UI"
