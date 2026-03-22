"""
FastAPI Application for Dark Data Inference Service
Provides REST API for ML and Rule-based predictions
"""

import os
import json
import logging
from typing import Dict, List, Optional
from datetime import datetime

import pandas as pd
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

from batch_predictor import BatchPredictor
from dual_model_inference import DualModelInference, get_inference_service

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title="Dark Data Inference Service",
    description="ML and Rule-based inference for dark data detection",
    version="2.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Pydantic models
class DiskFeatures(BaseModel):
    """Input features for a single disk"""
    disk_id: Optional[str] = None
    capacity_gb: float = Field(..., description="Disk capacity in GB")
    utilization_pct: Optional[float] = Field(None, description="Utilization percentage")
    wasted_capacity_gb: Optional[float] = None
    avg_read_iops: Optional[float] = 0
    std_read_iops: Optional[float] = 0
    max_read_iops: Optional[float] = 0
    avg_write_iops: Optional[float] = 0
    std_write_iops: Optional[float] = 0
    max_write_iops: Optional[float] = 0
    total_iops: Optional[float] = 0
    avg_read_bw_kbps: Optional[float] = 0
    avg_write_bw_kbps: Optional[float] = 0
    total_bandwidth_kbps: Optional[float] = 0
    zero_activity_pct: Optional[float] = 0
    activity_variance: Optional[float] = 0
    disk_type: Optional[int] = 1
    vm_cpu: Optional[int] = 1
    vm_memory_gb: Optional[int] = 1
    product_type: Optional[int] = 1
    user_type: Optional[int] = 0
    iops_per_gb: Optional[float] = 0
    max_disk_usage_mb: Optional[float] = 0
    min_disk_usage_mb: Optional[float] = 0


class BatchPredictionRequest(BaseModel):
    """Request for batch prediction"""
    use_detected: bool = True
    model_type: str = "both"


class PredictionResponse(BaseModel):
    """Response from prediction endpoint"""
    timestamp: str
    is_dark: int
    probability: Optional[float] = None
    model_type: str


# Global instances
predictor: Optional[BatchPredictor] = None
inference_service: Optional[DualModelInference] = None


@app.on_event("startup")
async def startup_event():
    """Initialize services on startup"""
    global predictor, inference_service
    
    models_dir = os.environ.get('MODELS_DIR', '/app/models')
    data_dir = os.environ.get('DATA_DIR', '/app/data')
    output_dir = os.environ.get('OUTPUT_DIR', '/app/output')
    
    try:
        predictor = BatchPredictor(
            models_dir=models_dir,
            data_dir=data_dir,
            output_dir=output_dir
        )
        inference_service = get_inference_service()
        logger.info("Services initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize services: {e}")


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "service": "Dark Data Inference Service",
        "version": "2.0.0",
        "endpoints": {
            "health": "/health",
            "predict_single": "/predict",
            "predict_batch": "/predict/batch",
            "compare": "/compare",
            "metrics": "/metrics"
        }
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "models": {
            "ml_loaded": inference_service.ml_model is not None if inference_service else False,
            "rule_loaded": inference_service.rule_model is not None if inference_service else False
        }
    }


@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint"""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/predict")
async def predict_single(features: DiskFeatures, model_type: str = "both"):
    """
    Predict if a single disk is dark data
    
    Args:
        features: Disk features
        model_type: 'ml', 'rule', or 'both'
    """
    if inference_service is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    try:
        feature_dict = features.dict(exclude_none=True)
        result = inference_service.predict_single(feature_dict, model_type)
        return result
    except Exception as e:
        logger.error(f"Prediction failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/predict/batch")
async def predict_batch(request: BatchPredictionRequest, background_tasks: BackgroundTasks):
    """
    Run batch prediction on stored dataset
    
    Args:
        request: Batch prediction configuration
    """
    if predictor is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    try:
        results = predictor.run_batch_prediction(use_detected=request.use_detected)
        return results
    except Exception as e:
        logger.error(f"Batch prediction failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/dark-volumes")
async def get_dark_volumes(model_type: str = "ml", limit: int = 100):
    """
    Get detected dark volumes
    
    Args:
        model_type: 'ml' or 'rule'
        limit: Maximum number of volumes to return
    """
    if predictor is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    try:
        df = predictor.get_dark_volumes(model_type=model_type)
        records = df.head(limit).to_dict('records')
        return {
            "total": len(df),
            "returned": len(records),
            "model_type": model_type,
            "volumes": records
        }
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Dark volumes not found. Run batch prediction first.")
    except Exception as e:
        logger.error(f"Failed to get dark volumes: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/compare")
async def compare_models():
    """
    Compare ML and Rule-based model performance
    """
    if predictor is None or inference_service is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    try:
        df = predictor.load_data(use_detected=False)
        comparison = inference_service.compare_models(df)
        return comparison
    except Exception as e:
        logger.error(f"Comparison failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/model-info")
async def model_info():
    """Get information about loaded models"""
    if inference_service is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    return {
        "ml": {
            "loaded": inference_service.ml_model is not None,
            "features": inference_service.ml_features,
            "metadata": inference_service.metadata.get('mlbased', {})
        },
        "rule": {
            "loaded": inference_service.rule_model is not None,
            "features": inference_service.rule_features,
            "metadata": inference_service.metadata.get('rulebased', {})
        }
    }


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get('PORT', 8080))
    uvicorn.run(app, host="0.0.0.0", port=port)
