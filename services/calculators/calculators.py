"""
Energy Calculator for Dark Data Operations
Calculates energy consumption and savings for storage operations
"""

import os
import json
import logging
from typing import Dict, List, Optional
from datetime import datetime

import pandas as pd
from prometheus_client import Gauge

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Prometheus metrics
ENERGY_CONSUMPTION_KWH = Gauge('energy_consumption_kwh', 'Current energy consumption', ['storage_type'])
ENERGY_SAVINGS_KWH = Gauge('energy_savings_kwh', 'Energy savings', ['action'])


class EnergyCalculator:
    """
    Calculate energy consumption for storage operations
    
    Based on industry data:
    - HDD: ~6-8W per drive
    - SSD: ~2-4W per drive
    - Server: ~300-500W average
    
    Converted to kWh/GB/month for easier calculation
    """
    
    # Energy consumption rates (kWh/GB/month)
    ENERGY_RATES = {
        'hdd_active': 0.5,      # Active HDD
        'ssd_active': 0.3,      # Active SSD
        'cold_storage': 0.1,    # Cold/infrequent access
        'archive': 0.05,        # Deep archive (tape-like)
        'decommissioned': 0.0   # Deleted - no energy
    }
    
    # Power Usage Effectiveness (datacenter overhead)
    PUE = 1.6  # Industry average (cooling, infrastructure)
    
    def __init__(self):
        self.results: Dict = {}
    
    def calculate_baseline_energy(self, df: pd.DataFrame) -> Dict:
        """
        Calculate baseline energy for dark volumes if kept active
        
        Args:
            df: DataFrame with dark volumes
            
        Returns:
            Energy metrics
        """
        total_capacity = 0
        disk_type_breakdown = {'hdd': 0, 'ssd': 0}
        
        for _, row in df.iterrows():
            capacity = row.get('capacity_gb', row.get('wasted_capacity_gb', 50))
            disk_type = row.get('disk_type', 1)  # 0=SSD, 1=HDD
            
            total_capacity += capacity
            if disk_type == 0:
                disk_type_breakdown['ssd'] += capacity
            else:
                disk_type_breakdown['hdd'] += capacity
        
        # Calculate energy
        hdd_energy = disk_type_breakdown['hdd'] * self.ENERGY_RATES['hdd_active']
        ssd_energy = disk_type_breakdown['ssd'] * self.ENERGY_RATES['ssd_active']
        
        monthly_energy = (hdd_energy + ssd_energy) * self.PUE
        annual_energy = monthly_energy * 12
        
        return {
            'total_capacity_gb': total_capacity,
            'hdd_capacity_gb': disk_type_breakdown['hdd'],
            'ssd_capacity_gb': disk_type_breakdown['ssd'],
            'monthly_energy_kwh': monthly_energy,
            'annual_energy_kwh': annual_energy,
            'pue_factor': self.PUE
        }
    
    def calculate_optimized_energy(self, df: pd.DataFrame, actions: Dict[str, int]) -> Dict:
        """
        Calculate energy after optimization actions
        
        Args:
            df: DataFrame with dark volumes
            actions: Count of each action type
            
        Returns:
            Energy metrics after optimization
        """
        total_capacity = df['capacity_gb'].sum() if 'capacity_gb' in df.columns else len(df) * 50
        
        # Distribute capacity by actions
        keep_pct = actions.get('keep', 0) / max(1, sum(actions.values()))
        cold_pct = actions.get('cold_storage', 0) / max(1, sum(actions.values()))
        archive_pct = actions.get('archive', 0) / max(1, sum(actions.values()))
        decom_pct = actions.get('decommission', 0) / max(1, sum(actions.values()))
        
        keep_energy = total_capacity * keep_pct * self.ENERGY_RATES['hdd_active']
        cold_energy = total_capacity * cold_pct * self.ENERGY_RATES['cold_storage']
        archive_energy = total_capacity * archive_pct * self.ENERGY_RATES['archive']
        decom_energy = 0  # No energy for decommissioned
        
        monthly_energy = (keep_energy + cold_energy + archive_energy) * self.PUE
        annual_energy = monthly_energy * 12
        
        return {
            'monthly_energy_kwh': monthly_energy,
            'annual_energy_kwh': annual_energy,
            'breakdown': {
                'keep_kwh': keep_energy * 12 * self.PUE,
                'cold_storage_kwh': cold_energy * 12 * self.PUE,
                'archive_kwh': archive_energy * 12 * self.PUE,
                'decommission_kwh': 0
            }
        }
    
    def calculate_savings(self, baseline: Dict, optimized: Dict) -> Dict:
        """Calculate energy savings"""
        annual_saved = baseline['annual_energy_kwh'] - optimized['annual_energy_kwh']
        monthly_saved = baseline['monthly_energy_kwh'] - optimized['monthly_energy_kwh']
        
        reduction_pct = (annual_saved / baseline['annual_energy_kwh'] * 100) if baseline['annual_energy_kwh'] > 0 else 0
        
        return {
            'monthly_savings_kwh': monthly_saved,
            'annual_savings_kwh': annual_saved,
            'reduction_percent': reduction_pct
        }


class CarbonCalculator:
    """
    Calculate carbon emissions from energy consumption
    Uses WattTime data when available
    """
    
    # Default carbon intensities by region (kg CO2/kWh)
    CARBON_INTENSITIES = {
        'us-west': 0.234,
        'us-east': 0.386,
        'eu-north': 0.017,
        'eu-west': 0.296,
        'asia-pacific': 0.708,
        'global': 0.475
    }
    
    def __init__(self, region: str = 'global'):
        self.region = region
        self.carbon_intensity = self.CARBON_INTENSITIES.get(region, 0.475)
    
    def calculate_emissions(self, energy_kwh: float) -> float:
        """Calculate CO2 emissions in kg"""
        return energy_kwh * self.carbon_intensity
    
    def calculate_savings(self, baseline_energy_kwh: float, 
                         optimized_energy_kwh: float) -> Dict:
        """Calculate carbon savings"""
        baseline_carbon = self.calculate_emissions(baseline_energy_kwh)
        optimized_carbon = self.calculate_emissions(optimized_energy_kwh)
        saved_carbon = baseline_carbon - optimized_carbon
        
        return {
            'baseline_co2_kg': baseline_carbon,
            'optimized_co2_kg': optimized_carbon,
            'saved_co2_kg': saved_carbon,
            'reduction_percent': (saved_carbon / baseline_carbon * 100) if baseline_carbon > 0 else 0,
            'carbon_intensity_kg_kwh': self.carbon_intensity,
            'region': self.region
        }


class CostCalculator:
    """Calculate storage costs and savings"""
    
    # Storage costs (USD/GB/month)
    STORAGE_COSTS = {
        'standard': 0.023,
        'infrequent': 0.0125,
        'cold': 0.004,
        'archive': 0.001,
        'decommission': 0.0
    }
    
    # Operation costs
    OPERATION_COSTS = {
        'migration_per_gb': 0.001,  # Data transfer cost
        'delete_per_request': 0.0004
    }
    
    def calculate_baseline_cost(self, df: pd.DataFrame) -> Dict:
        """Calculate baseline storage cost"""
        total_capacity = df['capacity_gb'].sum() if 'capacity_gb' in df.columns else len(df) * 50
        
        monthly_cost = total_capacity * self.STORAGE_COSTS['standard']
        annual_cost = monthly_cost * 12
        
        return {
            'monthly_cost_usd': monthly_cost,
            'annual_cost_usd': annual_cost,
            'total_capacity_gb': total_capacity
        }
    
    def calculate_optimized_cost(self, df: pd.DataFrame, actions: Dict[str, int]) -> Dict:
        """Calculate cost after optimization"""
        total_capacity = df['capacity_gb'].sum() if 'capacity_gb' in df.columns else len(df) * 50
        total_actions = max(1, sum(actions.values()))
        
        # Calculate monthly cost by action
        keep_cost = (actions.get('keep', 0) / total_actions) * total_capacity * self.STORAGE_COSTS['standard']
        cold_cost = (actions.get('cold_storage', 0) / total_actions) * total_capacity * self.STORAGE_COSTS['cold']
        archive_cost = (actions.get('archive', 0) / total_actions) * total_capacity * self.STORAGE_COSTS['archive']
        decom_cost = 0
        
        monthly_cost = keep_cost + cold_cost + archive_cost + decom_cost
        
        # One-time migration costs
        migration_capacity = (1 - actions.get('keep', 0) / total_actions) * total_capacity
        migration_cost = migration_capacity * self.OPERATION_COSTS['migration_per_gb']
        
        return {
            'monthly_cost_usd': monthly_cost,
            'annual_cost_usd': monthly_cost * 12,
            'migration_cost_usd': migration_cost,
            'total_first_year_cost_usd': monthly_cost * 12 + migration_cost
        }
    
    def calculate_savings(self, baseline: Dict, optimized: Dict) -> Dict:
        """Calculate cost savings"""
        annual_saved = baseline['annual_cost_usd'] - optimized['annual_cost_usd']
        
        # Account for migration costs in first year
        first_year_savings = baseline['annual_cost_usd'] - optimized['total_first_year_cost_usd']
        
        return {
            'annual_savings_usd': annual_saved,
            'first_year_savings_usd': first_year_savings,
            'monthly_savings_usd': annual_saved / 12,
            'roi_percent': (annual_saved / optimized.get('migration_cost_usd', 1) * 100) 
                          if optimized.get('migration_cost_usd', 0) > 0 else float('inf')
        }


class StorageCalculator:
    """Calculate storage metrics"""
    
    def calculate_metrics(self, df: pd.DataFrame) -> Dict:
        """Calculate storage metrics from dark volumes"""
        if 'capacity_gb' in df.columns:
            total_capacity = df['capacity_gb'].sum()
        else:
            total_capacity = len(df) * 50
        
        if 'wasted_capacity_gb' in df.columns:
            wasted_capacity = df['wasted_capacity_gb'].sum()
        else:
            wasted_capacity = total_capacity * 0.9
        
        if 'utilization_pct' in df.columns:
            avg_utilization = df['utilization_pct'].mean()
        else:
            avg_utilization = 5.0  # Assume 5% for dark data
        
        return {
            'total_capacity_gb': float(total_capacity),
            'wasted_capacity_gb': float(wasted_capacity),
            'average_utilization_pct': float(avg_utilization),
            'recovery_potential_gb': float(wasted_capacity),
            'volume_count': len(df)
        }
    
    def calculate_recovery(self, df: pd.DataFrame, actions: Dict[str, int]) -> Dict:
        """Calculate storage recovery from actions"""
        total_capacity = df['capacity_gb'].sum() if 'capacity_gb' in df.columns else len(df) * 50
        total_actions = max(1, sum(actions.values()))
        
        # Only decommission truly recovers storage
        decom_pct = actions.get('decommission', 0) / total_actions
        recovered_gb = total_capacity * decom_pct
        
        return {
            'recovered_gb': float(recovered_gb),
            'recovery_percent': float(decom_pct * 100),
            'remaining_gb': float(total_capacity - recovered_gb)
        }
