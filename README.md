# QuickBite: Food Delivery on Kubernetes (Kustomize, dev / acc / prod)

Three Flask microservices behind one nginx Ingress, deployed to three environments from a single Kustomize base.

```
                 ┌──────────── Ingress (class: nginx) ─────────────┐
 browser ──────► │ host: dev.food-delivery.local / acc… / food-…   │
                 │   /            → frontend-<env>      :80 → 8080 │
                 │   /api/menu    → menu-service-<env>  :80 → 8080 │
                 │   /api/orders  → order-service-<env> :80 → 8080 │
                 └─────────────────────────────────────────────────┘
```

The frontend page is rendered with `APP_ENV` and shows it as a coloured badge. The browser calls `/api/menu` and `/api/orders` via **relative paths**, so the Ingress routes those calls to the backends and no CORS or service URLs need to be configured.

## Quick start (one command)

Needs Docker Desktop running. kind and kubectl are installed via Homebrew if missing.

```bash
./scripts/setup-cluster.sh          # cluster + ingress + images + dev environment
./scripts/setup-cluster.sh all      # same, but deploys dev, acc and prod
```
Then open http://dev.food-delivery.local. To remove everything: `./scripts/teardown.sh`.

The manual steps the script performs are in section 3.

## 1. Project tree

```
food-delivery/
├── README.md
├── kind-config.yaml
├── scripts/
│   ├── setup-cluster.sh         # one-shot: kind cluster + ingress + images + deploy
│   ├── teardown.sh              # delete the kind cluster
│   ├── build-images.sh          # docker build (+ load into kind/minikube)
│   └── deploy.sh                # create namespace + kubectl apply -k
├── services/
│   ├── frontend/
│   │   ├── Dockerfile
│   │   ├── .dockerignore
│   │   ├── requirements.txt
│   │   ├── app.py               # GET /, /config.json, /healthz, /ready
│   │   └── templates/index.html # menu, cart, checkout, env badge
│   ├── menu-service/
│   │   ├── Dockerfile
│   │   ├── .dockerignore
│   │   ├── requirements.txt
│   │   └── app.py               # GET /api/menu, /api/menu/<id>, /healthz, /ready
│   └── order-service/
│       ├── Dockerfile
│       ├── .dockerignore
│       ├── requirements.txt
│       └── app.py               # POST /api/orders, GET /api/orders[/<id>], /healthz, /ready
└── k8s/
    ├── base/
    │   ├── kustomization.yaml
    │   ├── deployment-frontend.yaml
    │   ├── deployment-menu-service.yaml
    │   ├── deployment-order-service.yaml
    │   ├── service-frontend.yaml
    │   ├── service-menu-service.yaml
    │   ├── service-order-service.yaml
    │   └── ingress.yaml
    └── environments/
        ├── dev/  { kustomization.yaml, patches.yaml }
        ├── acc/  { kustomization.yaml, patches.yaml }
        └── prod/ { kustomization.yaml, patches.yaml }
```

## 2. What each overlay changes

| | dev | acc | prod |
|---|---|---|---|
| Namespace | `food-delivery-dev` | `food-delivery-acc` | `food-delivery-prod` |
| Name suffix | `-dev` | `-acc` | `-prod` |
| `APP_ENV` | `dev` | `acc` | `prod` |
| Replicas (frontend / menu / order) | 1 / 1 / 1 | **2** / 1 / 1 | **3 / 3 / 3** |
| Limits (CPU / memory) | 200m / 128Mi | 200m / 128Mi | **1 / 512Mi** (requests 250m / 256Mi) |
| Ingress host | `dev.food-delivery.local` | `acc.food-delivery.local` | `food-delivery.local` |

How it works:
- `nameSuffix` renames every resource, and Kustomize rewrites the Ingress backend `service.name` references to match (`frontend` → `frontend-dev`).
- `patches.yaml` is a multi-document strategic-merge patch. `env` and `containers` merge by `name`, so only `APP_ENV` (and in prod, `resources`) change.
- The Ingress host is set by a JSON 6902 patch (`op: add /spec/rules/0/host`) inline in `kustomization.yaml`. A strategic merge can't do this, because it would replace the whole `rules` list.
- Replica counts use Kustomize's `replicas:` field, and image tags are pinned per environment with `images:`. To promote a release, bump `newTag` in one overlay.
- Environment labels are added with `includeSelectors: false`, so Deployment selectors (which can't be changed) stay stable.

## 3. Local setup guide

### Prerequisites
Docker, `kubectl` ≥ 1.27 (which bundles Kustomize v5), and either **kind** or **minikube**.

### Step 1: Create a cluster and install the nginx ingress controller

**kind**
```bash
kind create cluster --config kind-config.yaml
kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/main/deploy/static/provider/kind/deploy.yaml
kubectl -n ingress-nginx wait --for=condition=ready pod \
  -l app.kubernetes.io/component=controller --timeout=180s
```

**minikube**
```bash
minikube start --cpus=4 --memory=6g
minikube addons enable ingress
```

### Step 2: Build the images (and load them into the cluster)
```bash
./scripts/build-images.sh kind        # or: ./scripts/build-images.sh minikube
```
Manual equivalent:
```bash
docker build -t food-delivery/frontend:1.0.0      services/frontend
docker build -t food-delivery/menu-service:1.0.0  services/menu-service
docker build -t food-delivery/order-service:1.0.0 services/order-service
kind load docker-image food-delivery/frontend:1.0.0 food-delivery/menu-service:1.0.0 \
  food-delivery/order-service:1.0.0 --name food-delivery
```

### Step 3: Create the namespaces
```bash
kubectl create namespace food-delivery-dev
kubectl create namespace food-delivery-acc
kubectl create namespace food-delivery-prod
```

### Step 4: Preview, then apply an environment
```bash
kubectl kustomize k8s/environments/dev          # render without applying
kubectl diff -k k8s/environments/dev            # see what would change

kubectl apply -k k8s/environments/dev
kubectl apply -k k8s/environments/acc
kubectl apply -k k8s/environments/prod
```
Or run `./scripts/deploy.sh dev`, which creates the namespace if needed, applies the overlay and waits for rollouts.

### Step 5: Point the hostnames at the ingress
- **kind** (ports mapped to localhost): `127.0.0.1`
- **minikube**: `$(minikube ip)` on Linux; on macOS/Windows with the Docker driver, run `minikube tunnel` and use `127.0.0.1`

```bash
echo "127.0.0.1 dev.food-delivery.local acc.food-delivery.local food-delivery.local" | sudo tee -a /etc/hosts
```

### Step 6: Verify
```bash
kubectl -n food-delivery-dev get deploy,svc,ingress,pods
curl -s http://dev.food-delivery.local/api/menu | head -c 200; echo
curl -s -X POST http://dev.food-delivery.local/api/orders \
  -H 'Content-Type: application/json' \
  -d '{"customer":"alice","items":[{"id":1,"quantity":2},{"id":6,"quantity":1}]}'
# → {"order_id":"ORD-…","status":"CONFIRMED","environment":"dev",…}
```
Open http://dev.food-delivery.local, http://acc.food-delivery.local and http://food-delivery.local. Each page shows its own environment badge.

### Teardown
```bash
kubectl delete -k k8s/environments/dev     # repeat for acc / prod
kind delete cluster --name food-delivery    # or: minikube delete
```

## 4. Notes and next steps
- **ingress-nginx is retired.** Upstream maintenance of the community controller ended in March 2026. It still works for a local lab like this one, but for real clusters, plan a move to a maintained controller or the Gateway API (`HTTPRoute` maps 1:1 onto these three paths).
- **order-service keeps orders in memory per pod.** Order placement works at any replica count. `GET /api/orders/<id>` only finds orders made on the same pod, so add Redis/Postgres before relying on lookups in acc or prod.
- Containers run as UID 10001 with a read-only root filesystem, all capabilities dropped and the RuntimeDefault seccomp profile. Gunicorn uses `/dev/shm` for its worker heartbeat files.
- For prod, the natural next steps are `PodDisruptionBudget`s, a `HorizontalPodAutoscaler`, `topologySpreadConstraints`, TLS on the Ingress and `NetworkPolicy`s.

## 5. GitOps with Argo CD

Argo CD runs in the cluster, watches your Git repo, and keeps each environment in sync with its Kustomize overlay.
Argo CD itself is installed from the official Helm chart (`argocd/values.yaml`).

| App | Source path | Namespace | Sync |
|---|---|---|---|
| `food-delivery-dev` | `k8s/environments/dev` | `food-delivery-dev` | automatic, self-heal, prune |
| `food-delivery-acc` | `k8s/environments/acc` | `food-delivery-acc` | automatic, self-heal, prune |
| `food-delivery-prod` | `k8s/environments/prod` | `food-delivery-prod` | manual (click **Sync**) |

### One-time setup
```bash
# 1. put the project in your Git repo
cd ~/Documents/food-delivery
git init -b main
git add .
git commit -m "QuickBite on Kubernetes"
git remote add origin https://github.com/<your-user>/<your-repo>.git
git push -u origin main

# 2. install Argo CD and connect it to the repo (private repo: export GITHUB_TOKEN=... first)
./scripts/setup-argocd.sh https://github.com/<your-user>/<your-repo>.git main
```
Open http://argocd.food-delivery.local and sign in as `admin` with the password the script prints.

### Day-to-day
- **Change config** (replicas, env vars, limits): edit `k8s/...`, then `git commit` and `git push`. Argo CD applies it to dev and acc within about a minute. For prod, click **Sync**.
- **Change code**: run `./scripts/build-images.sh kind`, then either
  - restart the pods to pick up the same tag: `kubectl -n food-delivery-dev rollout restart deployment`, or
  - (proper GitOps) build a new tag (`TAG=1.1.0 ./scripts/build-images.sh kind`), set `newTag: 1.1.0` in the overlay, and push.
- Manual `kubectl edit` changes in dev and acc are reverted automatically (self-heal); Git is the source of truth.
- `./scripts/setup-cluster.sh` still builds and loads images, but skips `kubectl apply` for any environment Argo CD manages.
