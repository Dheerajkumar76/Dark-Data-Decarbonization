#!/bin/bash
# Deploy All Services to Minikube
# Dark Data Decarbonization System

set -e

echo "=========================================="
echo "  DARK DATA DECARBONIZATION - DEPLOY"
echo "=========================================="

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
K8S_DIR="$PROJECT_ROOT/k8s"

# Check prerequisites
echo "[1/5] Checking prerequisites..."
command -v minikube >/dev/null 2>&1 || { echo "ERROR: minikube not found"; exit 1; }
command -v kubectl >/dev/null 2>&1 || { echo "ERROR: kubectl not found"; exit 1; }
command -v docker >/dev/null 2>&1 || { echo "ERROR: docker not found"; exit 1; }
echo "Prerequisites OK!"

# Start Minikube
echo "[2/5] Starting Minikube..."
if ! minikube status | grep -q "Running"; then
    minikube start --cpus=4 --memory=8192 --driver=docker
fi
echo "Minikube running!"

# Configure Docker to use Minikube's daemon
echo "[3/5] Configuring Docker..."
eval $(minikube docker-env)

# Build Docker images
echo "[4/5] Building Docker images..."
SERVICES="inference pso aco aras carbon calculators dashboard monitoring"
for svc in $SERVICES; do
    if [ "$svc" = "pso" ] || [ "$svc" = "aco" ] || [ "$svc" = "aras" ] || [ "$svc" = "carbon" ]; then
        DOCKER_PATH="$PROJECT_ROOT/services/optimization/$svc"
    else
        DOCKER_PATH="$PROJECT_ROOT/services/$svc"
    fi
    
    if [ -f "$DOCKER_PATH/Dockerfile" ]; then
        echo "Building dark-data/$svc..."
        docker build -t "dark-data/$svc:latest" "$DOCKER_PATH"
    fi
done
echo "Images built!"

# Deploy K8s manifests
echo "[5/5] Deploying to Kubernetes..."
kubectl apply -f "$K8S_DIR/00-namespace.yaml"
sleep 2
for manifest in "$K8S_DIR"/*.yaml; do
    echo "Applying $(basename $manifest)..."
    kubectl apply -f "$manifest"
done

echo ""
echo "=========================================="
echo "  DEPLOYMENT COMPLETE!"
echo "=========================================="
echo ""
echo "Access services:"
echo "  Dashboard:  minikube service dark-data-dashboard -n dark-data"
echo "  Grafana:    minikube service grafana -n dark-data"
echo "  Prometheus: minikube service prometheus -n dark-data"
echo ""
echo "Grafana Login: admin / darkdata123"
