#!/usr/bin/env bash
# Run the QuickBite tests on your Mac.
#
#   ./scripts/run-tests.sh                 unit and API tests (seconds, no cluster needed)
#   ./scripts/run-tests.sh e2e dev         browser tests against http://dev.food-delivery.local
#   ./scripts/run-tests.sh e2e acc         browser tests against http://acc.food-delivery.local
#   ./scripts/run-tests.sh e2e prod        browser tests against http://food-delivery.local
#   ./scripts/run-tests.sh http dev        HTTP end-to-end tests (no browser) against http://dev.food-delivery.local
#   ./scripts/run-tests.sh cluster acc     the promotion QA gate: dev's images as acc in a throw-away
#                                          namespace of your cluster, each suite in a small pod, then removed
#   ./scripts/run-tests.sh qa acc          build the images, run them as acc in Docker, browser-test them
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"


case "${1:-unit}" in
  cluster)
    exec ./scripts/qa-in-cluster.sh "${2:-acc}" "${3:-dev}" ;;
esac

if [ ! -x .venv/bin/python ]; then
  echo ">> Creating .venv with the test tools (first run only)"
  python3 -m venv .venv
  .venv/bin/pip install -q -r tests/requirements.txt
  .venv/bin/python -m playwright install chromium
fi
PY=.venv/bin/python

case "${1:-unit}" in
  unit)
    $PY -m pytest tests/unit -q ;;
  http)
    env="${2:?which environment: dev, acc or prod}"
    host="$env.food-delivery.local"; [ "$env" = prod ] && host="food-delivery.local"
    BASE_URL="http://$host" EXPECT_ENV="$env" $PY -m pytest tests/http -q ;;
  e2e)
    env="${2:?which environment: dev, acc or prod}"
    host="$env.food-delivery.local"; [ "$env" = prod ] && host="food-delivery.local"
    BASE_URL="http://$host" EXPECT_ENV="$env" $PY -m pytest tests/e2e -q ;;
  qa)
    env="${2:-acc}"; login=false; [ "$env" = dev ] && login=true
    export QA_ENV="$env" QA_LOGIN_REQUIRED="$login"
    docker compose -f qa/docker-compose.yml up -d --build
    trap 'docker compose -f qa/docker-compose.yml down >/dev/null' EXIT
    for i in $(seq 60); do curl -fsS -o /dev/null http://localhost:8088/healthz && break; sleep 2; done
    BASE_URL=http://localhost:8088 EXPECT_ENV="$env" $PY -m pytest tests/e2e -q ;;
  *)
    sed -n '2,12p' "$0"; exit 1 ;;
esac
