#!/bin/bash
# Cleanup all Dark Data resources
# Removes all K8s resources and optionally Minikube

echo "=========================================="
echo "  CLEANUP DARK DATA RESOURCES"
echo "=========================================="

NAMESPACE="dark-data"

echo "Deleting all resources in namespace $NAMESPACE..."
kubectl delete namespace $NAMESPACE --ignore-not-found

echo "Deleting persistent volumes..."
kubectl delete pv dark-data-pv dark-data-output-pv dark-data-models-pv --ignore-not-found

echo ""
read -p "Stop Minikube? (y/n): " stop_minikube
if [ "$stop_minikube" = "y" ]; then
    minikube stop
    echo "Minikube stopped."
fi

echo ""
echo "Cleanup complete!"
