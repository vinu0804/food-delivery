# QA test-runner image (lightweight): unit/API tests and HTTP end-to-end tests, no browser.
# Built on the same python:3.12-slim base as the services, so it adds only ~20 MB on top of it.
# scripts/qa-in-cluster.sh runs it as short-lived pods; each pod runs one suite and exits.
# Build from the repository root:
#   docker build -f tests/Dockerfile -t food-delivery/qa-runner:local .
FROM python:3.12-slim

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /work
COPY tests/requirements.txt tests/requirements.txt
# Everything in tests/requirements.txt except Playwright (the browser tests don't run in the pods)
RUN grep -iv '^playwright' tests/requirements.txt > /tmp/req.txt \
 && pip install -r /tmp/req.txt && rm /tmp/req.txt

# The unit tests import the services' code directly, so both folders go in.
COPY services/ services/
COPY tests/ tests/
RUN chmod -R a+rX /work && chmod a+x tests/run-in-pod.sh \
 && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin qa

USER 10001
ENTRYPOINT ["/work/tests/run-in-pod.sh"]
