#!/usr/bin/env python3
"""Helpers for scripts/qa-in-cluster.sh (standard library only, Python 3.8+).

  render <rendered.yaml> <target-env> <namespace>
      move a rendered overlay into the QA namespace; drop Ingress and Namespace objects
  copy-secret <namespace>          (stdin: Secret as JSON)  print a copy for another namespace
  runner-jobs <image> <target-env> print the unit and http test-runner Jobs
  collect <suite> <results-dir>    (stdin: pod log)  save the suite's report, print the readable log
"""
import base64
import io
import json
import os
import re
import sys
import tarfile
from xml.sax.saxutils import quoteattr

BEGIN, END = "===QA-RESULTS-BEGIN===", "===QA-RESULTS-END==="

RUNNER_JOB = """apiVersion: batch/v1
kind: Job
metadata:
  name: qa-{suite}
  labels:
    app.kubernetes.io/name: qa-{suite}
    app.kubernetes.io/part-of: food-delivery
spec:
  backoffLimit: 0                # a failing suite is a result, not something to retry
  activeDeadlineSeconds: 300
  ttlSecondsAfterFinished: 600   # safety net: Kubernetes removes the finished pod even if cleanup is skipped
  template:
    metadata:
      labels:
        app.kubernetes.io/name: qa-{suite}
        app.kubernetes.io/part-of: food-delivery
    spec:
      restartPolicy: Never
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: tests
          image: {image}
          imagePullPolicy: IfNotPresent
          args: ["{suite}"]
          env:
            - name: EXPECT_ENV
              value: "{target}"
            - name: FRONTEND_URL
              value: "http://frontend-{target}"
            - name: MENU_URL
              value: "http://menu-service-{target}"
            - name: ORDER_URL
              value: "http://order-service-{target}"
          resources:
            requests: {{ cpu: 50m, memory: 48Mi }}
            limits: {{ cpu: 500m, memory: 160Mi }}
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: ["ALL"]
          volumeMounts:
            - {{ name: tmp, mountPath: /tmp }}
      volumes:
        - name: tmp
          emptyDir: {{ sizeLimit: 32Mi }}
"""


def render(path, target, ns):
    with open(path) as f:
        docs = re.split(r"^---\s*$", f.read(), flags=re.M)
    keep = []
    for doc in docs:
        if not doc.strip():
            continue
        kind = re.search(r"^kind:\s*(\S+)", doc, re.M)
        # No Ingress: the tests talk to the Services inside the cluster, and a second Ingress for the
        # same host would clash with the real environment's.
        if kind and kind.group(1) in ("Ingress", "Namespace"):
            continue
        keep.append(doc.replace(f"namespace: food-delivery-{target}", f"namespace: {ns}").strip("\n"))
    print("\n---\n".join(keep))


def copy_secret(ns):
    s = json.load(sys.stdin)
    print(json.dumps({
        "apiVersion": "v1", "kind": "Secret", "type": s["type"],
        "metadata": {"name": s["metadata"]["name"], "namespace": ns},
        "data": s["data"],
    }))


def runner_jobs(image, target):
    print("\n---\n".join(RUNNER_JOB.format(suite=s, image=image, target=target) for s in ("unit", "http")))


def _extract(data, dest):
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        for member in t.getmembers():
            name = os.path.normpath(member.name)
            if name.startswith("..") or os.path.isabs(name) or not (member.isfile() or member.isdir()):
                raise SystemExit(f"unexpected entry in test report: {member.name}")
        try:
            t.extractall(dest, filter="data")
        except TypeError:          # Python without tar extraction filters (entries were checked above)
            t.extractall(dest)


def _smoke_junit(text, path):
    cases = re.findall(r"^(PASS|FAIL)  (.*?)(?:  \((.*)\))?$", text, re.M)
    if not cases:
        return
    failures = sum(state == "FAIL" for state, _, _ in cases)
    lines = [f'<testsuite name="smoke" tests="{len(cases)}" failures="{failures}" errors="0" skipped="0">']
    for state, name, detail in cases:
        if state == "PASS":
            lines.append(f'  <testcase classname="smoke" name={quoteattr(name)}/>')
        else:
            lines.append(f'  <testcase classname="smoke" name={quoteattr(name)}>'
                         f'<failure message={quoteattr(detail or "failed")}/></testcase>')
    lines.append("</testsuite>")
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")


def collect(suite, outdir):
    text = sys.stdin.read()
    m = re.search(re.escape(BEGIN) + r"\s*(.*?)\s*" + re.escape(END), text, re.S)
    readable = text if not m else text[:m.start()] + text[m.end():]
    for line in readable.rstrip("\n").splitlines():
        print("    " + line)
    os.makedirs(outdir, exist_ok=True)
    xml = os.path.join(outdir, suite + ".xml")
    if m and m.group(1):
        dest = os.path.join(outdir, suite)
        os.makedirs(dest, exist_ok=True)
        _extract(base64.b64decode(m.group(1)), dest)
        junit = os.path.join(dest, "junit.xml")
        if os.path.exists(junit):
            os.replace(junit, xml)
    elif suite == "smoke":
        _smoke_junit(readable, xml)


def main():
    args = sys.argv[1:]
    if len(args) == 4 and args[0] == "render":
        render(args[1], args[2], args[3])
    elif len(args) == 2 and args[0] == "copy-secret":
        copy_secret(args[1])
    elif len(args) == 3 and args[0] == "runner-jobs":
        runner_jobs(args[1], args[2])
    elif len(args) == 3 and args[0] == "collect":
        collect(args[1], args[2])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
