"""Module 6.0: Human-in-the-Loop (HITL) Review Manager.

Manages reviewer queueing for Medium- and High-risk flagged cases and records
authoritative human triage decisions (APPROVE, REJECT, ESCALATE) into Store D4
and immutable audit log Store D5 (MongoDB or SQLite).
"""

from datetime import datetime, timezone
from typing import Any, Dict, List
from backend.app.core.logging import logger
from backend.app.db.store import as_store


class ReviewManager:
    """Module 6.0: Human-in-the-loop review operations manager."""

    VALID_DECISIONS = {"APPROVE", "REJECT", "ESCALATE"}

    def queue_for_review(self, case_id: str, risk_tier: str, db: Any) -> bool:
        """Queues case for human review if risk tier is MEDIUM or HIGH."""
        if risk_tier not in ["MEDIUM", "HIGH"]:
            logger.info(f"Case {case_id} classified as {risk_tier}; eligible for routine processing, skipping queue.")
            return False

        store = as_store(db)
        case = store.get_case(case_id) if store else None
        if case:
            store.update_case_status(case_id, "FLAGGED_REVIEW")
            logger.info(f"Case {case_id} queued for human review with status FLAGGED_REVIEW.")
            return True
        return False

    def get_pending_reviews(self, db: Any) -> List[Dict[str, Any]]:
        """Retrieves all cases currently awaiting human review with their reports."""
        store = as_store(db)
        return store.get_pending_reviews() if store else []

    def submit_decision(
        self,
        case_id: str,
        reviewer_id: str,
        decision: str,
        remarks: str,
        db: Any,
    ) -> Dict[str, Any]:
        """Submits human review decision, updates case status, and records audit log."""
        clean_dec = decision.strip().upper()
        if clean_dec not in self.VALID_DECISIONS:
            raise ValueError(f"Invalid decision '{decision}'. Must be one of {self.VALID_DECISIONS}.")

        if not remarks or len(remarks.strip()) < 3:
            raise ValueError("Reviewer remarks are mandatory for compliance auditability.")

        store = as_store(db)
        case = store.get_case(case_id) if store else None
        if not case:
            raise ValueError(f"Case with ID {case_id} does not exist.")

        reviewer = store.get_user_by_id(reviewer_id)
        if not reviewer:
            raise ValueError(f"Reviewer with ID {reviewer_id} does not exist.")

        # 1. Update Case Status
        store.update_case_status(case_id, f"RESOLVED_{clean_dec}")

        # 2. Record ReviewDecision
        dec_record = store.create_review_decision(
            case_id=case_id,
            reviewer_id=reviewer_id,
            decision=clean_dec,
            remarks=remarks.strip(),
        )

        # 3. Record Store D5 AuditLog
        store.create_audit_log(
            case_id=case_id,
            event_type="HUMAN_REVIEW_DECISION",
            event_detail={
                "decision": clean_dec,
                "reviewer_id": reviewer_id,
                "reviewer_name": reviewer.name,
                "reviewer_role": reviewer.role,
                "remarks": remarks.strip(),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

        logger.info(f"Reviewer {reviewer.name} recorded decision '{clean_dec}' for case {case_id}.")
        return {
            "decision_id": dec_record.decision_id,
            "case_id": case_id,
            "reviewer_id": reviewer_id,
            "reviewer_name": reviewer.name,
            "decision": clean_dec,
            "remarks": remarks.strip(),
            "decided_at": dec_record.decided_at.isoformat() if dec_record.decided_at else None,
        }
