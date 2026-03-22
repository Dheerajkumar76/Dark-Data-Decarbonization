#!/bin/bash
# Setup WattTime Credentials
# Creates K8s secret for Carbon-Aware optimizer

echo "=========================================="
echo "  WATTTIME CREDENTIALS SETUP"
echo "=========================================="

NAMESPACE="dark-data"

read -p "WattTime Username: " WATTTIME_USER
read -s -p "WattTime Password: " WATTTIME_PASS
echo ""

# Delete existing secret
kubectl delete secret watttime-credentials -n $NAMESPACE --ignore-not-found

# Create new secret
kubectl create secret generic watttime-credentials \
    --from-literal=username="$WATTTIME_USER" \
    --from-literal=password="$WATTTIME_PASS" \
    -n $NAMESPACE

echo ""
echo "WattTime credentials configured!"
echo "Restart carbon optimizer to apply:"
echo "  kubectl rollout restart deployment/carbon-optimizer -n $NAMESPACE"
