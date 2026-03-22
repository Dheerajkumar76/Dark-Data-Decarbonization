#!/bin/bash
# View Status - Show all pods, services, jobs
# Dark Data Decarbonization System

echo "=========================================="
echo "  DARK DATA SYSTEM STATUS"
echo "=========================================="

NAMESPACE="dark-data"

echo ""
echo "=== PODS ==="
kubectl get pods -n $NAMESPACE -o wide

echo ""
echo "=== SERVICES ==="
kubectl get svc -n $NAMESPACE

echo ""
echo "=== JOBS ==="
kubectl get jobs -n $NAMESPACE

echo ""
echo "=== CRONJOBS ==="
kubectl get cronjobs -n $NAMESPACE

echo ""
echo "=== RECENT LOGS (Dashboard) ==="
kubectl logs -l app=dark-data-dashboard -n $NAMESPACE --tail=10 2>/dev/null || echo "No dashboard logs"

echo ""
echo "=========================================="
echo "  ACCESS URLS"
echo "=========================================="
echo "  minikube service dark-data-dashboard -n $NAMESPACE"
echo "  minikube service grafana -n $NAMESPACE"
echo "  minikube service prometheus -n $NAMESPACE"
