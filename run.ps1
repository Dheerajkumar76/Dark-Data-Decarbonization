# Dark Data Decarbonization - Master Run Script
# Complete Minikube Deployment with one command

param(
    [Parameter(Position=0)]
    [ValidateSet("deploy", "status", "dashboard", "grafana", "prometheus", "run-optimizers", "cleanup", "logs", "build", "help", "")]
    [string]$Command = "deploy",
    [string]$WattTimeUsername = "",
    [string]$WattTimePassword = "",
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"
$PROJECT_ROOT = Split-Path -Parent $MyInvocation.MyCommand.Path
$K8S_DIR = Join-Path $PROJECT_ROOT "k8s"
$SERVICES_DIR = Join-Path $PROJECT_ROOT "services"
$DATA_DIR = Join-Path $PROJECT_ROOT "phase1_artifacts\data"
$MODELS_DIR = Join-Path $PROJECT_ROOT "phase1_artifacts\models"
$METADATA_DIR = Join-Path $PROJECT_ROOT "phase1_artifacts\metadata"

# Add Minikube to PATH if not already there
$minikubePath = "C:\Program Files\Kubernetes\Minikube"
if ($env:Path -notlike "*$minikubePath*") {
    $env:Path = "$minikubePath;$env:Path"
}

# Help function
function Show-Help {
    Write-Host "=========================================" -ForegroundColor Cyan
    Write-Host "Dark Data Decarbonization - Phase 2" -ForegroundColor Cyan
    Write-Host "=========================================" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "Usage: .\run.ps1 <command> [options]" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "Commands:" -ForegroundColor Green
    Write-Host "  deploy          Full deployment to Minikube (default)"
    Write-Host "  build           Build Docker images only"
    Write-Host "  status          Show deployment status"
    Write-Host "  dashboard       Open Flask dashboard in browser"
    Write-Host "  grafana         Open Grafana dashboard in browser"
    Write-Host "  prometheus      Open Prometheus in browser"
    Write-Host "  run-optimizers  Trigger all optimization algorithms"
    Write-Host "  cleanup         Remove all resources from Minikube"
    Write-Host "  logs            View logs from all pods"
    Write-Host "  help            Show this help message"
    Write-Host ""
    Write-Host "Options:" -ForegroundColor Green
    Write-Host "  -WattTimeUsername  WattTime API username"
    Write-Host "  -WattTimePassword  WattTime API password"
    Write-Host "  -SkipBuild         Skip Docker image building"
    Write-Host ""
    Write-Host "Examples:" -ForegroundColor Green
    Write-Host "  .\run.ps1 deploy"
    Write-Host "  .\run.ps1 deploy -SkipBuild"
    Write-Host "  .\run.ps1 build"
    Write-Host "  .\run.ps1 status"
    Write-Host "  .\run.ps1 dashboard"
}

# Build Docker images function
function Build-DockerImages {
    Write-Host "=========================================" -ForegroundColor Cyan
    Write-Host "Building Docker Images" -ForegroundColor Cyan
    Write-Host "=========================================" -ForegroundColor Cyan
    
    # Copy watttime_client.py to carbon optimizer directory (needed for build)
    $wattTimeClient = "$SERVICES_DIR\calculators\watttime_client.py"
    $carbonDir = "$SERVICES_DIR\optimization\carbon"
    if ((Test-Path $wattTimeClient) -and (Test-Path $carbonDir)) {
        Copy-Item $wattTimeClient "$carbonDir\watttime_client.py" -Force
        Write-Host "Copied watttime_client.py to carbon optimizer" -ForegroundColor Cyan
    }
    
    $images = @(
        @{Name="dark-data/inference"; Path="$SERVICES_DIR\inference"},
        @{Name="dark-data/dashboard"; Path="$SERVICES_DIR\dashboard"},
        @{Name="dark-data/calculators"; Path="$SERVICES_DIR\calculators"},
        @{Name="dark-data/monitoring"; Path="$SERVICES_DIR\monitoring"},
        @{Name="dark-data/pso"; Path="$SERVICES_DIR\optimization\pso"},
        @{Name="dark-data/aco"; Path="$SERVICES_DIR\optimization\aco"},
        @{Name="dark-data/aras"; Path="$SERVICES_DIR\optimization\aras"},
        @{Name="dark-data/carbon"; Path="$SERVICES_DIR\optimization\carbon"}
    )
    
    foreach ($img in $images) {
        if (Test-Path $img.Path) {
            Write-Host "`nBuilding $($img.Name)..." -ForegroundColor Yellow
            minikube image build -t "$($img.Name):latest" $img.Path
            if ($LASTEXITCODE -ne 0) {
                Write-Host "WARNING: Failed to build $($img.Name)" -ForegroundColor Red
            } else {
                Write-Host "Built $($img.Name) successfully" -ForegroundColor Green
            }
        } else {
            Write-Host "WARNING: Path not found: $($img.Path)" -ForegroundColor Yellow
        }
    }
    
    Write-Host "`nDocker images built!" -ForegroundColor Green
}

# Copy data to Minikube function
function Copy-DataToMinikube {
    Write-Host "`nCopying data files to Minikube..." -ForegroundColor Yellow
    
    # Create directories in Minikube
    minikube ssh "sudo mkdir -p /data/dark-data/models /data/dark-data/output /data/dark-data/metadata && sudo chmod -R 777 /data"
    
    # Copy data files
    if (Test-Path $DATA_DIR) {
        Get-ChildItem $DATA_DIR -File | ForEach-Object {
            Write-Host "  Copying $($_.Name)..." -ForegroundColor Cyan
            minikube cp "$($_.FullName)" "/data/dark-data/$($_.Name)"
        }
    }
    
    # Copy model files
    if (Test-Path $MODELS_DIR) {
        Get-ChildItem $MODELS_DIR -File | ForEach-Object {
            Write-Host "  Copying model: $($_.Name)..." -ForegroundColor Cyan
            minikube cp "$($_.FullName)" "/data/dark-data/models/$($_.Name)"
        }
    }
    
    # Copy metadata files
    if (Test-Path $METADATA_DIR) {
        Get-ChildItem $METADATA_DIR -File | ForEach-Object {
            Write-Host "  Copying metadata: $($_.Name)..." -ForegroundColor Cyan
            minikube cp "$($_.FullName)" "/data/dark-data/metadata/$($_.Name)"
        }
    }
    
    Write-Host "Data files copied!" -ForegroundColor Green
}

# Status function
function Show-Status {
    Write-Host "=========================================" -ForegroundColor Cyan
    Write-Host "Deployment Status" -ForegroundColor Cyan
    Write-Host "=========================================" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "--- Pods ---" -ForegroundColor Yellow
    kubectl get pods -n dark-data -o wide
    Write-Host ""
    Write-Host "--- Services ---" -ForegroundColor Yellow
    kubectl get svc -n dark-data
    Write-Host ""
    Write-Host "--- CronJobs ---" -ForegroundColor Yellow
    kubectl get cronjobs -n dark-data
    Write-Host ""
    Write-Host "--- Jobs ---" -ForegroundColor Yellow
    kubectl get jobs -n dark-data
}

# Open dashboard function
function Open-Dashboard {
    Write-Host "Opening Flask Dashboard at http://localhost:5000 ..." -ForegroundColor Yellow
    Write-Host "Press Ctrl+C to stop port forwarding" -ForegroundColor Cyan
    Start-Process "cmd" -ArgumentList "/c", "start http://localhost:5000"
    kubectl port-forward svc/dashboard 5000:5000 -n dark-data
}

# Open Grafana function
function Open-Grafana {
    Write-Host "Opening Grafana Dashboard at http://localhost:3000 ..." -ForegroundColor Yellow
    Write-Host "Credentials: admin / darkdata123" -ForegroundColor Cyan
    Write-Host "Press Ctrl+C to stop port forwarding" -ForegroundColor Cyan
    Start-Process "cmd" -ArgumentList "/c", "start http://localhost:3000"
    kubectl port-forward svc/grafana 3000:3000 -n dark-data
}

# Open Prometheus function
function Open-Prometheus {
    Write-Host "Opening Prometheus at http://localhost:9090 ..." -ForegroundColor Yellow
    Write-Host "Press Ctrl+C to stop port forwarding" -ForegroundColor Cyan
    Start-Process "cmd" -ArgumentList "/c", "start http://localhost:9090"
    kubectl port-forward svc/prometheus 9090:9090 -n dark-data
}

# Run optimizers function
function Run-Optimizers {
    Write-Host "=========================================" -ForegroundColor Cyan
    Write-Host "Triggering All Optimization Algorithms" -ForegroundColor Cyan
    Write-Host "=========================================" -ForegroundColor Cyan
    
    $timestamp = Get-Date -Format "yyyyMMddHHmmss"
    
    Write-Host "Starting PSO optimization..." -ForegroundColor Yellow
    kubectl create job --from=cronjob/pso-optimization-job "pso-$timestamp" -n dark-data 2>$null
    
    Write-Host "Starting ACO optimization..." -ForegroundColor Yellow
    kubectl create job --from=cronjob/aco-optimization-job "aco-$timestamp" -n dark-data 2>$null
    
    Write-Host "Starting ARAS optimization..." -ForegroundColor Yellow
    kubectl create job --from=cronjob/aras-optimization-job "aras-$timestamp" -n dark-data 2>$null
    
    Write-Host "Starting Carbon-Aware optimization..." -ForegroundColor Yellow
    kubectl create job --from=cronjob/carbon-optimization-job "carbon-$timestamp" -n dark-data 2>$null
    
    Write-Host ""
    Write-Host "All optimizers triggered! Check status with:" -ForegroundColor Green
    Write-Host "  .\run.ps1 status" -ForegroundColor White
}

# Cleanup function
function Remove-Deployment {
    Write-Host "=========================================" -ForegroundColor Cyan
    Write-Host "Cleaning Up Resources" -ForegroundColor Cyan
    Write-Host "=========================================" -ForegroundColor Cyan
    
    $confirm = Read-Host "Are you sure you want to delete all resources? (y/n)"
    if ($confirm -ne "y") {
        Write-Host "Cancelled." -ForegroundColor Yellow
        return
    }
    
    Write-Host "Deleting namespace dark-data..." -ForegroundColor Yellow
    kubectl delete namespace dark-data --ignore-not-found
    
    Write-Host "Cleanup complete!" -ForegroundColor Green
}

# Show logs function
function Show-Logs {
    Write-Host "=========================================" -ForegroundColor Cyan
    Write-Host "Recent Logs" -ForegroundColor Cyan
    Write-Host "=========================================" -ForegroundColor Cyan
    
    $pods = kubectl get pods -n dark-data -o jsonpath='{.items[*].metadata.name}' 2>$null
    foreach ($pod in $pods.Split(" ")) {
        if ($pod) {
            Write-Host "`n--- $pod ---" -ForegroundColor Yellow
            kubectl logs $pod -n dark-data --tail=10 2>$null
        }
    }
}

# Handle commands
switch ($Command) {
    "help" { Show-Help; exit 0 }
    "build" { 
        # Ensure Minikube is running for builds
        $minikubeStatus = minikube status --format='{{.Host}}' 2>$null
        if ($minikubeStatus -ne "Running") {
            Write-Host "Starting Minikube for image builds..." -ForegroundColor Yellow
            minikube start --cpus=4 --memory=6144 --driver=docker
        }
        Build-DockerImages
        exit 0 
    }
    "status" { Show-Status; exit 0 }
    "dashboard" { Open-Dashboard; exit 0 }
    "grafana" { Open-Grafana; exit 0 }
    "prometheus" { Open-Prometheus; exit 0 }
    "run-optimizers" { Run-Optimizers; exit 0 }
    "cleanup" { Remove-Deployment; exit 0 }
    "logs" { Show-Logs; exit 0 }
    "deploy" { } # Continue with deployment below
    "" { } # Default to deploy
}

# Full deployment starts here
Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "Dark Data Decarbonization - Phase 2" -ForegroundColor Cyan
Write-Host "Minikube Deployment" -ForegroundColor Cyan
Write-Host "=========================================" -ForegroundColor Cyan

Write-Host "`nData directory: $DATA_DIR" -ForegroundColor Gray
Write-Host "Models directory: $MODELS_DIR" -ForegroundColor Gray

# Check prerequisites
Write-Host "`n[1/7] Checking prerequisites..." -ForegroundColor Yellow

# Check Minikube
if (!(Get-Command minikube -ErrorAction SilentlyContinue)) {
    Write-Host "ERROR: Minikube not found. Install from https://minikube.sigs.k8s.io/" -ForegroundColor Red
    exit 1
}

# Check kubectl
if (!(Get-Command kubectl -ErrorAction SilentlyContinue)) {
    Write-Host "ERROR: kubectl not found. Install from https://kubernetes.io/docs/tasks/tools/" -ForegroundColor Red
    exit 1
}

# Check data directory exists
if (!(Test-Path $DATA_DIR)) {
    Write-Host "ERROR: Data directory not found: $DATA_DIR" -ForegroundColor Red
    exit 1
}

Write-Host "Prerequisites OK!" -ForegroundColor Green

# Start Minikube
Write-Host "`n[2/7] Starting Minikube..." -ForegroundColor Yellow

$minikubeStatus = minikube status --format='{{.Host}}' 2>$null
if ($minikubeStatus -ne "Running") {
    minikube start --cpus=4 --memory=6144 --driver=docker
    if ($LASTEXITCODE -ne 0) {
        Write-Host "ERROR: Failed to start Minikube" -ForegroundColor Red
        exit 1
    }
}
Write-Host "Minikube running!" -ForegroundColor Green

# Build Docker images
if (-not $SkipBuild) {
    Write-Host "`n[3/7] Building Docker images..." -ForegroundColor Yellow
    Build-DockerImages
} else {
    Write-Host "`n[3/7] Skipping Docker builds (use -SkipBuild to skip)..." -ForegroundColor Gray
}

# Copy data to Minikube
Write-Host "`n[4/7] Copying data to Minikube..." -ForegroundColor Yellow
Copy-DataToMinikube

# Create namespace and apply K8s manifests
Write-Host "`n[5/7] Deploying to Kubernetes..." -ForegroundColor Yellow

# Clean up old PVCs to ensure proper binding to hostPath PVs
Write-Host "Cleaning up old PVCs..." -ForegroundColor Cyan
kubectl delete pvc --all -n dark-data --ignore-not-found 2>$null
kubectl delete pv dark-data-pv dark-data-models-pv dark-data-output-pv --ignore-not-found 2>$null
Start-Sleep -Seconds 2

# Apply in order
$manifests = @(
    "00-namespace.yaml",
    "01-configmap.yaml",
    "02-persistent-volumes.yaml",
    "03-watttime-secret.yaml",
    "10-inference-deployment.yaml",
    "11-pso-deployment.yaml",
    "12-aco-deployment.yaml",
    "13-aras-deployment.yaml",
    "14-carbon-deployment.yaml",
    "20-calculators-deployment.yaml",
    "30-dashboard-deployment.yaml",
    "40-cronjobs.yaml",
    "50-prometheus-config.yaml",
    "51-prometheus-deployment.yaml",
    "52-grafana-deployment.yaml",
    "53-grafana-dashboards-configmap.yaml",
    "54-monitoring-deployment.yaml"
)

foreach ($manifest in $manifests) {
    $manifestPath = Join-Path $K8S_DIR $manifest
    if (Test-Path $manifestPath) {
        Write-Host "Applying $manifest..." -ForegroundColor Cyan
        kubectl apply -f $manifestPath
    }
}

# Update WattTime credentials if provided
if ($WattTimeUsername -and $WattTimePassword) {
    Write-Host "`nUpdating WattTime credentials..." -ForegroundColor Cyan
    
    kubectl delete secret watttime-credentials -n dark-data --ignore-not-found
    kubectl create secret generic watttime-credentials `
        --from-literal=username=$WattTimeUsername `
        --from-literal=password=$WattTimePassword `
        -n dark-data
}

Write-Host "Kubernetes deployment complete!" -ForegroundColor Green

# Wait for pods to be ready
Write-Host "`n[6/7] Waiting for pods to be ready..." -ForegroundColor Yellow
Start-Sleep -Seconds 10

# Show deployment status
Write-Host "`n[7/7] Deployment Summary" -ForegroundColor Yellow
Write-Host "=========================================" -ForegroundColor Cyan

kubectl get pods -n dark-data

Write-Host "`n--- Services ---" -ForegroundColor Cyan
kubectl get svc -n dark-data

Write-Host "`n=========================================" -ForegroundColor Cyan
Write-Host "ACCESS URLS (Fixed Ports)" -ForegroundColor Green
Write-Host "=========================================" -ForegroundColor Cyan

Write-Host "`nUse these commands to access services (consistent localhost URLs):" -ForegroundColor Yellow
Write-Host "  .\run.ps1 dashboard    -> http://localhost:5000" -ForegroundColor Green
Write-Host "  .\run.ps1 grafana      -> http://localhost:3000" -ForegroundColor Green
Write-Host "  .\run.ps1 prometheus   -> http://localhost:9090" -ForegroundColor Green

Write-Host "`nGrafana Credentials:" -ForegroundColor Yellow
Write-Host "  Username: admin" -ForegroundColor White
Write-Host "  Password: darkdata123" -ForegroundColor White

Write-Host "`n=========================================" -ForegroundColor Cyan
Write-Host "DEPLOYMENT COMPLETE!" -ForegroundColor Green
Write-Host "=========================================" -ForegroundColor Cyan

# Auto-run all optimizers (Phase 2 is about running algorithms)
Write-Host "`nAuto-triggering optimization algorithms..." -ForegroundColor Yellow
Run-Optimizers

# Wait for jobs to complete and metrics to populate
Write-Host "`nWaiting for optimization jobs to complete..." -ForegroundColor Yellow
Start-Sleep -Seconds 30

# Auto-open all dashboards with port forwarding
Write-Host "`n=========================================" -ForegroundColor Cyan
Write-Host "Starting Port Forwards & Opening Dashboards..." -ForegroundColor Green
Write-Host "=========================================" -ForegroundColor Cyan

# Kill any existing port-forward processes and free up ports
Get-Process -Name "kubectl" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 3

# Also kill any processes using our ports
$portsToFree = @(3000, 5000, 9090)
foreach ($port in $portsToFree) {
    $connections = Get-NetTCPConnection -LocalPort $port -ErrorAction SilentlyContinue
    foreach ($conn in $connections) {
        if ($conn.OwningProcess -ne 0) {
            Stop-Process -Id $conn.OwningProcess -Force -ErrorAction SilentlyContinue
        }
    }
}
Start-Sleep -Seconds 2

# Start port forwards using Start-Job for better reliability
Write-Host "Starting Grafana port forward (3000)..." -ForegroundColor Yellow
Start-Job -ScriptBlock { kubectl port-forward svc/grafana 3000:3000 -n dark-data } | Out-Null
Start-Sleep -Seconds 2

Write-Host "Starting Prometheus port forward (9090)..." -ForegroundColor Yellow
Start-Job -ScriptBlock { kubectl port-forward svc/prometheus 9090:9090 -n dark-data } | Out-Null
Start-Sleep -Seconds 2

Write-Host "Starting Dashboard port forward (5000)..." -ForegroundColor Yellow
Start-Job -ScriptBlock { kubectl port-forward svc/dashboard 5000:5000 -n dark-data } | Out-Null
Start-Sleep -Seconds 3

# Verify port forwards are working
Write-Host "`nVerifying port forwards..." -ForegroundColor Yellow
$maxRetries = 5
$retryCount = 0
while ($retryCount -lt $maxRetries) {
    try {
        $null = Invoke-WebRequest -Uri "http://localhost:3000" -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
        Write-Host "Grafana is accessible!" -ForegroundColor Green
        break
    } catch {
        $retryCount++
        if ($retryCount -lt $maxRetries) {
            Write-Host "Waiting for Grafana... (attempt $retryCount/$maxRetries)" -ForegroundColor Yellow
            Start-Sleep -Seconds 2
        }
    }
}

# Open browsers
Write-Host "`nOpening browsers..." -ForegroundColor Green
Start-Process "http://localhost:3000/d/dark-data-complete/dark-data-decarbonization?orgId=1&refresh=30s"
Start-Sleep -Milliseconds 500
Start-Process "http://localhost:9090"
Start-Sleep -Milliseconds 500
Start-Process "http://localhost:5000"

Write-Host "`n=========================================" -ForegroundColor Cyan
Write-Host "ALL SERVICES RUNNING!" -ForegroundColor Green
Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "Grafana:    http://localhost:3000  (admin / darkdata123)" -ForegroundColor White
Write-Host "Prometheus: http://localhost:9090" -ForegroundColor White
Write-Host "Dashboard:  http://localhost:5000" -ForegroundColor White
Write-Host ""
Write-Host "Port forwards running as background processes." -ForegroundColor Yellow
Write-Host "To stop them: Get-Process kubectl | Stop-Process" -ForegroundColor Yellow
Write-Host ""
Write-Host "Deployment complete!" -ForegroundColor Green
