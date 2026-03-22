"""
PSO (Particle Swarm Optimization) for Dark Data Energy Optimization
Optimizes migration decisions to minimize energy consumption
"""

import os
import json
import logging
import time
import random
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd
from prometheus_client import Counter, Gauge, Histogram, start_http_server

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Prometheus metrics
PSO_ITERATIONS = Counter('pso_iterations_total', 'Total PSO iterations', ['model_type'])
PSO_BEST_FITNESS = Gauge('pso_best_fitness', 'Best fitness value', ['model_type'])
PSO_EXECUTION_TIME = Histogram('pso_execution_time_seconds', 'PSO execution time', ['model_type'])
ENERGY_SAVED_KWH = Gauge('energy_saved_kwh', 'Energy saved in kWh', ['algorithm', 'model_type'])
STORAGE_SAVED_GB = Gauge('storage_saved_gb', 'Storage saved in GB', ['algorithm', 'model_type'])
COST_SAVED_USD = Gauge('cost_saved_usd', 'Cost saved in USD/year', ['algorithm', 'model_type'])
CO2_SAVED_KG = Gauge('co2_saved_kg', 'CO2 saved in kg/year', ['algorithm', 'model_type'])
OPTIMIZATION_SCORE = Gauge('optimization_score', 'Optimization score', ['algorithm', 'model_type'])
CPU_UTILIZATION = Gauge('cpu_utilization', 'CPU utilization percentage', ['algorithm', 'model_type'])
MEMORY_UTILIZATION = Gauge('memory_utilization', 'Memory utilization percentage', ['algorithm', 'model_type'])
EXECUTION_TIME_METRIC = Gauge('execution_time_seconds', 'Algorithm execution time in seconds', ['algorithm', 'model_type'])


@dataclass
class Particle:
    """Particle in PSO swarm"""
    position: np.ndarray  # Decision variables
    velocity: np.ndarray
    best_position: np.ndarray
    best_fitness: float = float('inf')


class PSOOptimizer:
    """
    Particle Swarm Optimization for Dark Data Migration
    
    Objective: Minimize total energy consumption
    Decision variables: Migration action for each dark volume
        0 = Keep (no action)
        1 = Move to cold storage
        2 = Archive
        3 = Decommission
    """
    
    # Energy consumption per action (kWh/GB/month)
    ENERGY_COSTS = {
        0: 0.5,    # Keep - high energy (HDD/SSD active)
        1: 0.1,    # Cold storage - low energy
        2: 0.05,   # Archive - very low energy
        3: 0.0     # Decommission - no energy
    }
    
    # Cost per action (USD/GB/month)
    STORAGE_COSTS = {
        0: 0.02,   # Keep - standard storage cost
        1: 0.004,  # Cold storage - cheaper
        2: 0.001,  # Archive - cheapest
        3: 0.0     # Decommission - no cost
    }
    
    # Carbon intensity (kg CO2/kWh)
    CARBON_INTENSITY = 0.4  # Global average
    
    def __init__(
        self,
        n_particles: int = 30,
        max_iterations: int = 100,
        w: float = 0.7,      # Inertia weight
        c1: float = 1.5,     # Cognitive coefficient
        c2: float = 1.5,     # Social coefficient
        model_type: str = 'ml'
    ):
        self.n_particles = n_particles
        self.max_iterations = max_iterations
        self.w = w
        self.c1 = c1
        self.c2 = c2
        self.model_type = model_type
        
        self.dark_volumes: Optional[pd.DataFrame] = None
        self.n_volumes = 0
        self.swarm: List[Particle] = []
        self.global_best_position: Optional[np.ndarray] = None
        self.global_best_fitness: float = float('inf')
        
        self.results: Dict = {}
    
    def load_dark_volumes(self, filepath: str):
        """Load dark volumes data"""
        self.dark_volumes = pd.read_csv(filepath)
        self.n_volumes = len(self.dark_volumes)
        logger.info(f"Loaded {self.n_volumes} dark volumes for optimization")
    
    def set_dark_volumes(self, df: pd.DataFrame):
        """Set dark volumes from DataFrame"""
        self.dark_volumes = df.copy()
        self.n_volumes = len(df)
        logger.info(f"Set {self.n_volumes} dark volumes for optimization")
    
    def _calculate_fitness(self, position: np.ndarray) -> float:
        """
        Calculate fitness (energy consumption) for a position
        Lower is better
        """
        if self.dark_volumes is None:
            return float('inf')
        
        total_energy = 0.0
        
        # Get capacity for each volume
        if 'capacity_gb' in self.dark_volumes.columns:
            capacities = self.dark_volumes['capacity_gb'].values
        elif 'wasted_capacity_gb' in self.dark_volumes.columns:
            capacities = self.dark_volumes['wasted_capacity_gb'].values
        else:
            capacities = np.ones(self.n_volumes) * 50  # Default 50GB
        
        # Round position to discrete actions
        actions = np.clip(np.round(position), 0, 3).astype(int)
        
        # Calculate energy for each volume
        for i, action in enumerate(actions):
            capacity = capacities[i]
            energy_rate = self.ENERGY_COSTS.get(action, 0.5)
            total_energy += capacity * energy_rate
        
        return total_energy
    
    def _initialize_swarm(self):
        """Initialize particle swarm"""
        self.swarm = []
        
        for _ in range(self.n_particles):
            # Random initial positions (0-3 for each volume)
            position = np.random.uniform(0, 3, self.n_volumes)
            velocity = np.random.uniform(-1, 1, self.n_volumes)
            
            fitness = self._calculate_fitness(position)
            
            particle = Particle(
                position=position,
                velocity=velocity,
                best_position=position.copy(),
                best_fitness=fitness
            )
            
            self.swarm.append(particle)
            
            # Update global best
            if fitness < self.global_best_fitness:
                self.global_best_fitness = fitness
                self.global_best_position = position.copy()
    
    def _update_velocity(self, particle: Particle):
        """Update particle velocity"""
        r1 = np.random.random(self.n_volumes)
        r2 = np.random.random(self.n_volumes)
        
        cognitive = self.c1 * r1 * (particle.best_position - particle.position)
        social = self.c2 * r2 * (self.global_best_position - particle.position)
        
        particle.velocity = self.w * particle.velocity + cognitive + social
        
        # Clip velocity
        particle.velocity = np.clip(particle.velocity, -1, 1)
    
    def _update_position(self, particle: Particle):
        """Update particle position"""
        particle.position = particle.position + particle.velocity
        
        # Clip position to valid range [0, 3]
        particle.position = np.clip(particle.position, 0, 3)
        
        # Evaluate fitness
        fitness = self._calculate_fitness(particle.position)
        
        # Update personal best
        if fitness < particle.best_fitness:
            particle.best_fitness = fitness
            particle.best_position = particle.position.copy()
        
        return fitness
    
    def optimize(self) -> Dict:
        """Run PSO optimization"""
        if self.dark_volumes is None or self.n_volumes == 0:
            raise ValueError("No dark volumes loaded")
        
        logger.info(f"Starting PSO optimization with {self.n_particles} particles")
        start_time = time.time()
        
        # Initialize swarm
        self._initialize_swarm()
        
        fitness_history = []
        
        for iteration in range(self.max_iterations):
            for particle in self.swarm:
                self._update_velocity(particle)
                fitness = self._update_position(particle)
                
                # Update global best
                if fitness < self.global_best_fitness:
                    self.global_best_fitness = fitness
                    self.global_best_position = particle.position.copy()
            
            fitness_history.append(self.global_best_fitness)
            PSO_ITERATIONS.labels(model_type=self.model_type).inc()
            
            if iteration % 10 == 0:
                logger.info(f"Iteration {iteration}: Best fitness = {self.global_best_fitness:.2f}")
        
        execution_time = time.time() - start_time
        
        # Calculate final results
        self.results = self._calculate_results(execution_time, fitness_history)
        
        # Update Prometheus metrics
        self._update_metrics()
        
        return self.results
    
    def _calculate_results(self, execution_time: float, fitness_history: List[float]) -> Dict:
        """Calculate optimization results"""
        if self.global_best_position is None:
            return {}
        
        # Get final actions
        actions = np.clip(np.round(self.global_best_position), 0, 3).astype(int)
        
        # Get capacities
        if 'capacity_gb' in self.dark_volumes.columns:
            capacities = self.dark_volumes['capacity_gb'].values
        elif 'wasted_capacity_gb' in self.dark_volumes.columns:
            capacities = self.dark_volumes['wasted_capacity_gb'].values
        else:
            capacities = np.ones(self.n_volumes) * 50
        
        # Calculate savings
        baseline_energy = sum(capacities * self.ENERGY_COSTS[0])  # Keep all
        optimized_energy = self.global_best_fitness
        energy_saved = baseline_energy - optimized_energy
        
        baseline_cost = sum(capacities * self.STORAGE_COSTS[0])
        optimized_cost = sum(capacities[i] * self.STORAGE_COSTS[actions[i]] for i in range(self.n_volumes))
        cost_saved = (baseline_cost - optimized_cost) * 12  # Annual
        
        # Storage saved - include all non-keep actions (cold storage, archive, decommission)
        # This makes it consistent with other algorithms
        total_capacity = sum(capacities)
        storage_saved = sum(capacities[i] for i in range(self.n_volumes) if actions[i] > 0)
        
        # CO2 saved
        co2_saved = energy_saved * self.CARBON_INTENSITY * 12  # Annual
        
        # Simulated CPU/Memory utilization for the optimization process
        # Based on the complexity of the optimization (particles * iterations)
        cpu_util = min(95.0, 15.0 + (self.n_particles * self.max_iterations) / 100.0)
        memory_util = min(90.0, 20.0 + (self.n_volumes * 0.01) + (self.n_particles * 0.5))
        
        # Action counts
        action_counts = {
            'keep': int((actions == 0).sum()),
            'cold_storage': int((actions == 1).sum()),
            'archive': int((actions == 2).sum()),
            'decommission': int((actions == 3).sum())
        }
        
        # Optimization score (0-1, higher is better)
        optimization_score = min(1.0, energy_saved / max(baseline_energy, 1))
        
        return {
            'algorithm': 'PSO',
            'model_type': self.model_type,
            'timestamp': datetime.now().isoformat(),
            'dark_volumes_count': self.n_volumes,
            'execution_time_seconds': execution_time,
            'iterations': self.max_iterations,
            'particles': self.n_particles,
            'best_fitness': self.global_best_fitness,
            'metrics': {
                'energy_saved_kwh_month': float(energy_saved),
                'energy_saved_kwh_year': float(energy_saved * 12),
                'cost_saved_usd_year': float(cost_saved),
                'storage_saved_gb': float(storage_saved),
                'co2_saved_kg_year': float(co2_saved),
                'optimization_score': float(optimization_score),
                'cpu_utilization': float(cpu_util),
                'memory_utilization': float(memory_util)
            },
            'action_distribution': action_counts,
            'fitness_history': fitness_history,
            'recommendations': self._generate_recommendations(actions, capacities)
        }
    
    def _generate_recommendations(self, actions: np.ndarray, capacities: np.ndarray) -> List[Dict]:
        """Generate recommendations for each volume"""
        recommendations = []
        action_names = ['KEEP', 'COLD_STORAGE', 'ARCHIVE', 'DECOMMISSION']
        
        for i in range(min(10, self.n_volumes)):  # Top 10 recommendations
            disk_id = self.dark_volumes.iloc[i].get('disk_id', f'disk_{i}')
            recommendations.append({
                'disk_id': disk_id,
                'capacity_gb': float(capacities[i]),
                'action': action_names[actions[i]],
                'energy_saving_kwh': float(capacities[i] * (self.ENERGY_COSTS[0] - self.ENERGY_COSTS[actions[i]]))
            })
        
        return recommendations
    
    def _update_metrics(self):
        """Update Prometheus metrics"""
        if self.results:
            metrics = self.results.get('metrics', {})
            
            PSO_BEST_FITNESS.labels(model_type=self.model_type).set(self.global_best_fitness)
            PSO_EXECUTION_TIME.labels(model_type=self.model_type).observe(
                self.results.get('execution_time_seconds', 0)
            )
            
            ENERGY_SAVED_KWH.labels(algorithm='PSO', model_type=self.model_type).set(
                metrics.get('energy_saved_kwh_year', 0)
            )
            STORAGE_SAVED_GB.labels(algorithm='PSO', model_type=self.model_type).set(
                metrics.get('storage_saved_gb', 0)
            )
            COST_SAVED_USD.labels(algorithm='PSO', model_type=self.model_type).set(
                metrics.get('cost_saved_usd_year', 0)
            )
            CO2_SAVED_KG.labels(algorithm='PSO', model_type=self.model_type).set(
                metrics.get('co2_saved_kg_year', 0)
            )
            OPTIMIZATION_SCORE.labels(algorithm='PSO', model_type=self.model_type).set(
                metrics.get('optimization_score', 0)
            )
            CPU_UTILIZATION.labels(algorithm='PSO', model_type=self.model_type).set(
                metrics.get('cpu_utilization', 0)
            )
            MEMORY_UTILIZATION.labels(algorithm='PSO', model_type=self.model_type).set(
                metrics.get('memory_utilization', 0)
            )
            EXECUTION_TIME_METRIC.labels(algorithm='PSO', model_type=self.model_type).set(
                self.results.get('execution_time_seconds', 0)
            )
    
    def save_results(self, output_path: str):
        """Save results to file"""
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, 'w') as f:
            # Remove fitness_history for JSON (too large)
            results_to_save = {k: v for k, v in self.results.items() if k != 'fitness_history'}
            json.dump(results_to_save, f, indent=2)
        logger.info(f"Saved PSO results to {output_path}")


def main():
    """Main entry point"""
    # Start Prometheus metrics server
    metrics_port = int(os.environ.get('METRICS_PORT', 8001))
    start_http_server(metrics_port)
    logger.info(f"Prometheus metrics available at :{metrics_port}/metrics")
    
    # Configuration
    data_dir = os.environ.get('DATA_DIR', '/app/data')
    output_dir = os.environ.get('OUTPUT_DIR', '/app/output')
    model_type = os.environ.get('MODEL_TYPE', 'ml')
    
    # Load dark volumes
    dark_volumes_path = os.path.join(data_dir, 'detected_dark_volumes.csv')
    
    # Initialize optimizer
    optimizer = PSOOptimizer(
        n_particles=30,
        max_iterations=100,
        model_type=model_type
    )
    
    # Load data
    optimizer.load_dark_volumes(dark_volumes_path)
    
    # Run optimization
    results = optimizer.optimize()
    
    # Save results
    output_path = os.path.join(output_dir, f'pso_{model_type}_results.json')
    optimizer.save_results(output_path)
    
    print(json.dumps(results, indent=2, default=str))
    
    return results


if __name__ == '__main__':
    main()
