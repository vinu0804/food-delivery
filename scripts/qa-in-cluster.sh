#!/usr/bin/env bash
# QA gate in Kubernetes. Starts the images under test in a throw-away namespace, runs every
# test suite in its own pod, collects the reports, then deletes everything (pass or fail).
#
#   ./scripts/qa-in-cluster.sh [target-env] [source-env]        default: acc dev
#
# The images running in <source-env> start configured exactly as <target-env> (its ConfigMap,
# replicas and limits) in namespace food-delivery-qa-<id>. Then:
#   smoke  the smoke-test Job (the same one Argo CD runs after each sync)
#   unit   pytest tests/unit in a test-runner pod
#   http   pytest tests/http in a test-runner pod (end-to-end over HTTP: sign-in, menu, orders,
#          gift wrap, environment rules; no browser, so each pod needs under 160 MB)
# Each test pod exits when its suite ends. At the end, the namespace and everything in it is deleted.
# Reports go to qa-results/: JUnit XML and the pod log of each suite.
#
# Runs against the current kubectl context (the pipeline uses a temporary kind cluster). Settings:
#   QA_RUNNER_IMAGE        test-runner image (default food-delivery/qa-runner:local). It is built from
#                          tests/Dockerfile and loaded into the kind cluster unless QA_SKIP_BUILD=1.
#   GHCR_USER, GHCR_TOKEN  credentials for pulling the images (the pipeline sets these). Without them,
#                          the ghcr-pull Secret is copied from food-delivery-<source-env>.
#   QA_KEEP=1              keep the namespace afterwards, for debugging
#   RESULTS_DIR            where reports go (default qa-results)
set -euo pipefail
cd "$(dirname "$0")/.."

target="${1:-acc}"
source="${2:-dev}"
[ "$target" != "$source" ] || { echo "target and source must be different environments"; exit 2; }
ns="${QA_NAMESPACE:-food-delivery-qa-$(date +%s)}"
runner="${QA_RUNNER_IMAGE:-food-delivery/qa-runner:local}"
results="${RESULTS_DIR:-qa-results}"
work="$(mktemp -d)"

log() { printf '\n==> %s\n' "$*"; }

cleanup() {
  local rc=$?
  if [ "${QA_KEEP:-0}" = "1" ]; then
    log "Keeping namespace $ns (QA_KEEP=1). Remove it with: kubectl delete namespace $ns"
  else
    log "Shutting down: deleting namespace $ns and all its pods"
    kubectl delete namespace "$ns" --wait=false --ignore-not-found >/dev/null 2>&1 || true
  fi
  rm -rf "$work"
  exit "$rc"
}
trap cleanup EXIT

rm -rf "$results"
mkdir -p "$results"

# 1. Test-runner image ---------------------------------------------------------------------------
if [ "${QA_SKIP_BUILD:-0}" != "1" ]; then
  log "Building the test-runner image $runner"
  docker build -q -f tests/Dockerfile -t "$runner" . >/dev/null
  ctx="$(kubectl config current-context)"
  if [[ "$ctx" == kind-* ]]; then
    kind load docker-image "$runner" --name "${ctx#kind-}" >/dev/null
  else
    echo "note: context $ctx is not kind; push $runner to a registry the cluster can pull from"
  fi
fi

# 2. The target environment, with the source environment's images ---------------------------------
log "Rendering $target with the images running in $source"
cp -R k8s "$work/k8s"
tag="$(python3 scripts/set-images.py copy "$work/k8s/environments/$source/kustomization.yaml" \
                                         "$work/k8s/environments/$target/kustomization.yaml")"
kubectl kustomize "$work/k8s/environments/$target" > "$work/rendered.yaml"
python3 scripts/qa_cluster.py render "$work/rendered.yaml" "$target" "$ns" > "$work/stack.yaml"
echo "images $tag, configured as $target, in namespace $ns"

# 3. Namespace and image pull secret ---------------------------------------------------------------
kubectl create namespace "$ns" >/dev/null
kubectl label namespace "$ns" app.kubernetes.io/part-of=food-delivery qa.food-delivery/run=true >/dev/null
if [ -n "${GHCR_TOKEN:-}" ]; then
  kubectl -n "$ns" create secret docker-registry ghcr-pull --docker-server=ghcr.io \
    --docker-username="${GHCR_USER:?set GHCR_USER with GHCR_TOKEN}" --docker-password="$GHCR_TOKEN" >/dev/null
elif kubectl -n "food-delivery-$source" get secret ghcr-pull >/dev/null 2>&1; then
  kubectl -n "food-delivery-$source" get secret ghcr-pull -o json \
    | python3 scripts/qa_cluster.py copy-secret "$ns" | kubectl apply -f - >/dev/null
else
  echo "note: no ghcr-pull Secret found; assuming the images can be pulled without one"
fi

# 4. Start the stack (the smoke-test Job starts with it and waits for the services) -----------------
log "Starting the services"
kubectl apply -f "$work/stack.yaml" >/dev/null
if ! kubectl -n "$ns" wait --for=condition=Available deployment --all --timeout=300s; then
  kubectl -n "$ns" get pods -o wide
  kubectl -n "$ns" describe pods | tail -n 60
  exit 1
fi

# 5. Test-runner pods (unit and http run side by side) ---------------------------------------------
log "Starting the test pods"
python3 scripts/qa_cluster.py runner-jobs "$runner" "$target" > "$work/tests.yaml"
kubectl -n "$ns" apply -f "$work/tests.yaml" >/dev/null
kubectl -n "$ns" get pods -l 'app.kubernetes.io/name in (smoke-test,qa-unit,qa-http)'

wait_job() {   # <job> <timeout seconds>; returns 0 when the Job completed, 1 when it failed
  local job=$1 deadline=$((SECONDS + $2)) state
  while [ "$SECONDS" -lt "$deadline" ]; do
    state="$(kubectl -n "$ns" get job "$job" -o jsonpath='{.status.conditions[?(@.status=="True")].type}' 2>/dev/null || true)"
    case " $state " in
      *" Complete "*) return 0 ;;
      *" Failed "*)   return 1 ;;
    esac
    sleep 3
  done
  echo "    $job did not finish within $2s"
  return 1
}

overall=0
for spec in "smoke-test-$target:smoke:300" "qa-unit:unit:300" "qa-http:http:300"; do
  IFS=: read -r job suite timeout <<<"$spec"
  log "Suite $suite (job $job)"
  if wait_job "$job" "$timeout"; then status=passed; else status=FAILED; overall=1; fi
  kubectl -n "$ns" logs "job/$job" --tail=-1 > "$results/$suite.log" 2>&1 || true
  python3 scripts/qa_cluster.py collect "$suite" "$results" < "$results/$suite.log"
  echo "    -> $suite $status"
done

# 6. Summary ---------------------------------------------------------------------------------------
log "QA result for $tag as $target"
for suite in smoke unit http; do
  printf '  %-6s %s\n' "$suite" "$(python3 scripts/test-summary.py --oneline "$results/$suite.xml")"
done
echo "  reports in $results/"
exit "$overall"
