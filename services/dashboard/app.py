"""
Dark Data Dashboard
Flask web application for visualizing optimization results
and simulating dark data removal
"""

import os
import json
import logging
from typing import Dict, List, Optional
from datetime import datetime
import random

import pandas as pd
from flask import Flask, render_template, jsonify, request, Response
from flask_cors import CORS
from prometheus_client import generate_latest, Counter, Gauge

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize Flask
app = Flask(__name__)
CORS(app)

# Configuration
DATA_DIR = os.environ.get('DATA_DIR', '/app/data')
OUTPUT_DIR = os.environ.get('OUTPUT_DIR', '/app/output')
MODELS_DIR = os.environ.get('MODELS_DIR', '/app/models')

# Prometheus metrics
DASHBOARD_REQUESTS = Counter('dashboard_requests_total', 'Dashboard requests', ['endpoint'])
SIMULATION_RUNS = Counter('simulation_runs_total', 'Simulation runs', ['action'])

# Algorithm metrics for Grafana
ENERGY_SAVED_KWH = Gauge('energy_saved_kwh', 'Energy saved in kWh/year', ['algorithm', 'model_type'])
STORAGE_SAVED_GB = Gauge('storage_saved_gb', 'Storage saved in GB', ['algorithm', 'model_type'])
COST_SAVED_USD = Gauge('cost_saved_usd', 'Cost saved in USD/year', ['algorithm', 'model_type'])
CO2_SAVED_KG = Gauge('co2_saved_kg', 'CO2 saved in kg/year', ['algorithm', 'model_type'])
OPTIMIZATION_SCORE = Gauge('optimization_score', 'Optimization score', ['algorithm', 'model_type'])
EXECUTION_TIME = Gauge('execution_time_seconds', 'Execution time in seconds', ['algorithm', 'model_type'])
DARK_DATA_DETECTED = Gauge('dark_data_detected_total', 'Total dark data volumes detected')
CPU_UTILIZATION = Gauge('cpu_utilization', 'CPU utilization percentage', ['algorithm', 'model_type'])
MEMORY_UTILIZATION = Gauge('memory_utilization', 'Memory utilization percentage', ['algorithm', 'model_type'])
MODEL_ACCURACY = Gauge('model_accuracy', 'Model accuracy (0-1)', ['model_type'])


class DashboardService:
    """Service for dashboard data and simulation"""
    
    def __init__(self):
        self.dark_volumes: Optional[pd.DataFrame] = None
        self.algorithm_results: Dict = {}
        self.model_metadata: Dict = {}
        self.simulation_state: Dict = {
            'removed_volumes': [],
            'total_removed': 0,
            'energy_saved': 0,
            'cost_saved': 0,
            'carbon_saved': 0
        }
        
        self._load_data()
    
    def _load_data(self):
        """Load all data files"""
        # Load dark volumes
        dark_path = os.path.join(DATA_DIR, 'detected_dark_volumes.csv')
        if os.path.exists(dark_path):
            self.dark_volumes = pd.read_csv(dark_path)
            logger.info(f"Loaded {len(self.dark_volumes)} dark volumes")
            DARK_DATA_DETECTED.set(len(self.dark_volumes))
        
        # Load model metadata
        metadata_path = os.path.join(MODELS_DIR, 'model_metadata_dual.json')
        if os.path.exists(metadata_path):
            with open(metadata_path, 'r') as f:
                self.model_metadata = json.load(f)
            # Export model accuracy to Prometheus
            ml_accuracy = self.model_metadata.get('mlbased', {}).get('test_accuracy', 0)
            rule_accuracy = self.model_metadata.get('rulebased', {}).get('test_accuracy', 0)
            MODEL_ACCURACY.labels(model_type='ml').set(ml_accuracy)
            MODEL_ACCURACY.labels(model_type='rule').set(rule_accuracy)
            logger.info(f"Model accuracy - ML: {ml_accuracy}, Rule: {rule_accuracy}")
        
        # Load algorithm results
        for algo in ['pso', 'aco', 'aras', 'carbon']:
            for model in ['ml', 'rule']:
                filepath = os.path.join(OUTPUT_DIR, f'{algo}_{model}_results.json')
                if os.path.exists(filepath):
                    with open(filepath, 'r') as f:
                        result = json.load(f)
                        self.algorithm_results[f'{algo}_{model}'] = result
                        # Update Prometheus metrics
                        self._update_prometheus_metrics(algo.upper(), model, result)
    
    def _update_prometheus_metrics(self, algorithm: str, model_type: str, result: Dict):
        """Update Prometheus metrics from algorithm results"""
        metrics = result.get('metrics', {})
        
        energy = metrics.get('energy_saved_kwh_year', 0)
        storage = metrics.get('storage_saved_gb', 0)
        cost = metrics.get('cost_saved_usd_year', 0)
        co2 = metrics.get('co2_saved_kg_year', 0)
        # Cap optimization score at 1.0 (100%)
        score = min(1.0, max(0.0, metrics.get('optimization_score', 0)))
        exec_time = result.get('execution_time_seconds', 0)
        # Support both cpu_utilization and avg_cpu_utilization keys
        cpu = metrics.get('cpu_utilization', metrics.get('avg_cpu_utilization', 0))
        memory = metrics.get('memory_utilization', metrics.get('avg_memory_utilization', 0))
        
        ENERGY_SAVED_KWH.labels(algorithm=algorithm, model_type=model_type).set(energy)
        STORAGE_SAVED_GB.labels(algorithm=algorithm, model_type=model_type).set(storage)
        COST_SAVED_USD.labels(algorithm=algorithm, model_type=model_type).set(cost)
        CO2_SAVED_KG.labels(algorithm=algorithm, model_type=model_type).set(co2)
        OPTIMIZATION_SCORE.labels(algorithm=algorithm, model_type=model_type).set(score)
        EXECUTION_TIME.labels(algorithm=algorithm, model_type=model_type).set(exec_time)
        # CPU/Memory stored as percentages (0-100), convert to decimal for Grafana percent display
        # Values > 1 are already percentages (e.g., 45.0 = 45%), convert to 0.45
        # Values <= 1 are already decimals (e.g., 0.45 = 45%), keep as is
        cpu_decimal = cpu / 100.0 if cpu > 1 else cpu
        memory_decimal = memory / 100.0 if memory > 1 else memory
        CPU_UTILIZATION.labels(algorithm=algorithm, model_type=model_type).set(cpu_decimal)
        MEMORY_UTILIZATION.labels(algorithm=algorithm, model_type=model_type).set(memory_decimal)
        
        logger.info(f"Updated metrics for {algorithm}/{model_type}: energy={energy}, score={score:.2%}")
    
    def get_summary(self) -> Dict:
        """Get dashboard summary"""
        dark_count = int(len(self.dark_volumes)) if self.dark_volumes is not None else 0
        total_capacity = float(self.dark_volumes['capacity_gb'].sum()) if self.dark_volumes is not None and 'capacity_gb' in self.dark_volumes.columns else 0.0
        wasted = float(self.dark_volumes['wasted_capacity_gb'].sum()) if self.dark_volumes is not None and 'wasted_capacity_gb' in self.dark_volumes.columns else total_capacity * 0.9
        
        # Convert simulation state to JSON-serializable types
        safe_simulation = {
            'removed_volumes': [int(v) if hasattr(v, 'item') else v for v in self.simulation_state.get('removed_volumes', [])],
            'total_removed': int(self.simulation_state.get('total_removed', 0)),
            'energy_saved': float(self.simulation_state.get('energy_saved', 0)),
            'cost_saved': float(self.simulation_state.get('cost_saved', 0)),
            'carbon_saved': float(self.simulation_state.get('carbon_saved', 0))
        }
        
        return {
            'dark_volumes_count': int(dark_count),
            'total_capacity_gb': float(total_capacity),
            'wasted_capacity_gb': float(wasted),
            'model_accuracy': {
                'ml': float(self.model_metadata.get('mlbased', {}).get('test_accuracy', 0)),
                'rule': float(self.model_metadata.get('rulebased', {}).get('test_accuracy', 0))
            },
            'algorithms_run': list(self.algorithm_results.keys()),
            'simulation': safe_simulation
        }
    
    def get_algorithm_comparison(self) -> List[Dict]:
        """Get comparison of all algorithms"""
        comparison = []
        
        for key, result in self.algorithm_results.items():
            algo = result.get('algorithm', key.split('_')[0].upper())
            metrics = result.get('metrics', {})
            
            comparison.append({
                'algorithm': algo,
                'model_type': result.get('model_type', 'unknown'),
                'dark_volumes': result.get('dark_volumes_count', 0),
                'energy_saved_kwh': metrics.get('energy_saved_kwh_year', 0),
                'cost_saved_usd': metrics.get('cost_saved_usd_year', 0),
                'carbon_saved_kg': metrics.get('co2_saved_kg_year', 0),
                'storage_saved_gb': metrics.get('storage_saved_gb', 0),
                'optimization_score': metrics.get('optimization_score', 0),
                'execution_time': result.get('execution_time_seconds', 0),
                'cpu_utilization': metrics.get('avg_cpu_utilization', 0),
                'memory_utilization': metrics.get('avg_memory_utilization', 0)
            })
        
        return comparison
    
    def get_dark_volumes_list(self, limit: int = 100, offset: int = 0) -> Dict:
        """Get paginated list of dark volumes"""
        if self.dark_volumes is None:
            return {'volumes': [], 'total': 0}
        
        # Exclude removed volumes
        df = self.dark_volumes[~self.dark_volumes.index.isin(self.simulation_state['removed_volumes'])]
        
        total = int(len(df))
        # Convert to dict and ensure all values are JSON serializable
        volumes_raw = df.iloc[offset:offset + limit].to_dict('records')
        volumes = []
        for v in volumes_raw:
            clean_vol = {}
            for k, val in v.items():
                if hasattr(val, 'item'):  # numpy type
                    clean_vol[k] = val.item()
                elif isinstance(val, (int, float, str, bool, type(None))):
                    clean_vol[k] = val
                else:
                    clean_vol[k] = str(val)
            volumes.append(clean_vol)
        
        return {
            'volumes': volumes,
            'total': total,
            'offset': int(offset),
            'limit': int(limit),
            'removed_count': int(len(self.simulation_state['removed_volumes']))
        }
    
    def simulate_removal(self, volume_ids: List[str], action: str = 'decommission') -> Dict:
        """Simulate removal of dark volumes"""
        if self.dark_volumes is None or len(self.dark_volumes) == 0:
            return {'error': 'No dark volumes data loaded'}
        
        # Find volumes by ID
        removed = []
        energy_saved = 0
        cost_saved = 0
        carbon_saved = 0
        
        for vid in volume_ids:
            idx = None
            row = None
            
            # Find by disk_id column
            if 'disk_id' in self.dark_volumes.columns:
                matches = self.dark_volumes[self.dark_volumes['disk_id'] == vid]
                if len(matches) > 0:
                    idx = matches.index[0]
                    row = matches.iloc[0]
            
            # If not found by disk_id, try by index
            if row is None:
                try:
                    idx = int(vid)
                    if idx in self.dark_volumes.index:
                        row = self.dark_volumes.loc[idx]
                except (ValueError, KeyError):
                    continue
            
            if row is None or idx is None:
                continue
                
            if idx in self.simulation_state['removed_volumes']:
                continue
            
            capacity = float(row.get('capacity_gb', 50))
            
            # Calculate savings
            if action == 'decommission':
                energy_saved += capacity * 0.5 * 12  # kWh/year
                cost_saved += capacity * 0.023 * 12   # USD/year
                carbon_saved += capacity * 0.5 * 12 * 0.4  # kg CO2/year
            elif action == 'archive':
                energy_saved += capacity * 0.45 * 12
                cost_saved += capacity * 0.022 * 12
                carbon_saved += capacity * 0.45 * 12 * 0.4
            elif action == 'cold_storage':
                energy_saved += capacity * 0.4 * 12
                cost_saved += capacity * 0.019 * 12
                carbon_saved += capacity * 0.4 * 12 * 0.4
            
            self.simulation_state['removed_volumes'].append(idx)
            removed.append({
                'id': vid,
                'capacity_gb': float(capacity),
                'action': action
            })
        
        self.simulation_state['total_removed'] += len(removed)
        self.simulation_state['energy_saved'] += energy_saved
        self.simulation_state['cost_saved'] += cost_saved
        self.simulation_state['carbon_saved'] += carbon_saved
        
        SIMULATION_RUNS.labels(action=action).inc(len(removed))
        
        logger.info(f"Simulated {action} for {len(removed)} volumes")
        
        return {
            'removed': removed,
            'removed_count': len(removed),
            'cumulative': self.simulation_state
        }
    
    def reset_simulation(self) -> Dict:
        """Reset simulation state"""
        self.simulation_state = {
            'removed_volumes': [],
            'total_removed': 0,
            'energy_saved': 0,
            'cost_saved': 0,
            'carbon_saved': 0
        }
        return {'status': 'reset', 'simulation': self.simulation_state}
    
    def get_recommendations(self) -> Dict:
        """Get algorithm recommendations"""
        if not self.algorithm_results:
            return {'error': 'No algorithm results available'}
        
        # Find best for each category
        best_energy = max(self.algorithm_results.items(), 
                         key=lambda x: x[1].get('metrics', {}).get('energy_saved_kwh_year', 0))
        best_cost = max(self.algorithm_results.items(),
                       key=lambda x: x[1].get('metrics', {}).get('cost_saved_usd_year', 0))
        best_carbon = max(self.algorithm_results.items(),
                         key=lambda x: x[1].get('metrics', {}).get('co2_saved_kg_year', 0))
        best_overall = max(self.algorithm_results.items(),
                          key=lambda x: x[1].get('metrics', {}).get('optimization_score', 0))
        
        return {
            'best_for_energy': {
                'algorithm': best_energy[0],
                'savings': best_energy[1].get('metrics', {}).get('energy_saved_kwh_year', 0)
            },
            'best_for_cost': {
                'algorithm': best_cost[0],
                'savings': best_cost[1].get('metrics', {}).get('cost_saved_usd_year', 0)
            },
            'best_for_carbon': {
                'algorithm': best_carbon[0],
                'savings': best_carbon[1].get('metrics', {}).get('co2_saved_kg_year', 0)
            },
            'best_overall': {
                'algorithm': best_overall[0],
                'score': best_overall[1].get('metrics', {}).get('optimization_score', 0)
            }
        }


# Initialize service
service = DashboardService()


# Routes
@app.route('/')
def index():
    """Render dashboard"""
    DASHBOARD_REQUESTS.labels(endpoint='index').inc()
    service._load_data()  # Reload data on page load
    return render_template('index.html')


@app.route('/api/reload', methods=['POST'])
def api_reload():
    """Force reload all data"""
    DASHBOARD_REQUESTS.labels(endpoint='reload').inc()
    service._load_data()
    return jsonify({'status': 'reloaded', 'algorithms': list(service.algorithm_results.keys())})


@app.route('/api/summary')
def api_summary():
    """Get dashboard summary"""
    DASHBOARD_REQUESTS.labels(endpoint='summary').inc()
    service._load_data()  # Reload data
    return jsonify(service.get_summary())


@app.route('/api/comparison')
def api_comparison():
    """Get algorithm comparison"""
    DASHBOARD_REQUESTS.labels(endpoint='comparison').inc()
    service._load_data()  # Reload data
    return jsonify(service.get_algorithm_comparison())


@app.route('/api/dark-volumes')
def api_dark_volumes():
    """Get dark volumes list"""
    DASHBOARD_REQUESTS.labels(endpoint='dark_volumes').inc()
    limit = request.args.get('limit', 100, type=int)
    offset = request.args.get('offset', 0, type=int)
    return jsonify(service.get_dark_volumes_list(limit=limit, offset=offset))


@app.route('/api/simulate', methods=['POST'])
def api_simulate():
    """Simulate dark data removal"""
    DASHBOARD_REQUESTS.labels(endpoint='simulate').inc()
    data = request.get_json()
    volume_ids = data.get('volume_ids', [])
    action = data.get('action', 'decommission')
    return jsonify(service.simulate_removal(volume_ids, action))


@app.route('/api/simulate/reset', methods=['POST'])
def api_reset():
    """Reset simulation"""
    DASHBOARD_REQUESTS.labels(endpoint='reset').inc()
    return jsonify(service.reset_simulation())


@app.route('/api/recommendations')
def api_recommendations():
    """Get algorithm recommendations"""
    DASHBOARD_REQUESTS.labels(endpoint='recommendations').inc()
    service._load_data()  # Reload data
    return jsonify(service.get_recommendations())


@app.route('/health')
def health():
    """Health check"""
    return jsonify({'status': 'healthy', 'timestamp': datetime.now().isoformat()})


@app.route('/metrics')
def metrics():
    """Prometheus metrics"""
    return Response(generate_latest(), mimetype='text/plain')


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('DEBUG', 'false').lower() == 'true'
    app.run(host='0.0.0.0', port=port, debug=debug)
