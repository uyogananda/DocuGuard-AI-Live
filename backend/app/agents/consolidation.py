"""Module 3.4: Multi-Agent Findings Consolidator.

Aggregates structured evidence from the Cross-Document, Arithmetic Audit, and Visual
Forensic agents into a single case-level finding record, supporting ablation mode
where individual agents may be disabled.
"""

from typing import Any, Dict, List, Optional
from backend.app.core.logging import logger
from backend.app.db.store import as_store


class AgentFindingsConsolidator:
    """Module 3.4: Merges and persists findings across all active agents."""

    EXPECTED_AGENTS = ["visual_forensics", "arithmetic_audit", "cross_document"]

    def consolidate(
        self,
        findings: List[Dict[str, Any]],
        case_id: str,
        db: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Merges agent findings into a unified record and optionally persists to Store D3.
        
        Gracefully handles missing agents (e.g. in ablation study mode).
        """
        logger.info(f"Consolidating findings for case {case_id} across {len(findings)} agent reports.")

        findings_by_agent: Dict[str, Dict[str, Any]] = {}
        flags_raised: List[str] = []
        store = as_store(db)

        for f in findings:
            name = f.get("agent_name", "unknown")
            findings_by_agent[name] = f
            if f.get("flag", False):
                flags_raised.append(name)

            # Persist to database Store D3 if store/session provided
            if store is not None:
                store.save_agent_finding(
                    case_id=case_id,
                    agent_name=name,
                    evidence_json=f.get("evidence_json", {}),
                    sub_score=float(f.get("sub_score", 0.0)),
                    confidence=float(f.get("confidence", 1.0)),
                )

        active_agents = list(findings_by_agent.keys())
        skipped_or_disabled = [a for a in self.EXPECTED_AGENTS if a not in active_agents]

        return {
            "case_id": case_id,
            "findings": list(findings_by_agent.values()),
            "active_agents": active_agents,
            "disabled_or_skipped_agents": skipped_or_disabled,
            "flags_raised": flags_raised,
            "total_active": len(active_agents),
            "is_ablation_mode": len(skipped_or_disabled) > 0,
        }
