"""
Batch Predictor for Dark Data Detection
Runs both ML-based and Rule-based models on the dataset
"""

import os
import json
import logging
import time
from typing import Dict, List, Tuple, Optional
from datetime import datetime

import pandas as pd
import numpy as np
import joblib
from prometheus_client import Counter, Gauge, Histogram, start_http_server

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Prometheus metrics
PREDICTIONS_TOTAL = Counter('predictions_total', 'Total predictions made', ['model_type'])
DARK_VOLUMES_DETECTED = Gauge('dark_data_detected_total', 'Number of dark volumes detected', ['algorithm', 'model_type'])
PREDICTION_LATENCY = Histogram('prediction_latency_seconds', 'Prediction latency', ['model_type'])
MODEL_ACCURACY = Gauge('model_accuracy', 'Model accuracy score', ['model_type'])
STORAGE_WASTED_GB = Gauge('storage_wasted_total_gb', 'Total wasted storage in GB', ['model_type'])


class BatchPredictor:
    """Batch predictor for running ML and Rule-based models"""
    
    def __init__(self, 
                 models_dir: str = '/app/models',
                 data_dir: str = '/app/data',
                 output_dir: str = '/app/output'):
        self.models_dir = models_dir
        self.data_dir = data_dir
        self.output_dir = output_dir
        
        # Model paths
        self.ml_model_path = os.path.join(models_dir, 'model_mlbased.joblib')
        self.rule_model_path = os.path.join(models_dir, 'model_rulebased.joblib')
        
        # Feature column paths
        self.ml_features_path = os.path.join(models_dir, 'feature_columns_mlbased.json')
        self.rule_features_path = os.path.join(models_dir, 'feature_columns_rulebased.json')
        
        # Metadata path
        self.metadata_path = os.path.join(models_dir, 'model_metadata_dual.json')
        
        # Data paths
        self.training_data_path = os.path.join(data_dir, 'training_features.csv')
        self.detected_dark_path = os.path.join(data_dir, 'detected_dark_volumes.csv')
        
        # Load models and features
        self.ml_model = None
        self.rule_model = None
        self.ml_features = None
        self.rule_features = None
        self.metadata = None
        
        self._load_models()
        self._load_metadata()
    
    def _load_models(self):
        """Load trained models and feature columns"""
        try:
            # Load ML-based model
            if os.path.exists(self.ml_model_path):
                self.ml_model = joblib.load(self.ml_model_path)
                logger.info(f"Loaded ML-based model from {self.ml_model_path}")
            else:
                logger.warning(f"ML model not found at {self.ml_model_path}")
            
            # Load Rule-based model
            if os.path.exists(self.rule_model_path):
                self.rule_model = joblib.load(self.rule_model_path)
                logger.info(f"Loaded Rule-based model from {self.rule_model_path}")
            else:
                logger.warning(f"Rule model not found at {self.rule_model_path}")
            
            # Load ML features
            if os.path.exists(self.ml_features_path):
                with open(self.ml_features_path, 'r') as f:
                    self.ml_features = json.load(f)
                logger.info(f"Loaded {len(self.ml_features)} ML features")
            
            # Load Rule features
            if os.path.exists(self.rule_features_path):
                with open(self.rule_features_path, 'r') as f:
                    self.rule_features = json.load(f)
                logger.info(f"Loaded {len(self.rule_features)} Rule features")
                
        except Exception as e:
            logger.error(f"Error loading models: {e}")
            raise
    
    def _load_metadata(self):
        """Load model metadata"""
        try:
            if os.path.exists(self.metadata_path):
                with open(self.metadata_path, 'r') as f:
                    self.metadata = json.load(f)
                logger.info("Loaded model metadata")
                
                # Update Prometheus metrics with model accuracy
                if 'mlbased' in self.metadata:
                    MODEL_ACCURACY.labels(model_type='ml').set(
                        self.metadata['mlbased'].get('test_accuracy', 0)
                    )
                if 'rulebased' in self.metadata:
                    MODEL_ACCURACY.labels(model_type='rule').set(
                        self.metadata['rulebased'].get('test_accuracy', 0)
                    )
        except Exception as e:
            logger.error(f"Error loading metadata: {e}")
    
    def load_data(self, use_detected: bool = True) -> pd.DataFrame:
        """
        Load dataset for prediction
        
        Args:
            use_detected: If True, use pre-detected dark volumes (faster)
                         If False, load full training features dataset
        """
        try:
            if use_detected and os.path.exists(self.detected_dark_path):
                df = pd.read_csv(self.detected_dark_path)
                logger.info(f"Loaded {len(df)} pre-detected dark volumes")
            else:
                df = pd.read_csv(self.training_data_path)
                logger.info(f"Loaded {len(df)} disks from training features")
            
            return df
            
        except Exception as e:
            logger.error(f"Error loading data: {e}")
            raise
    
    def predict_ml(self, df: pd.DataFrame) -> Tuple[np.ndarray, float]:
        """
        Run ML-based prediction
        
        Returns:
            Tuple of (predictions array, execution time in seconds)
        """
        if self.ml_model is None:
            raise ValueError("ML model not loaded")
        
        start_time = time.time()
        
        # Prepare features
        available_features = [f for f in self.ml_features if f in df.columns]
        if len(available_features) < len(self.ml_features):
            missing = set(self.ml_features) - set(available_features)
            logger.warning(f"Missing features for ML model: {missing}")
        
        X = df[available_features].copy()
        
        # Handle missing values
        X = X.fillna(0)
        
        # Make predictions
        predictions = self.ml_model.predict(X)
        
        execution_time = time.time() - start_time
        
        # Update metrics
        PREDICTIONS_TOTAL.labels(model_type='ml').inc(len(predictions))
        PREDICTION_LATENCY.labels(model_type='ml').observe(execution_time)
        
        logger.info(f"ML predictions complete: {sum(predictions)} dark volumes in {execution_time:.3f}s")
        
        return predictions, execution_time
    
    def predict_rule(self, df: pd.DataFrame) -> Tuple[np.ndarray, float]:
        """
        Run Rule-based prediction
        
        Returns:
            Tuple of (predictions array, execution time in seconds)
        """
        if self.rule_model is None:
            raise ValueError("Rule model not loaded")
        
        start_time = time.time()
        
        # Prepare features
        available_features = [f for f in self.rule_features if f in df.columns]
        if len(available_features) < len(self.rule_features):
            missing = set(self.rule_features) - set(available_features)
            logger.warning(f"Missing features for Rule model: {missing}")
        
        X = df[available_features].copy()
        
        # Handle missing values
        X = X.fillna(0)
        
        # Make predictions
        predictions = self.rule_model.predict(X)
        
        execution_time = time.time() - start_time
        
        # Update metrics
        PREDICTIONS_TOTAL.labels(model_type='rule').inc(len(predictions))
        PREDICTION_LATENCY.labels(model_type='rule').observe(execution_time)
        
        logger.info(f"Rule predictions complete: {sum(predictions)} dark volumes in {execution_time:.3f}s")
        
        return predictions, execution_time
    
    def run_batch_prediction(self, use_detected: bool = True) -> Dict:
        """
        Run batch prediction with both models
        
        Args:
            use_detected: Whether to use pre-detected dark volumes
            
        Returns:
            Dictionary with prediction results and statistics
        """
        logger.info("Starting batch prediction...")
        
        # Load data
        df = self.load_data(use_detected=use_detected)
        
        results = {
            'timestamp': datetime.now().isoformat(),
            'total_disks': len(df),
            'use_detected': use_detected,
            'ml_results': None,
            'rule_results': None
        }
        
        # Run ML prediction if available
        if self.ml_model is not None:
            try:
                ml_preds, ml_time = self.predict_ml(df)
                ml_dark_count = int(sum(ml_preds))
                
                # Calculate wasted storage
                dark_mask = ml_preds == 1
                if 'wasted_capacity_gb' in df.columns:
                    ml_wasted = df.loc[dark_mask, 'wasted_capacity_gb'].sum()
                elif 'capacity_gb' in df.columns:
                    ml_wasted = df.loc[dark_mask, 'capacity_gb'].sum() * 0.9  # Assume 90% wasted
                else:
                    ml_wasted = 0
                
                results['ml_results'] = {
                    'dark_count': ml_dark_count,
                    'active_count': len(df) - ml_dark_count,
                    'execution_time': ml_time,
                    'wasted_storage_gb': float(ml_wasted),
                    'accuracy': self.metadata.get('mlbased', {}).get('test_accuracy', 0) if self.metadata else 0
                }
                
                # Update Prometheus metrics
                DARK_VOLUMES_DETECTED.labels(algorithm='ML', model_type='ml').set(ml_dark_count)
                STORAGE_WASTED_GB.labels(model_type='ml').set(ml_wasted)
                
                # Save predictions
                df_ml = df.copy()
                df_ml['is_dark_ml'] = ml_preds
                output_path = os.path.join(self.output_dir, 'predictions_ml.csv')
                os.makedirs(self.output_dir, exist_ok=True)
                df_ml.to_csv(output_path, index=False)
                logger.info(f"Saved ML predictions to {output_path}")
                
                # Save dark volumes only
                dark_df_ml = df_ml[df_ml['is_dark_ml'] == 1]
                dark_output_path = os.path.join(self.output_dir, 'dark_volumes_ml.csv')
                dark_df_ml.to_csv(dark_output_path, index=False)
                logger.info(f"Saved {len(dark_df_ml)} ML dark volumes to {dark_output_path}")
                
            except Exception as e:
                logger.error(f"ML prediction failed: {e}")
                results['ml_results'] = {'error': str(e)}
        
        # Run Rule prediction if available
        if self.rule_model is not None:
            try:
                rule_preds, rule_time = self.predict_rule(df)
                rule_dark_count = int(sum(rule_preds))
                
                # Calculate wasted storage
                dark_mask = rule_preds == 1
                if 'wasted_capacity_gb' in df.columns:
                    rule_wasted = df.loc[dark_mask, 'wasted_capacity_gb'].sum()
                elif 'capacity_gb' in df.columns:
                    rule_wasted = df.loc[dark_mask, 'capacity_gb'].sum() * 0.9
                else:
                    rule_wasted = 0
                
                results['rule_results'] = {
                    'dark_count': rule_dark_count,
                    'active_count': len(df) - rule_dark_count,
                    'execution_time': rule_time,
                    'wasted_storage_gb': float(rule_wasted),
                    'accuracy': self.metadata.get('rulebased', {}).get('test_accuracy', 0) if self.metadata else 0
                }
                
                # Update Prometheus metrics
                DARK_VOLUMES_DETECTED.labels(algorithm='RULE', model_type='rule').set(rule_dark_count)
                STORAGE_WASTED_GB.labels(model_type='rule').set(rule_wasted)
                
                # Save predictions
                df_rule = df.copy()
                df_rule['is_dark_rule'] = rule_preds
                output_path = os.path.join(self.output_dir, 'predictions_rule.csv')
                df_rule.to_csv(output_path, index=False)
                logger.info(f"Saved Rule predictions to {output_path}")
                
                # Save dark volumes only
                dark_df_rule = df_rule[df_rule['is_dark_rule'] == 1]
                dark_output_path = os.path.join(self.output_dir, 'dark_volumes_rule.csv')
                dark_df_rule.to_csv(dark_output_path, index=False)
                logger.info(f"Saved {len(dark_df_rule)} Rule dark volumes to {dark_output_path}")
                
            except Exception as e:
                logger.error(f"Rule prediction failed: {e}")
                results['rule_results'] = {'error': str(e)}
        
        # Save combined results
        results_path = os.path.join(self.output_dir, 'batch_prediction_results.json')
        with open(results_path, 'w') as f:
            json.dump(results, f, indent=2)
        logger.info(f"Saved batch prediction results to {results_path}")
        
        return results
    
    def get_dark_volumes(self, model_type: str = 'ml') -> pd.DataFrame:
        """
        Load dark volumes from saved predictions
        
        Args:
            model_type: 'ml' or 'rule'
            
        Returns:
            DataFrame with dark volumes
        """
        filename = f'dark_volumes_{model_type}.csv'
        filepath = os.path.join(self.output_dir, filename)
        
        if os.path.exists(filepath):
            return pd.read_csv(filepath)
        else:
            # Fall back to detected dark volumes
            if os.path.exists(self.detected_dark_path):
                return pd.read_csv(self.detected_dark_path)
            else:
                raise FileNotFoundError(f"No dark volumes file found at {filepath}")


def main():
    """Main entry point for batch prediction"""
    # Start Prometheus metrics server
    metrics_port = int(os.environ.get('METRICS_PORT', 8000))
    start_http_server(metrics_port)
    logger.info(f"Prometheus metrics available at :{metrics_port}/metrics")
    
    # Initialize predictor
    predictor = BatchPredictor(
        models_dir=os.environ.get('MODELS_DIR', '/app/models'),
        data_dir=os.environ.get('DATA_DIR', '/app/data'),
        output_dir=os.environ.get('OUTPUT_DIR', '/app/output')
    )
    
    # Run batch prediction
    use_detected = os.environ.get('USE_DETECTED', 'true').lower() == 'true'
    results = predictor.run_batch_prediction(use_detected=use_detected)
    
    print(json.dumps(results, indent=2))
    
    return results


if __name__ == '__main__':
    main()
