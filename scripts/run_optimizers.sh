#!/bin/bash
# Run All Optimization Algorithms
# Triggers immediate execution of all 4 optimizers

echo "=========================================="
echo "  RUNNING ALL OPTIMIZERS"
echo "=========================================="

NAMESPACE="dark-data"

# Create jobs from cronjobs
echo "Creating immediate jobs..."

kubectl create job --from=cronjob/pso-optimization-job pso-run-$(date +%s) -n $NAMESPACE
kubectl create job --from=cronjob/aco-optimization-job aco-run-$(date +%s) -n $NAMESPACE
kubectl create job --from=cronjob/aras-optimization-job aras-run-$(date +%s) -n $NAMESPACE
kubectl create job --from=cronjob/carbon-optimization-job carbon-run-$(date +%s) -n $NAMESPACE

echo ""
echo "Jobs created! Monitor with:"
echo "  kubectl get jobs -n $NAMESPACE"
echo "  kubectl get pods -n $NAMESPACE"
echo ""
echo "View logs:"
echo "  kubectl logs -l job-name=pso-run-xxx -n $NAMESPACE"
