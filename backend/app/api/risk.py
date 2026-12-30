"""
Risk Analysis & Regulatory Simulation API Endpoints
Exposes advanced risk detection and SAR defensibility analysis
"""
import json
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session
from typing import Dict, Any
from .. import models
from ..db.session import get_db
from ..schemas import Id
from ..services.risk_analysis_service import analyze_transaction_risk
from ..services.regulatory_simulation_service import simulate_regulatory_review
from ..services.cross_case_intelligence_service import generate_intelligence_report
from ..core.deps import get_current_user, require_role, visible_cases, visible_sars

router = APIRouter(tags=["Risk Analysis"])


@router.get("/analyze/{case_id}")
def analyze_case_risk(
    case_id: Id,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Check the case's customer against the rules and the model
    """
    # Verify case exists
    case = visible_cases(db, current_user).filter(models.Case.id == case_id).first()
    if not case:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Case {case_id} not found"
        )
    
    if not case.customer_id:
        raise HTTPException(status_code=400, detail="Link a customer to this case to analyse its transactions")

    risk_profile = analyze_transaction_risk(db, case_id)
    return {
        "success": True,
        "case_id": case_id,
        "case_ref": case.case_ref,
        "risk_profile": risk_profile
    }


@router.post("/sar/{sar_id}/simulate")
def simulate_sar(
    sar_id: Id,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Coverage review of a report before filing
    Returns defensibility score, gaps, recommendations
    """
    # Verify SAR exists
    sar = visible_sars(db, current_user).filter(models.SARReport.id == sar_id).first()
    if not sar:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"SAR {sar_id} not found"
        )
    
    simulation_results = simulate_regulatory_review(db, sar_id)
    
    return {
        "success": True,
        "sar_id": sar_id,
        "sar_ref": sar.sar_ref,
        "simulation": simulation_results
    }


@router.get("/sar/{sar_id}/readiness")
def check_filing_readiness(
    sar_id: Id,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Quick check: Is this SAR ready to file?
    """
    sar = visible_sars(db, current_user).filter(models.SARReport.id == sar_id).first()
    if not sar:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"SAR {sar_id} not found"
        )
    
    simulation = simulate_regulatory_review(db, sar_id)
    
    ready = simulation["regulatory_readiness"] in ["READY_TO_FILE", "MINOR_REVISIONS_NEEDED"]
    
    return {
        "sar_id": sar_id,
        "sar_ref": sar.sar_ref,
        "ready_to_file": ready,
        "defensibility_score": simulation["overall_defensibility_score"],
        "grade": simulation["grade"],
        "readiness_status": simulation["regulatory_readiness"],
        "critical_gaps": [g for g in simulation["gaps"] if g["severity"] == "CRITICAL"],
        "quick_actions": simulation["recommendations"][:3]  # Top 3
    }


@router.get("/intelligence/cross-case")
def get_cross_case_intelligence(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role("auditor"))
) -> Dict[str, Any]:
    """
    Patterns across reports, repeat customers and shared counterparties. Admins and auditors only
    """
    intelligence = generate_intelligence_report(db)
    return {
        "success": True,
        "intelligence": intelligence
    }


@router.get("/dashboard/risk-summary")
def get_risk_dashboard_summary(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Risk summary for dashboard visualization
    """
    details = [json.loads(d or "{}") for d, in db.query(models.TypologyDetection.details).join(models.SARReport).filter(models.SARReport.decision != "replaced")]
    severity = Counter(d.get("severity", "MEDIUM") for d in details)
    kinds = (db.query(models.TypologyDetection.detection_type, func.count()).join(models.SARReport)
             .filter(models.SARReport.decision != "replaced").group_by(models.TypologyDetection.detection_type))
    scores = [s for s, in db.query(models.CQIScore.overall_score).join(models.SARReport).filter(models.SARReport.decision != "replaced")
              .order_by(models.SARReport.created_at.desc()).limit(10)]
    return {
        "typology_distribution": dict(kinds.all()),
        "severity_breakdown": {k: severity[k] for k in ("HIGH", "MEDIUM")},
        "total_detections": len(details),
        "average_cqi_score": round(sum(scores) / len(scores) * 100, 1) if scores else 0,
    }
