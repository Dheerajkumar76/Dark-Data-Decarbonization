# Dark Data Decarbonization - Minikube Deployment Guide

## Quick Start (One Command)
```powershell
.\run.ps1
```

## What's Been Fixed

### ✅ 1. Docker vs Minikube
- **Removed** `docker-compose.yml` 
- **Minikube only** deployment via K8s manifests
- All deployments in `k8s/` folder

### ✅ 2. Data Source
All 4 optimizers load **directly** from `detected_dark_volumes.csv`:
```python
# In each optimizer (pso, aco, aras, carbon):
dark_volumes_path = os.path.join(data_dir, 'detected_dark_volumes.csv')
optimizer.load_dark_volumes(dark_volumes_path)
```

### ✅ 3. Parallel Pod Execution
Each algorithm runs in a **separate deployment/pod**:
- `11-pso-deployment.yaml` → PSO pod
- `12-aco-deployment.yaml` → ACO pod
- `13-aras-deployment.yaml` → ARAS pod
- `14-carbon-deployment.yaml` → Carbon pod

### ✅ 4. Nine Metrics Displayed
| # | Metric | Source |
|---|--------|--------|
| 1 | Dark Data Files | `dark_data_detected_total` |
| 2 | Storage Saved | `storage_saved_gb` |
| 3 | Model Accuracy | `model_accuracy` |
| 4 | CO₂ Saved | `co2_saved_kg` |
| 5 | Cost Saved | `cost_saved_usd` |
| 6 | Energy Saved | `energy_saved_kwh` |
| 7 | CPU Usage | `cpu_utilization` |
| 8 | Memory Usage | `memory_utilization` |
| 9 | Execution Time | `execution_time_seconds` |

### ✅ 5. Master Run Script
Single script `run.ps1` handles everything:
- Starts Minikube
- Builds Docker images
- Deploys all K8s resources
- Shows access URLs

### ✅ 6. Grafana Colors
- **CO₂** panels: **GREEN** (`#73BF69`, `#37872D`, `#56A64B`, `#96D98D`)
- **Cost** panels: **YELLOW** (`#FADE2A`, `#E0B400`, `#F2CC0C`, `#FFEE52`)

### ✅ 7. WattTime API Integration
Carbon optimizer uses WattTime for real-time carbon intensity:
- `watttime_client.py` - API client with caching
- CronJobs at 2 AM for low-carbon migration scheduling
- Set credentials via: `.\run.ps1 -WattTimeUsername "user" -WattTimePassword "pass"`

### ✅ 8. Flask Dashboard Simulation
The dashboard supports simulating dark data removal:
```python
# POST /api/simulate
{
    "volume_ids": ["disk_001", "disk_002"],
    "action": "decommission"  # or "archive", "cold_storage"
}
```

## File Structure
```
dark_data_phase2/
├── run.ps1                           # ← MASTER RUN SCRIPT
├── DEPLOYMENT_GUIDE.md               # This file
├── k8s/                              # All K8s manifests
│   ├── 00-namespace.yaml
│   ├── 11-pso-deployment.yaml        # PSO parallel pod
│   ├── 12-aco-deployment.yaml        # ACO parallel pod
│   ├── 13-aras-deployment.yaml       # ARAS parallel pod
│   ├── 14-carbon-deployment.yaml     # Carbon parallel pod
│   └── ... (17 files total)
├── services/
│   ├── optimization/
│   │   ├── pso/pso_optimizer.py      # Loads detected_dark_volumes.csv
│   │   ├── aco/aco_optimizer.py      # Loads detected_dark_volumes.csv
│   │   ├── aras/aras_optimizer.py    # Loads detected_dark_volumes.csv
│   │   └── carbon/carbon_optimizer.py # Loads detected_dark_volumes.csv + WattTime
│   ├── dashboard/app.py              # Flask with /api/simulate endpoint
│   └── calculators/watttime_client.py # WattTime API
├── grafana_dashboards/
│   └── dark_data_complete_dashboard.json  # Green=CO2, Yellow=Cost
└── output/                           # Results JSON files
```

## Access URLs
After running `.\run.ps1`:

| Service | Command | URL |
|---------|---------|-----|
| Dashboard | `minikube service dark-data-dashboard -n dark-data` | http://localhost:5000 |
| Grafana | `minikube service grafana -n dark-data` | http://localhost:3000 |
| Prometheus | `minikube service prometheus -n dark-data` | http://localhost:9090 |

Grafana login: `admin` / `darkdata123`

## Manual Algorithm Trigger
```powershell
kubectl create job --from=cronjob/pso-optimization-job pso-now -n dark-data
kubectl create job --from=cronjob/aco-optimization-job aco-now -n dark-data
kubectl create job --from=cronjob/aras-optimization-job aras-now -n dark-data
kubectl create job --from=cronjob/carbon-optimization-job carbon-now -n dark-data
```
