# Local QuickBite AI preview (dev only)

The independent preview reads the live dev menu-service and calls Ollama on the Mac via Docker Desktop's host.docker.internal. It does not change the GitOps-managed frontend, menu, order deployments, or acceptance/production.

From the repository root:

```sh
docker build -t food-delivery/ai-assistant:dev-ollama-v2 services/ai-assistant
kind load docker-image food-delivery/ai-assistant:dev-ollama-v2 --name food-delivery
kubectl --context kind-food-delivery -n food-delivery-dev apply -k k8s/dev-ai-preview
kubectl --context kind-food-delivery -n food-delivery-dev rollout status deployment/quickbite-ai-preview
kubectl --context kind-food-delivery -n food-delivery-dev port-forward --address 127.0.0.1 svc/quickbite-ai-preview 8181:80
```

Open http://127.0.0.1:8181/ai. The temporary port-forward keeps inference accessible only on the Mac, not the existing ingress or LAN. Stop it with Ctrl+C.

```sh
curl -s http://127.0.0.1:8181/ai/recommend -H 'Content-Type: application/json' -d '{"budget":200,"diet":"veg"}'
```

The service filters the catalogue before inference, requests a JSON item ID, and resolves the result against the same eligible list. The model cannot define prices or create orders.

Unit tests: `.venv/bin/python -m pytest tests/unit/test_ai_assistant.py`.

To remove just the preview: `kubectl --context kind-food-delivery -n food-delivery-dev delete -k k8s/dev-ai-preview`.
