#!/usr/bin/env bash
# Build all service images and (optionally) load them into a local cluster.
# Usage: ./scripts/build-images.sh [kind|minikube|none]   (default: none)
set -euo pipefail

TAG="${TAG:-1.0.0}"
TARGET="${1:-none}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

for svc in frontend menu-service order-service; do
  echo ">> Building food-delivery/${svc}:${TAG}"
  docker build -t "food-delivery/${svc}:${TAG}" "${ROOT}/services/${svc}"
  case "$TARGET" in
    kind)     kind load docker-image "food-delivery/${svc}:${TAG}" --name food-delivery ;;
    minikube) minikube image load "food-delivery/${svc}:${TAG}" ;;
    none)     ;;
    *) echo "Unknown target: $TARGET (use kind|minikube|none)"; exit 1 ;;
  esac
done
echo ">> Done."
