"""
Metrics Aggregator
Aggregates metrics from all optimization algorithms and calculators
Exposes combined metrics to Prometheus
"""

import os
import json
import logging
from typing import Dict, List, Optional
from datetime import datetime

import pandas as pd
from prometheus_client import Counter, Gauge, Histogram, start_http_server, generate_latest
from flask import Flask, jsonify, Response

from calculators import EnergyCalculator, CarbonCalculator, CostCalculator, StorageCalculator
from watttime_client import get_watttime_client

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize Flask app
app = Flask(__name__)

# Prometheus metrics
DARK_VOLUMES_TOTAL = Gauge('dark_data_detected_total', 'Total dark volumes detected', ['algorithm'])
STORAGE_SAVED_GB = Gauge('storage_saved_gb', 'Storage saved in GB', ['algorithm'])
ENERGY_SAVED_KWH = Gauge('energy_saved_kwh', 'Energy saved in kWh/year', ['algorithm'])
COST_SAVED_USD = Gauge('cost_saved_usd', 'Cost saved in USD/year', ['algorithm'])
CO2_SAVED_KG = Gauge('co2_saved_kg', 'CO2 saved in kg/year', ['algorithm'])
OPTIMIZATION_SCORE = Gauge('optimization_score', 'Algorithm optimization score', ['algorithm'])
MODEL_ACCURACY = Gauge('model_accuracy', 'Model accuracy', ['model_type'])
EXECUTION_TIME = Gauge('algorithm_execution_time_seconds', 'Algorithm execution time', ['algorithm'])
CPU_UTILIZATION = Gauge('cpu_utilization_percent', 'CPU utilization after optimization', ['algorithm'])
MEMORY_UTILIZATION = Gauge('memory_utilization_percent', 'Memory utilization after optimization', ['algorithm'])


class MetricsAggregator:
    """Aggregate and expose metrics from all optimization algorithms"""
    
    ALGORITHMS = ['PSO', 'ACO', 'ARAS', 'CARBON']
    
    def __init__(self, 
                 data_dir: str = '/app/data',
                 output_dir: str = '/app/output'):
        self.data_dir = data_dir
        self.output_dir = output_dir
        
        # Calculators
        self.energy_calc = EnergyCalculator()
        self.carbon_calc = CarbonCalculator()
        self.cost_calc = CostCalculator()
        self.storage_calc = StorageCalculator()
        
        # Cached data
        self.dark_volumes: Optional[pd.DataFrame] = None
        self.algorithm_results: Dict[str, Dict] = {}
        self.aggregated_metrics: Dict = {}
    
    def load_dark_volumes(self):
        """Load dark volumes data"""
        filepath = os.path.join(self.data_dir, 'detected_dark_volumes.csv')
        if os.path.exists(filepath):
            self.dark_volumes = pd.read_csv(filepath)
            logger.info(f"Loaded {len(self.dark_volumes)} dark volumes")
        else:
            logger.warning(f"Dark volumes file not found: {filepath}")
    
    def load_algorithm_results(self):
        """Load results from all algorithms"""
        for algo in self.ALGORITHMS:
            for model_type in ['ml', 'rule']:
                filename = f"{algo.lower()}_{model_type}_results.json"
                filepath = os.path.join(self.output_dir, filename)
                
                if os.path.exists(filepath):
                    with open(filepath, 'r') as f:
                        result = json.load(f)
                        key = f"{algo}_{model_type}"
                        self.algorithm_results[key] = result
                        logger.info(f"Loaded results for {key}")
    
    def aggregate_metrics(self) -> Dict:
        """Aggregate metrics from all sources"""
        if self.dark_volumes is None:
            self.load_dark_volumes()
        
        self.load_algorithm_results()
        
        # Calculate baseline metrics
        if self.dark_volumes is not None:
            baseline_energy = self.energy_calc.calculate_baseline_energy(self.dark_volumes)
            baseline_cost = self.cost_calc.calculate_baseline_cost(self.dark_volumes)
            storage_metrics = self.storage_calc.calculate_metrics(self.dark_volumes)
        else:
            baseline_energy = {'annual_energy_kwh': 0}
            baseline_cost = {'annual_cost_usd': 0}
            storage_metrics = {'volume_count': 0, 'total_capacity_gb': 0}
        
        # Aggregate by algorithm
        by_algorithm = {}
        
        for key, result in self.algorithm_results.items():
            algo = key.split('_')[0]
            
            if algo not in by_algorithm:
                by_algorithm[algo] = {
                    'dark_volumes': result.get('dark_volumes_count', 0),
                    'execution_time': result.get('execution_time_seconds', 0),
                    'metrics': result.get('metrics', {})
                }
            
            # Update Prometheus metrics
            metrics = result.get('metrics', {})
            
            DARK_VOLUMES_TOTAL.labels(algorithm=algo).set(
                result.get('dark_volumes_count', 0)
            )
            STORAGE_SAVED_GB.labels(algorithm=algo).set(
                metrics.get('storage_saved_gb', 0)
            )
            ENERGY_SAVED_KWH.labels(algorithm=algo).set(
                metrics.get('energy_saved_kwh_year', 0)
            )
            COST_SAVED_USD.labels(algorithm=algo).set(
                metrics.get('cost_saved_usd_year', 0)
            )
            CO2_SAVED_KG.labels(algorithm=algo).set(
                metrics.get('co2_saved_kg_year', 0)
            )
            OPTIMIZATION_SCORE.labels(algorithm=algo).set(
                metrics.get('optimization_score', 0)
            )
            EXECUTION_TIME.labels(algorithm=algo).set(
                result.get('execution_time_seconds', 0)
            )
            
            # ACO-specific metrics
            if algo == 'ACO':
                CPU_UTILIZATION.labels(algorithm=algo).set(
                    metrics.get('avg_cpu_utilization', 0)
                )
                MEMORY_UTILIZATION.labels(algorithm=algo).set(
                    metrics.get('avg_memory_utilization', 0)
                )
        
        self.aggregated_metrics = {
            'timestamp': datetime.now().isoformat(),
            'dark_volumes': storage_metrics,
            'baseline': {
                'energy_kwh_year': baseline_energy.get('annual_energy_kwh', 0),
                'cost_usd_year': baseline_cost.get('annual_cost_usd', 0)
            },
            'by_algorithm': by_algorithm,
            'best_algorithm': self._find_best_algorithm(by_algorithm)
        }
        
        return self.aggregated_metrics
    
    def _find_best_algorithm(self, by_algorithm: Dict) -> Dict:
        """Find best algorithm for each metric"""
        best = {
            'energy': None,
            'cost': None,
            'carbon': None,
            'cpu': None,
            'balanced': None
        }
        
        max_values = {
            'energy': 0,
            'cost': 0,
            'carbon': 0,
            'cpu': 0,
            'balanced': 0
        }
        
        for algo, data in by_algorithm.items():
            metrics = data.get('metrics', {})
            
            # Check energy
            energy = metrics.get('energy_saved_kwh_year', 0)
            if energy > max_values['energy']:
                max_values['energy'] = energy
                best['energy'] = algo
            
            # Check cost
            cost = metrics.get('cost_saved_usd_year', 0)
            if cost > max_values['cost']:
                max_values['cost'] = cost
                best['cost'] = algo
            
            # Check carbon
            carbon = metrics.get('co2_saved_kg_year', 0)
            if carbon > max_values['carbon']:
                max_values['carbon'] = carbon
                best['carbon'] = algo
            
            # Check CPU (ACO)
            cpu = metrics.get('avg_cpu_utilization', 0)
            if cpu > max_values['cpu']:
                max_values['cpu'] = cpu
                best['cpu'] = algo
            
            # Balanced score
            score = metrics.get('optimization_score', 0)
            if score > max_values['balanced']:
                max_values['balanced'] = score
                best['balanced'] = algo
        
        return {
            'best_for_energy': best['energy'],
            'best_for_cost': best['cost'],
            'best_for_carbon': best['carbon'],
            'best_for_cpu': best['cpu'],
            'best_balanced': best['balanced']
        }
    
    def get_comparison_table(self) -> List[Dict]:
        """Get comparison table for all algorithms"""
        if not self.aggregated_metrics:
            self.aggregate_metrics()
        
        rows = []
        by_algo = self.aggregated_metrics.get('by_algorithm', {})
        
        for algo in self.ALGORITHMS:
            if algo in by_algo:
                data = by_algo[algo]
                metrics = data.get('metrics', {})
                
                rows.append({
                    'algorithm': algo,
                    'dark_volumes': data.get('dark_volumes', 0),
                    'energy_saved_kwh': metrics.get('energy_saved_kwh_year', 0),
                    'cost_saved_usd': metrics.get('cost_saved_usd_year', 0),
                    'co2_saved_kg': metrics.get('co2_saved_kg_year', 0),
                    'storage_saved_gb': metrics.get('storage_saved_gb', 0),
                    'optimization_score': metrics.get('optimization_score', 0),
                    'execution_time_sec': data.get('execution_time', 0)
                })
        
        return rows


# Global aggregator instance
aggregator = MetricsAggregator(
    data_dir=os.environ.get('DATA_DIR', '/app/data'),
    output_dir=os.environ.get('OUTPUT_DIR', '/app/output')
)


@app.route('/health')
def health():
    return jsonify({'status': 'healthy', 'timestamp': datetime.now().isoformat()})


@app.route('/metrics')
def metrics():
    """Prometheus metrics endpoint"""
    aggregator.aggregate_metrics()
    return Response(generate_latest(), mimetype='text/plain')


@app.route('/api/metrics')
def api_metrics():
    """JSON metrics endpoint"""
    return jsonify(aggregator.aggregate_metrics())


@app.route('/api/comparison')
def api_comparison():
    """Algorithm comparison endpoint"""
    return jsonify(aggregator.get_comparison_table())


@app.route('/api/best')
def api_best():
    """Best algorithm recommendation endpoint"""
    metrics = aggregator.aggregate_metrics()
    return jsonify(metrics.get('best_algorithm', {}))


def main():
    """Main entry point"""
    # Start Prometheus metrics server on separate port
    metrics_port = int(os.environ.get('METRICS_PORT', 9090))
    
    # Start Flask app
    port = int(os.environ.get('PORT', 8090))
    logger.info(f"Starting metrics aggregator on port {port}")
    
    app.run(host='0.0.0.0', port=port)


if __name__ == '__main__':
    main()
