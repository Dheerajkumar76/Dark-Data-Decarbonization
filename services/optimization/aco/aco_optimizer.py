"""
ACO (Ant Colony Optimization) for Dark Data Resource Optimization
Optimizes server consolidation to maximize CPU utilization
"""

import os
import json
import logging
import time
import random
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
import pandas as pd
from prometheus_client import Counter, Gauge, Histogram, start_http_server

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Prometheus metrics
ACO_ITERATIONS = Counter('aco_iterations_total', 'Total ACO iterations', ['model_type'])
ACO_BEST_FITNESS = Gauge('aco_best_fitness', 'Best fitness value', ['model_type'])
ACO_EXECUTION_TIME = Histogram('aco_execution_time_seconds', 'ACO execution time', ['model_type'])
CPU_UTILIZATION = Gauge('cpu_utilization', 'CPU utilization percentage', ['algorithm', 'model_type'])
MEMORY_UTILIZATION = Gauge('memory_utilization', 'Memory utilization percentage', ['algorithm', 'model_type'])
SERVERS_CONSOLIDATED = Gauge('servers_consolidated', 'Number of servers after consolidation', ['algorithm', 'model_type'])
ENERGY_SAVED_KWH = Gauge('energy_saved_kwh', 'Energy saved in kWh', ['algorithm', 'model_type'])
STORAGE_SAVED_GB = Gauge('storage_saved_gb', 'Storage saved in GB', ['algorithm', 'model_type'])
COST_SAVED_USD = Gauge('cost_saved_usd', 'Cost saved in USD/year', ['algorithm', 'model_type'])
CO2_SAVED_KG = Gauge('co2_saved_kg', 'CO2 saved in kg/year', ['algorithm', 'model_type'])
OPTIMIZATION_SCORE = Gauge('optimization_score', 'Optimization score', ['algorithm', 'model_type'])
EXECUTION_TIME_METRIC = Gauge('execution_time_seconds', 'Algorithm execution time in seconds', ['algorithm', 'model_type'])


@dataclass
class Server:
    """Virtual server for consolidation"""
    id: int
    max_cpu: float = 100.0  # Total CPU capacity
    max_memory: float = 256.0  # Total memory in GB
    used_cpu: float = 0.0
    used_memory: float = 0.0
    volumes: List[int] = field(default_factory=list)
    
    @property
    def cpu_utilization(self) -> float:
        return (self.used_cpu / self.max_cpu) * 100 if self.max_cpu > 0 else 0
    
    @property
    def memory_utilization(self) -> float:
        return (self.used_memory / self.max_memory) * 100 if self.max_memory > 0 else 0
    
    def can_fit(self, cpu: float, memory: float) -> bool:
        return (self.used_cpu + cpu <= self.max_cpu and 
                self.used_memory + memory <= self.max_memory)
    
    def add_volume(self, volume_id: int, cpu: float, memory: float):
        self.volumes.append(volume_id)
        self.used_cpu += cpu
        self.used_memory += memory


@dataclass
class Ant:
    """Ant for ACO algorithm"""
    path: List[Tuple[int, int]] = field(default_factory=list)  # (volume_id, server_id) pairs
    fitness: float = 0.0


class ACOOptimizer:
    """
    Ant Colony Optimization for Dark Data Server Consolidation
    
    Objective: Maximize CPU utilization through consolidation
    """
    
    def __init__(
        self,
        n_ants: int = 20,
        max_iterations: int = 50,
        alpha: float = 1.0,      # Pheromone importance
        beta: float = 2.0,       # Heuristic importance
        rho: float = 0.5,        # Evaporation rate
        Q: float = 100.0,        # Pheromone deposit amount
        model_type: str = 'ml'
    ):
        self.n_ants = n_ants
        self.max_iterations = max_iterations
        self.alpha = alpha
        self.beta = beta
        self.rho = rho
        self.Q = Q
        self.model_type = model_type
        
        self.dark_volumes: Optional[pd.DataFrame] = None
        self.n_volumes = 0
        self.n_servers = 0
        
        self.pheromone: Optional[np.ndarray] = None  # Pheromone matrix [volumes x servers]
        self.best_solution: Optional[List[Tuple[int, int]]] = None
        self.best_fitness: float = 0.0
        
        self.results: Dict = {}
    
    def load_dark_volumes(self, filepath: str):
        """Load dark volumes data"""
        self.dark_volumes = pd.read_csv(filepath)
        self.n_volumes = len(self.dark_volumes)
        # Estimate initial server count (1 server per 50 volumes)
        self.n_servers = max(5, self.n_volumes // 50)
        logger.info(f"Loaded {self.n_volumes} dark volumes, using {self.n_servers} servers")
    
    def set_dark_volumes(self, df: pd.DataFrame):
        """Set dark volumes from DataFrame"""
        self.dark_volumes = df.copy()
        self.n_volumes = len(df)
        self.n_servers = max(5, self.n_volumes // 50)
        logger.info(f"Set {self.n_volumes} dark volumes, using {self.n_servers} servers")
    
    def _get_volume_resources(self, volume_idx: int) -> Tuple[float, float]:
        """Get CPU and memory requirements for a volume"""
        row = self.dark_volumes.iloc[volume_idx]
        
        # Estimate CPU from IOPS
        if 'total_iops' in row:
            cpu = min(10, row['total_iops'] * 0.01)  # Scale IOPS to CPU
        elif 'avg_read_iops' in row and 'avg_write_iops' in row:
            cpu = min(10, (row['avg_read_iops'] + row['avg_write_iops']) * 0.01)
        else:
            cpu = 1.0  # Default
        
        # Memory from vm_memory_gb
        if 'vm_memory_gb' in row:
            memory = min(32, row['vm_memory_gb'])
        else:
            memory = 2.0  # Default
        
        return cpu, memory
    
    def _initialize_pheromone(self):
        """Initialize pheromone matrix"""
        self.pheromone = np.ones((self.n_volumes, self.n_servers)) * 0.1
    
    def _calculate_heuristic(self, volume_idx: int, server: Server) -> float:
        """Calculate heuristic value for placing volume on server"""
        cpu, memory = self._get_volume_resources(volume_idx)
        
        if not server.can_fit(cpu, memory):
            return 0.0
        
        # Prefer servers with higher current utilization (pack tightly)
        current_util = (server.cpu_utilization + server.memory_utilization) / 2
        
        # Calculate utilization after adding this volume
        new_cpu_util = ((server.used_cpu + cpu) / server.max_cpu) * 100
        new_mem_util = ((server.used_memory + memory) / server.max_memory) * 100
        
        # Heuristic: prefer to increase utilization towards target (80-90%)
        target_util = 85
        util_after = (new_cpu_util + new_mem_util) / 2
        
        # Reward getting closer to target, penalize over-utilization
        if util_after > 95:
            return 0.1  # Very low preference for over-utilized servers
        elif util_after >= 80:
            return 10.0  # High preference for 80-95% utilization
        else:
            return 1.0 + util_after / 10  # Moderate preference
    
    def _select_server(self, ant: Ant, volume_idx: int, servers: List[Server]) -> int:
        """Select server for volume using ACO probability"""
        probabilities = []
        
        for server_idx, server in enumerate(servers):
            pheromone = self.pheromone[volume_idx, server_idx]
            heuristic = self._calculate_heuristic(volume_idx, server)
            
            prob = (pheromone ** self.alpha) * (heuristic ** self.beta)
            probabilities.append(prob)
        
        total = sum(probabilities)
        if total == 0:
            # No valid server, add a new one
            return -1
        
        probabilities = [p / total for p in probabilities]
        
        # Roulette wheel selection
        r = random.random()
        cumsum = 0
        for i, p in enumerate(probabilities):
            cumsum += p
            if r <= cumsum:
                return i
        
        return len(servers) - 1
    
    def _construct_solution(self) -> Tuple[List[Tuple[int, int]], List[Server]]:
        """Construct a solution (ant path)"""
        servers = [Server(id=i) for i in range(self.n_servers)]
        path = []
        
        # Process volumes in random order
        volume_order = list(range(self.n_volumes))
        random.shuffle(volume_order)
        
        for volume_idx in volume_order:
            cpu, memory = self._get_volume_resources(volume_idx)
            
            # Find valid servers
            valid_servers = [s for s in servers if s.can_fit(cpu, memory)]
            
            if not valid_servers:
                # Add new server if needed
                new_server = Server(id=len(servers))
                servers.append(new_server)
                valid_servers = [new_server]
            
            # Select server using ACO
            # Map back to original server indices
            valid_indices = [servers.index(s) for s in valid_servers]
            
            # Calculate selection probabilities
            probs = []
            for idx in valid_indices:
                pheromone = self.pheromone[volume_idx, min(idx, self.n_servers - 1)]
                heuristic = self._calculate_heuristic(volume_idx, servers[idx])
                probs.append((pheromone ** self.alpha) * (heuristic ** self.beta))
            
            total = sum(probs)
            if total > 0:
                probs = [p / total for p in probs]
                selected_idx = random.choices(valid_indices, weights=probs, k=1)[0]
            else:
                selected_idx = valid_indices[0]
            
            # Add volume to server
            servers[selected_idx].add_volume(volume_idx, cpu, memory)
            path.append((volume_idx, selected_idx))
        
        return path, servers
    
    def _calculate_fitness(self, servers: List[Server]) -> float:
        """
        Calculate fitness (higher is better)
        Goal: Maximize CPU utilization while minimizing server count
        """
        active_servers = [s for s in servers if len(s.volumes) > 0]
        
        if not active_servers:
            return 0.0
        
        # Average CPU utilization
        avg_cpu_util = np.mean([s.cpu_utilization for s in active_servers])
        
        # Average memory utilization
        avg_mem_util = np.mean([s.memory_utilization for s in active_servers])
        
        # Consolidation bonus (fewer servers is better)
        consolidation_ratio = 1 - (len(active_servers) / max(1, self.n_volumes / 10))
        
        # Combined fitness
        fitness = (avg_cpu_util * 0.5 + avg_mem_util * 0.3 + consolidation_ratio * 20)
        
        return fitness
    
    def _update_pheromone(self, ants: List[Ant]):
        """Update pheromone matrix"""
        # Evaporation
        self.pheromone *= (1 - self.rho)
        
        # Deposit pheromone
        for ant in ants:
            if ant.fitness > 0:
                deposit = self.Q * ant.fitness / 100
                for volume_idx, server_idx in ant.path:
                    if server_idx < self.n_servers:
                        self.pheromone[volume_idx, server_idx] += deposit
    
    def optimize(self) -> Dict:
        """Run ACO optimization"""
        if self.dark_volumes is None or self.n_volumes == 0:
            raise ValueError("No dark volumes loaded")
        
        logger.info(f"Starting ACO optimization with {self.n_ants} ants")
        start_time = time.time()
        
        # Initialize pheromone
        self._initialize_pheromone()
        
        fitness_history = []
        best_servers = None
        
        for iteration in range(self.max_iterations):
            ants = []
            
            for _ in range(self.n_ants):
                path, servers = self._construct_solution()
                fitness = self._calculate_fitness(servers)
                
                ant = Ant(path=path, fitness=fitness)
                ants.append(ant)
                
                # Update best solution
                if fitness > self.best_fitness:
                    self.best_fitness = fitness
                    self.best_solution = path
                    best_servers = servers
            
            self._update_pheromone(ants)
            fitness_history.append(self.best_fitness)
            ACO_ITERATIONS.labels(model_type=self.model_type).inc()
            
            if iteration % 10 == 0:
                logger.info(f"Iteration {iteration}: Best fitness = {self.best_fitness:.2f}")
        
        execution_time = time.time() - start_time
        
        # Calculate final results
        self.results = self._calculate_results(best_servers, execution_time, fitness_history)
        
        # Update Prometheus metrics
        self._update_metrics()
        
        return self.results
    
    def _calculate_results(self, servers: List[Server], execution_time: float, 
                          fitness_history: List[float]) -> Dict:
        """Calculate optimization results"""
        if servers is None:
            return {}
        
        active_servers = [s for s in servers if len(s.volumes) > 0]
        
        # Calculate metrics
        avg_cpu_util = np.mean([s.cpu_utilization for s in active_servers]) if active_servers else 0
        avg_mem_util = np.mean([s.memory_utilization for s in active_servers]) if active_servers else 0
        
        # Storage stats
        if 'capacity_gb' in self.dark_volumes.columns:
            total_capacity = self.dark_volumes['capacity_gb'].sum()
        elif 'wasted_capacity_gb' in self.dark_volumes.columns:
            total_capacity = self.dark_volumes['wasted_capacity_gb'].sum()
        else:
            total_capacity = self.n_volumes * 50
        
        # Original server count (before consolidation) - 1 server per volume
        original_servers = self.n_volumes
        servers_reduced = max(0, original_servers - len(active_servers))
        
        # Storage saved through consolidation (volumes on fewer servers = decommissioned storage)
        storage_saved = total_capacity * (servers_reduced / max(1, original_servers))
        
        # Calculate savings using same methodology as PSO for consistency
        # Energy costs per action (kWh/GB/month) - same as PSO
        ENERGY_COSTS = {0: 0.5, 1: 0.1, 2: 0.05, 3: 0.0}  # Keep, Cold, Archive, Decommission
        STORAGE_COSTS = {0: 0.02, 1: 0.004, 2: 0.001, 3: 0.0}  # USD/GB/month
        
        # Energy calculation: baseline is if all kept vs consolidated (moved to cold/archive)
        energy_per_gb_month = 0.5
        baseline_energy = total_capacity * energy_per_gb_month * 12  # Annual baseline
        
        # Consolidated volumes go to cold storage (action 1) = 0.1 kWh/GB/month
        # Unconsolidated volumes are decommissioned (action 3) = 0 kWh/GB/month
        consolidated_energy = total_capacity * (1 - servers_reduced / max(1, original_servers)) * 0.1 * 12
        energy_saved = baseline_energy - consolidated_energy
        
        # Cost savings - consistent with PSO approach (USD/GB/month)
        baseline_cost = total_capacity * STORAGE_COSTS[0] * 12  # If all kept
        # Consolidated = cold storage cost, decommissioned = no cost
        consolidated_ratio = 1 - servers_reduced / max(1, original_servers)
        optimized_cost = total_capacity * consolidated_ratio * STORAGE_COSTS[1] * 12
        cost_saved = baseline_cost - optimized_cost
        
        # CO2 savings (0.4 kg CO2/kWh)
        carbon_intensity = 0.4
        co2_saved = energy_saved * carbon_intensity
        
        return {
            'algorithm': 'ACO',
            'model_type': self.model_type,
            'timestamp': datetime.now().isoformat(),
            'dark_volumes_count': self.n_volumes,
            'execution_time_seconds': execution_time,
            'iterations': self.max_iterations,
            'ants': self.n_ants,
            'best_fitness': self.best_fitness,
            'consolidation': {
                'original_servers': original_servers,
                'consolidated_servers': len(active_servers),
                'servers_reduced': servers_reduced,
                'consolidation_ratio': len(active_servers) / max(1, original_servers)
            },
            'metrics': {
                'avg_cpu_utilization': float(avg_cpu_util),
                'avg_memory_utilization': float(avg_mem_util),
                'energy_saved_kwh_year': float(energy_saved),
                'cost_saved_usd_year': float(cost_saved),
                'storage_saved_gb': float(total_capacity * 0.9),  # Assume 90% is dark
                'co2_saved_kg_year': float(co2_saved),
                'optimization_score': float(min(1.0, energy_saved / max(baseline_energy, 1)))
            },
            'server_details': [
                {
                    'server_id': s.id,
                    'volumes_count': len(s.volumes),
                    'cpu_utilization': float(s.cpu_utilization),
                    'memory_utilization': float(s.memory_utilization)
                }
                for s in active_servers[:10]  # Top 10 servers
            ],
            'fitness_history': fitness_history
        }
    
    def _update_metrics(self):
        """Update Prometheus metrics"""
        if self.results:
            metrics = self.results.get('metrics', {})
            consolidation = self.results.get('consolidation', {})
            
            ACO_BEST_FITNESS.labels(model_type=self.model_type).set(self.best_fitness)
            ACO_EXECUTION_TIME.labels(model_type=self.model_type).observe(
                self.results.get('execution_time_seconds', 0)
            )
            
            CPU_UTILIZATION.labels(algorithm='ACO', model_type=self.model_type).set(
                metrics.get('avg_cpu_utilization', 0)
            )
            MEMORY_UTILIZATION.labels(algorithm='ACO', model_type=self.model_type).set(
                metrics.get('avg_memory_utilization', 0)
            )
            SERVERS_CONSOLIDATED.labels(algorithm='ACO', model_type=self.model_type).set(
                consolidation.get('consolidated_servers', 0)
            )
            ENERGY_SAVED_KWH.labels(algorithm='ACO', model_type=self.model_type).set(
                metrics.get('energy_saved_kwh_year', 0)
            )
            STORAGE_SAVED_GB.labels(algorithm='ACO', model_type=self.model_type).set(
                metrics.get('storage_saved_gb', 0)
            )
            COST_SAVED_USD.labels(algorithm='ACO', model_type=self.model_type).set(
                metrics.get('cost_saved_usd_year', 0)
            )
            CO2_SAVED_KG.labels(algorithm='ACO', model_type=self.model_type).set(
                metrics.get('co2_saved_kg_year', 0)
            )
            OPTIMIZATION_SCORE.labels(algorithm='ACO', model_type=self.model_type).set(
                metrics.get('optimization_score', 0)
            )
            EXECUTION_TIME_METRIC.labels(algorithm='ACO', model_type=self.model_type).set(
                self.results.get('execution_time_seconds', 0)
            )
    
    def save_results(self, output_path: str):
        """Save results to file"""
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, 'w') as f:
            results_to_save = {k: v for k, v in self.results.items() if k != 'fitness_history'}
            json.dump(results_to_save, f, indent=2)
        logger.info(f"Saved ACO results to {output_path}")


def main():
    """Main entry point"""
    metrics_port = int(os.environ.get('METRICS_PORT', 8002))
    start_http_server(metrics_port)
    logger.info(f"Prometheus metrics available at :{metrics_port}/metrics")
    
    data_dir = os.environ.get('DATA_DIR', '/app/data')
    output_dir = os.environ.get('OUTPUT_DIR', '/app/output')
    model_type = os.environ.get('MODEL_TYPE', 'ml')
    
    dark_volumes_path = os.path.join(data_dir, 'detected_dark_volumes.csv')
    
    optimizer = ACOOptimizer(
        n_ants=10,
        max_iterations=15,
        model_type=model_type
    )
    
    optimizer.load_dark_volumes(dark_volumes_path)
    results = optimizer.optimize()
    
    output_path = os.path.join(output_dir, f'aco_{model_type}_results.json')
    optimizer.save_results(output_path)
    
    print(json.dumps(results, indent=2, default=str))
    
    return results


if __name__ == '__main__':
    main()
