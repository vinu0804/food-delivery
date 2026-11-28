#!/usr/bin/env bash
# Create the namespace (idempotent) and apply one environment overlay.
# Usage: ./scripts/deploy.sh dev|acc|prod
set -euo pipefail

ENV="${1:?Usage: $0 dev|acc|prod}"
case "$ENV" in dev|acc|prod) ;; *) echo "ENV must be dev, acc or prod"; exit 1 ;; esac
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
NS="food-delivery-${ENV}"

kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
# Jobs can't be changed in place: remove the previous smoke test so the new one is created
kubectl -n "$NS" delete job "smoke-test-${ENV}" --ignore-not-found >/dev/null
kubectl apply -k "${ROOT}/k8s/environments/${ENV}"

for d in frontend menu-service order-service; do
  kubectl -n "$NS" rollout status "deployment/${d}-${ENV}" --timeout=120s
done
kubectl -n "$NS" get deploy,svc,ingress
