#!/usr/bin/env bash
# One-shot local Kubernetes environment for the food delivery app (macOS / Linux).
#
#   1. Checks prerequisites (Docker running, kind, kubectl) and offers to install
#      kind/kubectl with Homebrew if they are missing
#   2. Creates a kind cluster called "food-delivery" (ports 80/443 -> localhost)
#   3. Installs the nginx ingress controller and waits until it is ready
#   4. Builds the three images and loads them into the cluster
#   5. Creates the namespaces and deploys the chosen environment(s)
#   6. Adds the *.food-delivery.local hostnames to /etc/hosts (asks for sudo)
#
# Usage: ./scripts/setup-cluster.sh [dev|acc|prod|all]     (default: dev)
# Safe to re-run: every step skips work that is already done.
set -euo pipefail

CLUSTER="food-delivery"
TARGET_ENV="${1:-dev}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
INGRESS_MANIFEST="https://raw.githubusercontent.com/kubernetes/ingress-nginx/main/deploy/static/provider/kind/deploy.yaml"
HOSTS_LINE="127.0.0.1 dev.food-delivery.local acc.food-delivery.local food-delivery.local"

case "$TARGET_ENV" in
  dev|acc|prod) ENVS=("$TARGET_ENV") ;;
  all)          ENVS=(dev acc prod) ;;
  *) echo "Usage: $0 [dev|acc|prod|all]"; exit 1 ;;
esac

step() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
ok()   { printf '\033[0;32m    ✓ %s\033[0m\n' "$*"; }
fail() { printf '\033[0;31m    ✗ %s\033[0m\n' "$*"; exit 1; }

# ---------------------------------------------------------------- 1. prereqs
step "Checking prerequisites"

command -v docker >/dev/null 2>&1 || fail "Docker not found. Install Docker Desktop: https://www.docker.com/products/docker-desktop/"
docker info >/dev/null 2>&1      || fail "Docker is installed but not running. Start Docker Desktop and re-run."
ok "Docker is running"

for tool in kind kubectl; do
  if command -v "$tool" >/dev/null 2>&1; then
    ok "$tool found ($(command -v "$tool"))"
  elif command -v brew >/dev/null 2>&1; then
    read -r -p "    $tool is missing. Install it with Homebrew now? [Y/n] " ans
    if [[ "${ans:-Y}" =~ ^[Yy]$ ]]; then
      brew install "$tool"
      ok "$tool installed"
    else
      fail "$tool is required."
    fi
  else
    fail "$tool not found and Homebrew is not available. Install $tool, then re-run."
  fi
done

# ---------------------------------------------------------------- 2. cluster
step "Creating kind cluster '$CLUSTER'"
if kind get clusters 2>/dev/null | grep -qx "$CLUSTER"; then
  ok "Cluster already exists, reusing it"
else
  kind create cluster --config "$ROOT/kind-config.yaml" --wait 120s
  ok "Cluster created"
fi
kubectl config use-context "kind-$CLUSTER" >/dev/null
ok "kubectl context set to kind-$CLUSTER"

# ---------------------------------------------------------------- 3. ingress
step "Installing nginx ingress controller"
kubectl apply -f "$INGRESS_MANIFEST" >/dev/null
echo "    waiting for the controller pod (up to 3 min)..."
kubectl -n ingress-nginx rollout status deployment/ingress-nginx-controller --timeout=180s >/dev/null
kubectl -n ingress-nginx wait --for=condition=ready pod \
  -l app.kubernetes.io/component=controller --timeout=180s >/dev/null
ok "Ingress controller ready"

# ---------------------------------------------------------------- 4. images
step "Building and loading images"
"$ROOT/scripts/build-images.sh" kind
ok "Images loaded into the cluster"

# ---------------------------------------------------------------- 5. deploy
for env in "${ENVS[@]}"; do
  step "Deploying environment: $env"
  ns="food-delivery-$env"
  kubectl create namespace "$ns" --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  ok "Namespace $ns"

  # The ingress admission webhook can refuse requests for a few seconds after
  # the controller starts, so retry the apply a few times.
  if kubectl -n argocd get application "food-delivery-$env" >/dev/null 2>&1; then
    # Argo CD owns this environment: manifests come from Git, so don't apply them here
    ok "Managed by Argo CD (app food-delivery-$env): manifests sync from Git"
  else
  # Jobs can't be changed in place: remove the previous smoke test so the new one is created
  kubectl -n "$ns" delete job "smoke-test-$env" --ignore-not-found >/dev/null
  for attempt in 1 2 3 4 5 6; do
    if kubectl apply -k "$ROOT/k8s/environments/$env" >/dev/null 2>/tmp/fd-apply.err; then
      break
    fi
    [ "$attempt" -eq 6 ] && { cat /tmp/fd-apply.err; fail "kubectl apply -k failed for $env"; }
    echo "    apply not accepted yet (webhook warming up), retrying in 10s..."
    sleep 10
  done
  fi

  # Restart so pods pick up freshly loaded images even when the tag is unchanged
  kubectl -n "$ns" rollout restart deployment >/dev/null
  for d in frontend menu-service order-service; do
    if ! kubectl -n "$ns" rollout status "deployment/${d}-${env}" --timeout=180s >/dev/null; then
      echo "    --- ${d}-${env} pods ---"
      kubectl -n "$ns" get pods -l "app.kubernetes.io/name=${d}"
      echo "    --- last container log (${d}-${env}) ---"
      kubectl -n "$ns" logs "deployment/${d}-${env}" --previous --tail=30 2>/dev/null \
        || kubectl -n "$ns" logs "deployment/${d}-${env}" --tail=30 2>/dev/null || true
      fail "${d}-${env} did not become ready (see log above)"
    fi
  done
  ok "All deployments in $ns are ready"
done

# ---------------------------------------------------------------- 6. hosts
step "Configuring /etc/hosts"
if grep -q "food-delivery.local" /etc/hosts; then
  ok "Hostnames already present"
else
  echo "    Adding: $HOSTS_LINE"
  echo "    (sudo will ask for your Mac password)"
  echo "$HOSTS_LINE" | sudo tee -a /etc/hosts >/dev/null
  ok "Hostnames added"
fi

# ---------------------------------------------------------------- summary
step "Done"
for env in "${ENVS[@]}"; do
  host="$env.food-delivery.local"; [ "$env" = prod ] && host="food-delivery.local"
  code=$(curl -s -o /dev/null -w '%{http_code}' "http://$host/api/menu" || true)
  printf '    %-5s  http://%-28s  (/api/menu -> HTTP %s)\n' "$env" "$host" "$code"
done
echo
echo "    Inspect:   kubectl get pods -A | grep food-delivery"
echo "    Tear down: ./scripts/teardown.sh"
