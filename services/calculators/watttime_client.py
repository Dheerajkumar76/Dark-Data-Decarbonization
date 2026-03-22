"""
WattTime API Client
Provides real-time carbon intensity data for carbon-aware scheduling
"""

import os
import json
import logging
import time
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
import requests
from functools import lru_cache

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class WattTimeClient:
    """
    Client for WattTime API
    
    WattTime provides real-time and historical carbon intensity data
    for electricity grids worldwide.
    
    API Documentation: https://www.watttime.org/api-documentation/
    """
    
    BASE_URL = "https://api.watttime.org"
    
    # Default carbon intensity values by region (kg CO2/kWh)
    # Used as fallback when API is unavailable
    DEFAULT_CARBON_INTENSITY = {
        'US-CAL-CISO': 0.234,  # California
        'US-TEX-ERCO': 0.441,  # Texas
        'US-MIDA-PJM': 0.386,  # Mid-Atlantic
        'US-NE-ISNE': 0.283,   # New England
        'US-NW-BPAT': 0.087,   # Pacific Northwest (hydropower)
        'EU-DE': 0.338,        # Germany
        'EU-FR': 0.056,        # France (nuclear)
        'EU-NO': 0.017,        # Norway (hydropower)
        'EU-PL': 0.635,        # Poland (coal)
        'ASIA-IN': 0.708,      # India
        'ASIA-CN': 0.581,      # China
        'GLOBAL': 0.475        # Global average
    }
    
    def __init__(
        self,
        username: Optional[str] = None,
        password: Optional[str] = None,
        cache_ttl: int = 300  # 5 minutes
    ):
        self.username = username or os.environ.get('WATTTIME_USERNAME')
        self.password = password or os.environ.get('WATTTIME_PASSWORD')
        self.token: Optional[str] = None
        self.token_expiry: Optional[datetime] = None
        self.cache_ttl = cache_ttl
        self._cache: Dict = {}
        self._cache_time: Dict = {}
        
        # Try to authenticate if credentials provided
        if self.username and self.password:
            self._authenticate()
    
    def _authenticate(self) -> bool:
        """Authenticate with WattTime API"""
        try:
            response = requests.get(
                f"{self.BASE_URL}/login",
                auth=(self.username, self.password),
                timeout=10
            )
            
            if response.status_code == 200:
                data = response.json()
                self.token = data.get('token')
                self.token_expiry = datetime.now() + timedelta(minutes=30)
                logger.info("WattTime authentication successful")
                return True
            else:
                logger.warning(f"WattTime authentication failed: {response.status_code}")
                return False
                
        except Exception as e:
            logger.error(f"WattTime authentication error: {e}")
            return False
    
    def _ensure_authenticated(self):
        """Ensure we have a valid token"""
        if self.token is None or (self.token_expiry and datetime.now() > self.token_expiry):
            if self.username and self.password:
                self._authenticate()
    
    def _get_headers(self) -> Dict:
        """Get request headers with auth token"""
        self._ensure_authenticated()
        if self.token:
            return {'Authorization': f'Bearer {self.token}'}
        return {}
    
    def _check_cache(self, key: str) -> Optional[any]:
        """Check if we have a valid cached value"""
        if key in self._cache:
            cache_time = self._cache_time.get(key, datetime.min)
            if datetime.now() - cache_time < timedelta(seconds=self.cache_ttl):
                return self._cache[key]
        return None
    
    def _set_cache(self, key: str, value: any):
        """Cache a value"""
        self._cache[key] = value
        self._cache_time[key] = datetime.now()
    
    def get_grid_region(self, latitude: float, longitude: float) -> Optional[str]:
        """
        Get the grid region for a location
        
        Args:
            latitude: Latitude
            longitude: Longitude
            
        Returns:
            Grid region code (e.g., 'CAISO_NORTH')
        """
        cache_key = f"region_{latitude}_{longitude}"
        cached = self._check_cache(cache_key)
        if cached:
            return cached
        
        try:
            response = requests.get(
                f"{self.BASE_URL}/v3/region-from-loc",
                params={'latitude': latitude, 'longitude': longitude},
                headers=self._get_headers(),
                timeout=10
            )
            
            if response.status_code == 200:
                data = response.json()
                region = data.get('region', data.get('abbrev'))
                self._set_cache(cache_key, region)
                return region
                
        except Exception as e:
            logger.error(f"Error getting grid region: {e}")
        
        return None
    
    def get_current_index(self, region: str) -> Dict:
        """
        Get current carbon intensity index for a region
        
        Args:
            region: Grid region code
            
        Returns:
            Dict with current carbon intensity data
        """
        cache_key = f"index_{region}"
        cached = self._check_cache(cache_key)
        if cached:
            return cached
        
        try:
            response = requests.get(
                f"{self.BASE_URL}/v3/signal-index",
                params={'region': region},
                headers=self._get_headers(),
                timeout=10
            )
            
            if response.status_code == 200:
                data = response.json()
                result = {
                    'region': region,
                    'timestamp': data.get('point_time'),
                    'index': data.get('signal_index', 50),
                    'frequency': data.get('frequency'),
                    'market': data.get('market'),
                    'source': 'watttime_api'
                }
                self._set_cache(cache_key, result)
                return result
                
        except Exception as e:
            logger.error(f"Error getting carbon index for {region}: {e}")
        
        # Return default
        return {
            'region': region,
            'timestamp': datetime.now().isoformat(),
            'index': 50,
            'source': 'default'
        }
    
    def get_carbon_intensity(self, region: str) -> float:
        """
        Get current carbon intensity in kg CO2/kWh for a region
        
        Args:
            region: Grid region code
            
        Returns:
            Carbon intensity in kg CO2/kWh
        """
        cache_key = f"intensity_{region}"
        cached = self._check_cache(cache_key)
        if cached:
            return cached
        
        try:
            response = requests.get(
                f"{self.BASE_URL}/v3/data",
                params={'region': region, 'style': 'moer'},
                headers=self._get_headers(),
                timeout=10
            )
            
            if response.status_code == 200:
                data = response.json()
                if data and len(data) > 0:
                    # MOER is in lbs CO2/MWh, convert to kg CO2/kWh
                    moer = data[0].get('value', 0)
                    intensity = moer * 0.000453592  # lbs/MWh to kg/kWh
                    self._set_cache(cache_key, intensity)
                    return intensity
                    
        except Exception as e:
            logger.error(f"Error getting carbon intensity for {region}: {e}")
        
        # Return default for region or global default
        return self.DEFAULT_CARBON_INTENSITY.get(region, 
               self.DEFAULT_CARBON_INTENSITY['GLOBAL'])
    
    def get_forecast(self, region: str, hours: int = 24) -> List[Dict]:
        """
        Get carbon intensity forecast for a region
        
        Args:
            region: Grid region code
            hours: Number of hours to forecast
            
        Returns:
            List of forecast entries
        """
        cache_key = f"forecast_{region}_{hours}"
        cached = self._check_cache(cache_key)
        if cached:
            return cached
        
        try:
            response = requests.get(
                f"{self.BASE_URL}/v3/forecast",
                params={'region': region},
                headers=self._get_headers(),
                timeout=10
            )
            
            if response.status_code == 200:
                data = response.json()
                forecast = [
                    {
                        'timestamp': entry.get('point_time'),
                        'value': entry.get('value', 0) * 0.000453592,  # Convert to kg/kWh
                        'version': entry.get('version')
                    }
                    for entry in data[:hours]
                ]
                self._set_cache(cache_key, forecast)
                return forecast
                
        except Exception as e:
            logger.error(f"Error getting forecast for {region}: {e}")
        
        # Return simulated forecast
        base_intensity = self.DEFAULT_CARBON_INTENSITY.get(region, 0.4)
        forecast = []
        now = datetime.now()
        
        for h in range(hours):
            # Simulate variation (lower at night, higher during day)
            hour_of_day = (now + timedelta(hours=h)).hour
            if 6 <= hour_of_day <= 18:
                variation = 1.0 + 0.2 * abs(12 - hour_of_day) / 6
            else:
                variation = 0.8
            
            forecast.append({
                'timestamp': (now + timedelta(hours=h)).isoformat(),
                'value': base_intensity * variation,
                'version': 'simulated'
            })
        
        return forecast
    
    def get_best_time_to_run(self, region: str, duration_hours: float = 1,
                             within_hours: int = 24) -> Dict:
        """
        Find the best time to run a workload based on carbon intensity
        
        Args:
            region: Grid region code
            duration_hours: Duration of the workload
            within_hours: Time window to consider
            
        Returns:
            Best start time and expected carbon intensity
        """
        forecast = self.get_forecast(region, within_hours)
        
        if not forecast:
            return {
                'best_time': datetime.now().isoformat(),
                'carbon_intensity': self.DEFAULT_CARBON_INTENSITY.get(region, 0.4),
                'recommendation': 'No forecast available, run now'
            }
        
        # Find lowest average intensity window
        best_start = 0
        best_avg = float('inf')
        
        duration_entries = max(1, int(duration_hours))
        
        for i in range(len(forecast) - duration_entries + 1):
            window = forecast[i:i + duration_entries]
            avg = sum(e['value'] for e in window) / len(window)
            
            if avg < best_avg:
                best_avg = avg
                best_start = i
        
        return {
            'best_time': forecast[best_start]['timestamp'],
            'carbon_intensity': best_avg,
            'current_intensity': forecast[0]['value'] if forecast else 0,
            'savings_percent': ((forecast[0]['value'] - best_avg) / forecast[0]['value'] * 100) 
                              if forecast and forecast[0]['value'] > 0 else 0,
            'recommendation': 'Wait' if best_start > 0 else 'Run now'
        }
    
    def compare_regions(self, regions: List[str]) -> List[Dict]:
        """
        Compare carbon intensity across regions
        
        Args:
            regions: List of region codes
            
        Returns:
            Sorted list of regions by carbon intensity (lowest first)
        """
        results = []
        
        for region in regions:
            intensity = self.get_carbon_intensity(region)
            results.append({
                'region': region,
                'carbon_intensity': intensity,
                'source': 'api' if self.token else 'default'
            })
        
        # Sort by intensity (lowest first = cleanest)
        results.sort(key=lambda x: x['carbon_intensity'])
        
        return results


# Singleton instance
_client: Optional[WattTimeClient] = None

def get_watttime_client() -> WattTimeClient:
    """Get or create WattTime client singleton"""
    global _client
    if _client is None:
        _client = WattTimeClient()
    return _client
