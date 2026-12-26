# Local QuickBite AI preview (dev only)

The independent preview reads the live dev menu-service and calls Ollama on the Mac via Docker Desktop's host.docker.internal. It does not change the GitOps-managed frontend, menu, order deployments, or acceptance/production.

From the repository root:

```sh
docker build -t food-delivery/ai-assistant:dev-ollama-v3 services/ai-assistant
kind load docker-image food-delivery/ai-assistant:dev-ollama-v3 --name food-delivery
kubectl --context kind-food-delivery -n food-delivery-dev apply -k k8s/dev-ai-preview
kubectl --context kind-food-delivery -n food-delivery-dev rollout status deployment/quickbite-ai-preview
kubectl --context kind-food-delivery -n food-delivery-dev port-forward --address 127.0.0.1 svc/quickbite-ai-preview 8181:80
```

Open http://127.0.0.1:8181/ai. The temporary port-forward is a localhost-only fallback. Stop it with Ctrl+C.

```sh
curl -s http://127.0.0.1:8181/ai/recommend -H 'Content-Type: application/json' -d '{"budget":200,"diet":"veg"}'
```

The service filters the catalogue before inference, requests a JSON item ID, and resolves the result against the same eligible list. The model cannot define prices or create orders.

Unit tests: `.venv/bin/python -m pytest tests/unit/test_ai_assistant.py`.

To remove just the preview: `kubectl --context kind-food-delivery -n food-delivery-dev delete -k k8s/dev-ai-preview`.

## Branch-backed dev URL (Argo CD)

Push the AI-only `dev` branch to the existing Git repository, then create the
separate Argo CD application once:

```sh
kubectl --context kind-food-delivery -n argocd apply -f argocd/ai-preview-application.yaml
kubectl --context kind-food-delivery -n argocd get application food-delivery-ai-dev
```

Open http://dev.food-delivery.local/ai using the existing local hostname mapping.
The AI application tracks `dev`, not `main`; the dev storefront also tracks
`dev`. Acceptance tracks `preprod` (initialized from the unchanged main baseline); production tracks `main`.
This local kind preview uses a preloaded image; rebuild and load a new uniquely
tagged image and commit its tag to the dev manifest for future code changes.
Ollama stays local on the Mac. No cloud inference or external registry upload is
needed for this preview.

## Dev storefront navigation

The dev overlay uses a separate local frontend image with the **Ask AI** link.
The AI page has an explicit **Back to Home** link. Build and load the frontend
before syncing the dev storefront:

```sh
docker build -t food-delivery/frontend:dev-ai-navigation-v1 services/frontend
kind load docker-image food-delivery/frontend:dev-ai-navigation-v1 --name food-delivery
```

The ApplicationSet selects the separate dev branch for the storefront while
acceptance tracks the `preprod` branch and production retains `main`. The existing main-branch CI
and promotion workflow do not yet build or promote these local AI images.
Use a branch-specific registry build pipeline before promoting this version.

The existing promotion workflow still reads/writes main; update it for these branch revisions before using it for promotion.
