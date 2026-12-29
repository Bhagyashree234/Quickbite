# QuickBite — DevSecOps + GitOps assignment

QuickBite is a small food-discovery and ordering application built with FastAPI, Jinja2, vanilla JavaScript and SQLite. It includes a responsive storefront, restaurant search/filtering, menu pages, browser cart, checkout, order tracking, a simple operations dashboard and JSON APIs.

## Architecture

```text
Developer push / Pull request
        |
        v
GitHub Actions: Ruff -> Pytest -> Bandit -> pip-audit -> Gitleaks -> Semgrep
        |                         Checkov -> Hadolint -> Trivy -> SBOM
        | main branch only, after all gates pass
        v
Docker build -> Amazon ECR Public (immutable Git SHA tag; AWS OIDC)
        |
        v
GitHub Actions commits image tag into deploy/app/kustomization.yaml
        |
        v
Argo CD watches Git -> K3s reconciles Kubernetes manifests (GitOps)
        |
        +--> QuickBite (FastAPI + Jinja + SQLite PVC)
        +--> Prometheus -> Grafana
        +--> CloudWatch Agent on EC2 host -> CloudWatch Metrics/Logs
```

## Run locally

Requirements: Python 3.12+.

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1 | macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
python -m uvicorn app.main:app --reload
```

Run these commands from the folder that contains `requirements.txt`.

Open http://127.0.0.1:8000. Demo orders persist in `data/quickbite.db` inside the project; set `DATABASE_PATH` to use another file (the container image uses `/data/quickbite.db`). API docs: `/docs`; health: `/api/health`; metrics: `/metrics`; operations dashboard: `/admin`.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
ruff check app tests
bandit -r app -ll
pip-audit -r requirements.txt
```

Integration tests use a temporary SQLite database and cover startup/health, restaurant/menu retrieval, order creation/readback, input validation, status changes and storefront rendering.

## Docker

```bash
docker build -t quickbite:local .
docker run --rm -p 8000:8000 -v quickbite-data:/data quickbite:local
```

## AWS + GitHub Actions setup

1. Push this repository to GitHub and set the default branch to `main`.
2. Create an ECR Public repository in `us-east-1` (or let the role create it, then create it once in the console/CLI if needed). ECR Public requires the us-east-1 control plane. The public repository alias is visible in the ECR Public console.
3. Create the GitHub OIDC identity provider in IAM: provider URL `https://token.actions.githubusercontent.com`, audience `sts.amazonaws.com`. Configure an IAM role trust policy from `docs/aws-oidc-trust-policy.json`, replacing ACCOUNT_ID, OWNER and REPO. Scope it to `refs/heads/main`.
4. Attach a least-privilege permissions policy based on `docs/aws-ecr-public-policy.json`. For a pre-created repository, remove `CreateRepository`.
5. In GitHub repository Settings → Secrets and variables → Actions → Variables, add `AWS_GITHUB_ACTIONS_ROLE_ARN` (role ARN) and `ECR_PUBLIC_ALIAS` (your ECR Public registry alias). Do not add AWS access keys.
6. Edit `deploy/app/kustomization.yaml` initial `newName` to `public.ecr.aws/<YOUR_ALIAS>/quickbite`; set the Argo CD repo URL in `deploy/argocd-application.yaml` or pass it to the install script. Commit and push.
7. The workflow runs on PRs for validation. A successful push to `main` builds and scans, pushes the immutable `${GITHUB_SHA}` image, then commits the new image tag into the GitOps manifest. Argo CD polls Git and reconciles K3s. GitHub Actions does not run `kubectl` against the cluster.

The workflow uses OIDC short-lived credentials rather than long-lived AWS keys. Restrict the trust policy to your exact repo and branch. See [GitHub OIDC guidance](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws).

## K3s and Argo CD on a small EC2 host

Use an Ubuntu or Amazon Linux EC2 instance sized for the demo (2 vCPU / 4 GiB RAM is a more comfortable minimum if running app + monitoring together; smaller instances may need monitoring components split out). This is not guaranteed free-tier. Keep Argo CD, Prometheus and Grafana ClusterIP-only and access with SSH/SSM port-forwarding. Do not expose their admin ports publicly.

```bash
# On the EC2 host, install K3s and Argo CD after setting GIT_REPO_URL
export GIT_REPO_URL=https://github.com/OWNER/REPO.git
bash scripts/install-k3s-argocd.sh

# App is exposed on NodePort 30080. Restrict inbound 30080 to your IP in the EC2 security group.
sudo kubectl get pods -A
sudo kubectl get applications -n argocd

# Access Argo CD UI locally through SSH tunnel / port-forward
sudo kubectl port-forward svc/argocd-server -n argocd 8080:443
# In another terminal: sudo kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d; echo

# Access Grafana and Prometheus locally; Grafana secret is created separately below
sudo kubectl port-forward svc/grafana -n monitoring 3000:3000
sudo kubectl port-forward svc/prometheus -n monitoring 9090:9090
```

## Monitoring installation

Apply the Prometheus config and workload after app namespace is running:

```bash
sudo kubectl create namespace monitoring --dry-run=client -o yaml | sudo kubectl apply -f -
# Create the Grafana password first, without committing it:
sudo kubectl create secret generic grafana-admin -n monitoring --from-literal=password='USE-A-LONG-RANDOM-PASSWORD'
sudo kubectl apply -f deploy/monitoring/prometheus-config.yaml
sudo kubectl apply -f deploy/monitoring/prometheus.yaml
```

Prometheus discovers pods labelled `app=quickbite` and scrapes `/metrics`. Grafana is intentionally ClusterIP-only. Add Prometheus as a Grafana data source URL `http://prometheus.monitoring.svc.cluster.local:9090`. Import `deploy/monitoring/quickbite-dashboard.json` or build panels with `quickbite_orders_created_total`, `quickbite_menu_items`, and `http_requests_total`. For a demo, the Prometheus data directory is ephemeral; use a PVC for durable metrics in a longer-lived environment.

## CloudWatch

Attach an EC2 instance profile with `CloudWatchAgentServerPolicy` to the K3s host. Install the CloudWatch Agent on the host and follow `deploy/cloudwatch/README.md` using `deploy/cloudwatch/agent-config.json`. The agent sends host CPU/memory/disk and system logs to CloudWatch. For Kubernetes pod logs, configure Fluent Bit / CloudWatch Container Insights separately; the included agent config is host-level monitoring.

## Security controls included

- Non-root application container, read-only root filesystem, dropped Linux capabilities, resource requests/limits, seccomp RuntimeDefault.
- Kubernetes namespace Pod Security `restricted`, PVC for SQLite, health probes and basic NetworkPolicy.
- PR and main pipeline gates: Ruff, pytest, Bandit, pip-audit, Gitleaks, Semgrep, Checkov, Hadolint, Trivy filesystem/image scan, SPDX SBOM. HIGH/CRITICAL Trivy findings fail the build (image scan: only findings that have a fix available).
- Immutable image tags based on commit SHA; GitOps-only cluster reconciliation; AWS OIDC.

## Demo flow (3–5 minutes)

1. Open QuickBite, search/filter restaurants, open a menu and add an item to the cart.
2. Place a demo order and show the order confirmation/tracking page.
3. Open `/admin` and show the order in the operations dashboard.
4. Open `/docs`, `/api/health` and `/metrics`.
5. Push a small UI or API change; show GitHub Actions security/test gates, ECR image SHA, GitOps commit and Argo CD Synced/Healthy.
6. Show Prometheus metrics/Grafana and CloudWatch host metrics/log group.

## Important demo limitations

This is an interview/demo application, not a production food-commerce platform. Checkout is simulated (no payment gateway), there is no authentication/authorization on the demo admin/status APIs, SQLite is single-writer/single-replica, and image assets are served from Unsplash URLs. Before production: add user/admin auth, CSRF protection and rate limiting, real payment integration, secrets management, backups, TLS/Ingress, durable monitoring storage, image provenance/signing, pinned action SHAs, dependency update automation and stronger network policies.
