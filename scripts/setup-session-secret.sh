#!/usr/bin/env bash
# Creates the Secret "frontend-session" (the key that signs the sign-in cookie) in the dev, acc and
# prod namespaces, then restarts the frontend so it uses it. Keeps an existing key unless --rotate is given
# (rotating signs everyone out). The key never goes into Git.
# Usage: ./scripts/setup-session-secret.sh [--rotate]
set -euo pipefail
ROTATE="${1:-}"

for env in dev acc prod; do
  ns="food-delivery-$env"
  kubectl create namespace "$ns" --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  if kubectl -n "$ns" get secret frontend-session >/dev/null 2>&1 && [ "$ROTATE" != "--rotate" ]; then
    echo "   ✓ $ns: key already present (kept)"
  else
    kubectl -n "$ns" create secret generic frontend-session \
      --from-literal=secret-key="$(openssl rand -hex 32)" --dry-run=client -o yaml | kubectl apply -f - >/dev/null
    echo "   ✓ $ns: new key created"
  fi
  if kubectl -n "$ns" get deployment "frontend-$env" >/dev/null 2>&1; then
    kubectl -n "$ns" rollout restart "deployment/frontend-$env" >/dev/null && echo "     frontend-$env restarted to pick up the key"
  fi
done
