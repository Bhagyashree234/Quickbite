#!/usr/bin/env bash
set -euo pipefail
: "${GIT_REPO_URL:?Set GIT_REPO_URL to your Git repository URL}"
curl -sfL https://get.k3s.io | sh -
sudo kubectl wait --for=condition=Ready node --all --timeout=180s
sudo kubectl create namespace argocd --dry-run=client -o yaml | sudo kubectl apply -f -
sudo kubectl apply -n argocd --server-side --force-conflicts -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
sudo kubectl rollout status deployment/argocd-server -n argocd --timeout=300s
sed "s|https://github.com/REPLACE_OWNER/REPLACE_REPO.git|${GIT_REPO_URL}|" deploy/argocd-application.yaml | sudo kubectl apply -f -
echo 'Argo CD installed. Use kubectl port-forward svc/argocd-server -n argocd 8080:443 and retrieve initial admin password from the argocd-initial-admin-secret.'
