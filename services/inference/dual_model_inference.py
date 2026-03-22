"""
Dual Model Inference Service
Compares ML-based vs Rule-based predictions
"""

import os
import json
import logging
from typing import Dict, List, Optional
from datetime import datetime

import pandas as pd
import numpy as np
import joblib
from prometheus_client import Counter, Gauge, Histogram

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Prometheus metrics
INFERENCE_REQUESTS = Counter('inference_requests_total', 'Total inference requests', ['algorithm', 'model_type'])
INFERENCE_LATENCY = Histogram('inference_latency_seconds', 'Inference latency', 
                               ['algorithm', 'model_type'],
                               buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0])


class DualModelInference:
    """Dual model inference comparing ML vs Rule-based approaches"""
    
    def __init__(self, models_dir: str = '/app/models'):
        self.models_dir = models_dir
        
        # Load models
        self.ml_model = self._load_model('model_mlbased.joblib')
        self.rule_model = self._load_model('model_rulebased.joblib')
        
        # Load features
        self.ml_features = self._load_features('feature_columns_mlbased.json')
        self.rule_features = self._load_features('feature_columns_rulebased.json')
        
        # Load metadata
        self.metadata = self._load_metadata()
    
    def _load_model(self, filename: str):
        """Load a model from disk"""
        filepath = os.path.join(self.models_dir, filename)
        if os.path.exists(filepath):
            model = joblib.load(filepath)
            logger.info(f"Loaded model: {filename}")
            return model
        logger.warning(f"Model not found: {filepath}")
        return None
    
    def _load_features(self, filename: str) -> List[str]:
        """Load feature columns from JSON"""
        filepath = os.path.join(self.models_dir, filename)
        if os.path.exists(filepath):
            with open(filepath, 'r') as f:
                features = json.load(f)
            logger.info(f"Loaded {len(features)} features from {filename}")
            return features
        logger.warning(f"Features file not found: {filepath}")
        return []
    
    def _load_metadata(self) -> Dict:
        """Load model metadata"""
        filepath = os.path.join(self.models_dir, 'model_metadata_dual.json')
        if os.path.exists(filepath):
            with open(filepath, 'r') as f:
                return json.load(f)
        return {}
    
    def predict_single(self, features: Dict, model_type: str = 'both') -> Dict:
        """
        Make prediction for a single disk
        
        Args:
            features: Dictionary of disk features
            model_type: 'ml', 'rule', or 'both'
            
        Returns:
            Prediction results
        """
        import time
        
        result = {
            'timestamp': datetime.now().isoformat(),
            'input_features': features
        }
        
        df = pd.DataFrame([features])
        
        if model_type in ['ml', 'both'] and self.ml_model is not None:
            start = time.time()
            available = [f for f in self.ml_features if f in df.columns]
            X = df[available].fillna(0)
            pred = self.ml_model.predict(X)[0]
            prob = self.ml_model.predict_proba(X)[0] if hasattr(self.ml_model, 'predict_proba') else None
            latency = time.time() - start
            
            result['ml'] = {
                'is_dark': int(pred),
                'probability': float(prob[1]) if prob is not None else None,
                'latency_ms': latency * 1000
            }
            
            INFERENCE_REQUESTS.labels(algorithm='INFERENCE', model_type='ml').inc()
            INFERENCE_LATENCY.labels(algorithm='INFERENCE', model_type='ml').observe(latency)
        
        if model_type in ['rule', 'both'] and self.rule_model is not None:
            start = time.time()
            available = [f for f in self.rule_features if f in df.columns]
            X = df[available].fillna(0)
            pred = self.rule_model.predict(X)[0]
            prob = self.rule_model.predict_proba(X)[0] if hasattr(self.rule_model, 'predict_proba') else None
            latency = time.time() - start
            
            result['rule'] = {
                'is_dark': int(pred),
                'probability': float(prob[1]) if prob is not None else None,
                'latency_ms': latency * 1000
            }
            
            INFERENCE_REQUESTS.labels(algorithm='INFERENCE', model_type='rule').inc()
            INFERENCE_LATENCY.labels(algorithm='INFERENCE', model_type='rule').observe(latency)
        
        # Add agreement analysis if both models used
        if 'ml' in result and 'rule' in result:
            result['agreement'] = result['ml']['is_dark'] == result['rule']['is_dark']
            result['recommendation'] = 'DARK' if (result['ml']['is_dark'] or result['rule']['is_dark']) else 'ACTIVE'
        
        return result
    
    def predict_batch(self, df: pd.DataFrame, model_type: str = 'both') -> Dict:
        """
        Make predictions for a batch of disks
        
        Args:
            df: DataFrame with disk features
            model_type: 'ml', 'rule', or 'both'
            
        Returns:
            Batch prediction results
        """
        import time
        
        result = {
            'timestamp': datetime.now().isoformat(),
            'total_disks': len(df),
            'model_type': model_type
        }
        
        predictions = pd.DataFrame(index=df.index)
        
        if model_type in ['ml', 'both'] and self.ml_model is not None:
            start = time.time()
            available = [f for f in self.ml_features if f in df.columns]
            X = df[available].fillna(0)
            preds = self.ml_model.predict(X)
            latency = time.time() - start
            
            predictions['ml_is_dark'] = preds
            
            result['ml'] = {
                'dark_count': int(sum(preds)),
                'active_count': len(preds) - int(sum(preds)),
                'dark_percentage': float(sum(preds) / len(preds) * 100),
                'latency_ms': latency * 1000,
                'accuracy': self.metadata.get('mlbased', {}).get('test_accuracy', 0)
            }
            
            INFERENCE_REQUESTS.labels(algorithm='BATCH', model_type='ml').inc(len(df))
            INFERENCE_LATENCY.labels(algorithm='BATCH', model_type='ml').observe(latency)
        
        if model_type in ['rule', 'both'] and self.rule_model is not None:
            start = time.time()
            available = [f for f in self.rule_features if f in df.columns]
            X = df[available].fillna(0)
            preds = self.rule_model.predict(X)
            latency = time.time() - start
            
            predictions['rule_is_dark'] = preds
            
            result['rule'] = {
                'dark_count': int(sum(preds)),
                'active_count': len(preds) - int(sum(preds)),
                'dark_percentage': float(sum(preds) / len(preds) * 100),
                'latency_ms': latency * 1000,
                'accuracy': self.metadata.get('rulebased', {}).get('test_accuracy', 0)
            }
            
            INFERENCE_REQUESTS.labels(algorithm='BATCH', model_type='rule').inc(len(df))
            INFERENCE_LATENCY.labels(algorithm='BATCH', model_type='rule').observe(latency)
        
        # Agreement analysis
        if 'ml_is_dark' in predictions.columns and 'rule_is_dark' in predictions.columns:
            agreement = (predictions['ml_is_dark'] == predictions['rule_is_dark']).sum()
            result['agreement'] = {
                'count': int(agreement),
                'percentage': float(agreement / len(df) * 100),
                'ml_only_dark': int(((predictions['ml_is_dark'] == 1) & (predictions['rule_is_dark'] == 0)).sum()),
                'rule_only_dark': int(((predictions['ml_is_dark'] == 0) & (predictions['rule_is_dark'] == 1)).sum()),
                'both_dark': int(((predictions['ml_is_dark'] == 1) & (predictions['rule_is_dark'] == 1)).sum()),
                'both_active': int(((predictions['ml_is_dark'] == 0) & (predictions['rule_is_dark'] == 0)).sum())
            }
        
        result['predictions'] = predictions.to_dict('records')
        
        return result
    
    def compare_models(self, df: pd.DataFrame) -> Dict:
        """
        Compare performance of both models
        
        Args:
            df: DataFrame with disk features and ground truth
            
        Returns:
            Comparison metrics
        """
        results = self.predict_batch(df, model_type='both')
        
        comparison = {
            'timestamp': datetime.now().isoformat(),
            'total_disks': len(df),
            'ml': results.get('ml', {}),
            'rule': results.get('rule', {}),
            'agreement': results.get('agreement', {}),
            'recommendation': 'ML-based' if results.get('ml', {}).get('accuracy', 0) > 0.95 else 'Rule-based'
        }
        
        return comparison


# Singleton instance
_inference_service = None

def get_inference_service() -> DualModelInference:
    """Get or create the inference service singleton"""
    global _inference_service
    if _inference_service is None:
        _inference_service = DualModelInference(
            models_dir=os.environ.get('MODELS_DIR', '/app/models')
        )
    return _inference_service
