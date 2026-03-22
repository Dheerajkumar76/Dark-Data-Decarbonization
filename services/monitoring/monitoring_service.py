"""
Monitoring Service - Exposes Prometheus metrics for all algorithms
"""
import os
import json
import time
import threading
from typing import Dict, Any
from prometheus_client import Counter, Gauge, Histogram, start_http_server, REGISTRY
import pandas as pd


class MonitoringService:
    """Centralized monitoring service for dark data optimization"""
    
    def __init__(self, metrics_port: int = 9100):
        self.metrics_port = metrics_port
        self.data_dir = os.environ.get('DATA_DIR', '/app/data')
        self.output_dir = os.environ.get('OUTPUT_DIR', '/app/output')
        
        # Initialize metrics
        self._init_metrics()
        
    def _init_metrics(self):
        """Initialize all Prometheus metrics"""
        
        # Dark Data Detection Metrics
        self.dark_data_detected = Gauge(
            'dark_data_detected_total',
            'Total dark volumes detected',
            ['algorithm', 'model_type']
        )
        
        self.storage_saved = Gauge(
            'storage_saved_gb',
            'Storage saved in GB',
            ['algorithm']
        )
        
        self.storage_wasted = Gauge(
            'storage_wasted_gb',
            'Storage wasted in GB',
            ['algorithm']
        )
        
        # Model Metrics
        self.model_accuracy = Gauge(
            'model_accuracy',
            'Model accuracy',
            ['model_type']
        )
        
        self.model_f1_score = Gauge(
            'model_f1_score',
            'Model F1 score',
            ['model_type']
        )
        
        # Energy Metrics
        self.energy_saved = Gauge(
            'energy_saved_kwh',
            'Energy saved in kWh',
            ['algorithm']
        )
        
        self.energy_consumption = Gauge(
            'energy_consumption_kwh',
            'Total energy consumption in kWh',
            ['algorithm']
        )
        
        # Carbon Metrics
        self.co2_saved = Gauge(
            'co2_saved_kg',
            'CO2 emissions reduced in kg',
            ['algorithm']
        )
        
        self.carbon_intensity = Gauge(
            'carbon_intensity_gco2_kwh',
            'Current grid carbon intensity in gCO2/kWh',
            ['region']
        )
        
        # Cost Metrics
        self.cost_saved = Gauge(
            'cost_saved_usd',
            'Cost saved in USD',
            ['algorithm']
        )
        
        # Resource Metrics
        self.cpu_utilization = Gauge(
            'cpu_utilization',
            'CPU utilization percentage',
            ['algorithm']
        )
        
        self.memory_utilization = Gauge(
            'memory_utilization',
            'Memory utilization percentage',
            ['algorithm']
        )
        
        # Performance Metrics
        self.execution_time = Gauge(
            'execution_time_seconds',
            'Execution time in seconds',
            ['algorithm']
        )
        
        self.optimization_score = Gauge(
            'optimization_score',
            'Overall optimization score (0-1)',
            ['algorithm']
        )
        
        # Inference Metrics
        self.inference_requests = Counter(
            'inference_requests_total',
            'Total inference requests',
            ['algorithm', 'model_type', 'status']
        )
        
        self.inference_latency = Histogram(
            'inference_latency_seconds',
            'Inference latency in seconds',
            ['algorithm'],
            buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0]
        )
        
        # Error Metrics
        self.optimization_errors = Counter(
            'optimization_errors_total',
            'Total optimization errors',
            ['algorithm', 'error_type']
        )
        
    def update_from_results(self, results: Dict[str, Any]):
        """Update metrics from optimization results"""
        algorithm = results.get('algorithm', 'unknown')
        
        # Dark data metrics
        if 'dark_volumes' in results:
            self.dark_data_detected.labels(
                algorithm=algorithm,
                model_type=results.get('model_type', 'ml')
            ).set(results['dark_volumes'])
            
        if 'storage_saved_gb' in results:
            self.storage_saved.labels(algorithm=algorithm).set(
                results['storage_saved_gb']
            )
            
        if 'storage_wasted_gb' in results:
            self.storage_wasted.labels(algorithm=algorithm).set(
                results['storage_wasted_gb']
            )
            
        # Energy metrics
        if 'energy_saved_kwh' in results:
            self.energy_saved.labels(algorithm=algorithm).set(
                results['energy_saved_kwh']
            )
            
        # Carbon metrics
        if 'co2_saved_kg' in results:
            self.co2_saved.labels(algorithm=algorithm).set(
                results['co2_saved_kg']
            )
            
        # Cost metrics
        if 'cost_saved_usd' in results:
            self.cost_saved.labels(algorithm=algorithm).set(
                results['cost_saved_usd']
            )
            
        # Resource metrics
        if 'cpu_utilization' in results:
            self.cpu_utilization.labels(algorithm=algorithm).set(
                results['cpu_utilization']
            )
            
        if 'memory_utilization' in results:
            self.memory_utilization.labels(algorithm=algorithm).set(
                results['memory_utilization']
            )
            
        # Performance metrics
        if 'execution_time_seconds' in results:
            self.execution_time.labels(algorithm=algorithm).set(
                results['execution_time_seconds']
            )
            
        if 'optimization_score' in results:
            self.optimization_score.labels(algorithm=algorithm).set(
                results['optimization_score']
            )
            
    def update_model_metrics(self, model_type: str, accuracy: float, f1_score: float):
        """Update model performance metrics"""
        self.model_accuracy.labels(model_type=model_type).set(accuracy)
        self.model_f1_score.labels(model_type=model_type).set(f1_score)
        
    def update_carbon_intensity(self, region: str, intensity: float):
        """Update carbon intensity from WattTime"""
        self.carbon_intensity.labels(region=region).set(intensity)
        
    def record_inference(self, algorithm: str, model_type: str, 
                         success: bool, latency: float):
        """Record an inference request"""
        status = 'success' if success else 'error'
        self.inference_requests.labels(
            algorithm=algorithm,
            model_type=model_type,
            status=status
        ).inc()
        
        self.inference_latency.labels(algorithm=algorithm).observe(latency)
        
    def record_error(self, algorithm: str, error_type: str):
        """Record an optimization error"""
        self.optimization_errors.labels(
            algorithm=algorithm,
            error_type=error_type
        ).inc()
        
    def load_and_update_results(self):
        """Load results from output directory and update metrics"""
        try:
            # Load results for each algorithm
            algorithms = ['PSO', 'ACO', 'ARAS', 'Carbon']
            
            for algo in algorithms:
                result_file = os.path.join(
                    self.output_dir, 
                    f'{algo.lower()}_results.json'
                )
                
                if os.path.exists(result_file):
                    with open(result_file, 'r') as f:
                        results = json.load(f)
                        results['algorithm'] = algo
                        self.update_from_results(results)
                        
            # Load model metrics
            ml_metadata_file = os.path.join(
                self.output_dir, 
                'model_metadata_mlbased.json'
            )
            if os.path.exists(ml_metadata_file):
                with open(ml_metadata_file, 'r') as f:
                    metadata = json.load(f)
                    self.update_model_metrics(
                        'ml',
                        metadata.get('accuracy', 0),
                        metadata.get('f1_score', 0)
                    )
                    
            rule_metadata_file = os.path.join(
                self.output_dir, 
                'model_metadata_rulebased.json'
            )
            if os.path.exists(rule_metadata_file):
                with open(rule_metadata_file, 'r') as f:
                    metadata = json.load(f)
                    self.update_model_metrics(
                        'rule',
                        metadata.get('accuracy', 0),
                        metadata.get('f1_score', 0)
                    )
                    
        except Exception as e:
            print(f"Error loading results: {e}")
            
    def start_background_updates(self, interval: int = 30):
        """Start background thread to periodically update metrics"""
        def update_loop():
            while True:
                self.load_and_update_results()
                time.sleep(interval)
                
        thread = threading.Thread(target=update_loop, daemon=True)
        thread.start()
        
    def start_server(self):
        """Start Prometheus metrics server"""
        start_http_server(self.metrics_port)
        print(f"Monitoring service started on port {self.metrics_port}")
        
        
def main():
    """Main entry point"""
    metrics_port = int(os.environ.get('METRICS_PORT', 9100))
    
    service = MonitoringService(metrics_port=metrics_port)
    service.start_server()
    service.start_background_updates()
    
    # Keep the server running
    print("Monitoring service is running. Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("Shutting down monitoring service...")
        

if __name__ == '__main__':
    main()
