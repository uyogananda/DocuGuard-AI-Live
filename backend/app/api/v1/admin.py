"""Administration endpoints: Configuration management, evaluation runs, and ablation studies."""

from typing import Any, Dict
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from backend.app.api.deps import require_roles
from backend.app.core.config import settings
from backend.app.db.session import get_db
from backend.app.models.entities import User
from backend.app.modules.evaluation_service import EvaluationService
from backend.app.schemas.schemas import (
    AblationRunRequest,
    SystemConfigResponse,
    UpdateConfigRequest,
)

router = APIRouter(prefix="/admin", tags=["Administration & Evaluation"])
eval_service = EvaluationService()

# In-memory store for evaluation run metrics
evaluation_runs_store: Dict[str, Any] = {}


@router.get("/config", response_model=SystemConfigResponse)
def get_system_config(
    current_user: User = Depends(require_roles(["Administrator", "Compliance Officer"])),
):
    """Retrieves current operational risk thresholds, weights, and tolerances."""
    return SystemConfigResponse(
        weights={
            "visual_forensics": settings.WEIGHT_FORENSIC,
            "arithmetic_audit": settings.WEIGHT_ARITHMETIC,
            "cross_document": settings.WEIGHT_CROSS_DOC,
        },
        thresholds={
            "threshold_low": settings.THRESHOLD_LOW,
            "threshold_high": settings.THRESHOLD_HIGH,
        },
        arithmetic_tolerance=settings.ARITHMETIC_TOLERANCE,
        cross_doc_threshold=settings.CROSS_DOC_SIMILARITY_THRESHOLD,
    )


@router.put("/config", response_model=SystemConfigResponse)
def update_system_config(
    config_update: UpdateConfigRequest,
    current_user: User = Depends(require_roles(["Administrator"])),
):
    """Updates operational risk weights and classification thresholds."""
    if config_update.threshold_low is not None:
        settings.THRESHOLD_LOW = config_update.threshold_low
    if config_update.threshold_high is not None:
        settings.THRESHOLD_HIGH = config_update.threshold_high
    if config_update.arithmetic_tolerance is not None:
        settings.ARITHMETIC_TOLERANCE = config_update.arithmetic_tolerance
    if config_update.weights:
        if "visual_forensics" in config_update.weights:
            settings.WEIGHT_FORENSIC = config_update.weights["visual_forensics"]
        if "arithmetic_audit" in config_update.weights:
            settings.WEIGHT_ARITHMETIC = config_update.weights["arithmetic_audit"]
        if "cross_document" in config_update.weights:
            settings.WEIGHT_CROSS_DOC = config_update.weights["cross_document"]

    return get_system_config(current_user=current_user)


@router.post("/evaluate", status_code=status.HTTP_200_OK)
def trigger_evaluation(
    current_user: User = Depends(require_roles(["Administrator", "Compliance Officer"])),
):
    """Triggers batch benchmark evaluation over the synthetic verification testbed."""
    # Synthetic benchmark testbed
    sample_dataset = [
        {"is_tampered": 0, "findings": [{"agent_name": "visual_forensics", "sub_score": 0.05}, {"agent_name": "arithmetic_audit", "sub_score": 0.0}]},
        {"is_tampered": 0, "findings": [{"agent_name": "visual_forensics", "sub_score": 0.10}, {"agent_name": "arithmetic_audit", "sub_score": 0.0}]},
        {"is_tampered": 1, "findings": [{"agent_name": "visual_forensics", "sub_score": 0.85}, {"agent_name": "arithmetic_audit", "sub_score": 0.0}]},
        {"is_tampered": 1, "findings": [{"agent_name": "visual_forensics", "sub_score": 0.10}, {"agent_name": "arithmetic_audit", "sub_score": 0.95}]},
    ]

    res = eval_service.run_batch_evaluation(sample_dataset, disabled_agents=[], run_name="admin_batch_eval")
    evaluation_runs_store[res["run_id"]] = res
    return res


@router.post("/ablation", status_code=status.HTTP_200_OK)
def trigger_ablation(
    req: AblationRunRequest,
    current_user: User = Depends(require_roles(["Administrator"])),
):
    """Triggers an ablation study run with specified agents disabled."""
    sample_dataset = [
        {"is_tampered": 0, "findings": [{"agent_name": "visual_forensics", "sub_score": 0.05}, {"agent_name": "arithmetic_audit", "sub_score": 0.0}]},
        {"is_tampered": 1, "findings": [{"agent_name": "visual_forensics", "sub_score": 0.85}, {"agent_name": "arithmetic_audit", "sub_score": 0.0}]},
        {"is_tampered": 1, "findings": [{"agent_name": "visual_forensics", "sub_score": 0.10}, {"agent_name": "arithmetic_audit", "sub_score": 0.95}]},
    ]

    res = eval_service.run_batch_evaluation(
        dataset=sample_dataset,
        disabled_agents=req.disabled_agents,
        run_name=f"ablation_without_{'_'.join(req.disabled_agents) or 'none'}",
    )
    evaluation_runs_store[res["run_id"]] = res
    return res


@router.get("/metrics/{run_id}")
def get_evaluation_metrics(
    run_id: str,
    current_user: User = Depends(require_roles(["Administrator", "Compliance Officer"])),
):
    """Retrieves precision, recall, and confusion matrix for an evaluation run."""
    if run_id not in evaluation_runs_store:
        raise HTTPException(status_code=404, detail="Evaluation run not found.")
    return evaluation_runs_store[run_id]
