#!/bin/sh
# Entry point of the QA test-runner image: run one test suite, print its report, exit.
# The report (JUnit XML) is printed to the pod log
# between markers, so scripts/qa-in-cluster.sh can collect it after the pod has finished.
#
#   run-in-pod.sh unit    pytest tests/unit
#   run-in-pod.sh http    pytest tests/http against $FRONTEND_URL, $MENU_URL and $ORDER_URL,
#                         expecting $EXPECT_ENV behaviour
suite="${1:?usage: run-in-pod.sh unit|http}"
out=/tmp/qa
mkdir -p "$out"
cd "${QA_WORKDIR:-/work}"

case "$suite" in
  unit)
    python3 -m pytest tests/unit -q -p no:cacheprovider --junitxml="$out/junit.xml"
    ;;
  http)
    echo "Waiting for $FRONTEND_URL ..."
    i=0
    until python3 -c "import os, urllib.request; urllib.request.urlopen(os.environ['FRONTEND_URL'] + '/healthz', timeout=3)" 2>/dev/null; do
      i=$((i + 1)); [ "$i" -ge 60 ] && break; sleep 2
    done
    python3 -m pytest tests/http -q -p no:cacheprovider --junitxml="$out/junit.xml"
    ;;
  *)
    echo "unknown suite: $suite"; exit 2
    ;;
esac
rc=$?

echo "===QA-RESULTS-BEGIN==="
tar -czf - -C "$out" . | base64 -w0
echo
echo "===QA-RESULTS-END==="
exit $rc
