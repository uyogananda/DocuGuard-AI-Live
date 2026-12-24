"""Module 3.2: Arithmetic Audit Agent.

Recomputes mathematical equations, line-item totals, tax additions, and balances
from financial documents, flagging numerical distortions beyond a 1% tolerance.
"""

from typing import Any, Dict, List, Optional, Tuple
from backend.app.core.config import settings
from backend.app.core.logging import logger


class ArithmeticAuditAgent:
    """Agent 3.2: Validates mathematical integrity in financial documents."""

    def __init__(self, tolerance: float = settings.ARITHMETIC_TOLERANCE):
        self.tolerance = tolerance

    def extract_line_items(self, structured_doc: Dict[str, Any]) -> Tuple[List[float], Optional[float], Optional[float], Optional[float]]:
        """Extracts individual line item amounts, subtotal, tax, and stated total.
        
        Returns:
            line_items: List of float values for individual line items
            subtotal: Optional float subtotal
            tax: Optional float tax amount
            stated_total: Optional float stated total
        """
        fields = structured_doc.get("key_value_fields", {})
        subtotal = fields.get("subtotal")
        tax = fields.get("tax", 0.0)
        stated_total = fields.get("stated_total")

        # Extract items from tabular structures if present
        line_items: List[float] = []
        tables = structured_doc.get("tables", [])
        for table in tables:
            rows = table.get("rows", [])
            for row in rows:
                for cell in row:
                    # Parse currency/numeric cells
                    try:
                        clean_cell = str(cell).replace("$", "").replace(",", "").strip()
                        val = float(clean_cell)
                        if val > 0 and val != stated_total:
                            line_items.append(val)
                    except ValueError:
                        continue

        # If subtotal is known and line_items empty, use subtotal
        if not line_items and subtotal is not None and isinstance(subtotal, (int, float)):
            line_items.append(float(subtotal))

        return line_items, (float(subtotal) if subtotal is not None else None), (float(tax) if tax is not None else 0.0), (float(stated_total) if stated_total is not None else None)

    def recompute_total(self, line_items: List[float], tax: float = 0.0) -> float:
        """Recalculates the expected total as the sum of line items plus tax."""
        return round(sum(line_items) + tax, 2)

    def compare_values(self, expected: float, stated: float) -> Dict[str, Any]:
        """Compares calculated expected total with stated total within configured tolerance."""
        difference = abs(expected - stated)
        # Relative error tolerance
        threshold = self.tolerance * max(abs(expected), 1.0)
        is_mismatch = difference > threshold

        return {
            "mismatch": is_mismatch,
            "expected": round(expected, 2),
            "stated": round(stated, 2),
            "difference": round(difference, 2),
            "relative_error": round(difference / max(expected, 1.0), 4),
            "tolerance_allowed": round(threshold, 2),
        }

    def generate_finding(self, structured_doc: Dict[str, Any]) -> Dict[str, Any]:
        """Executes arithmetic consistency check and produces the AgentFinding record."""
        logger.info("Running Arithmetic Audit Agent.")
        line_items, subtotal, tax, stated_total = self.extract_line_items(structured_doc)

        discrepancies: List[Dict[str, Any]] = []
        expected_vs_stated: List[Dict[str, Any]] = []

        if stated_total is None:
            # Document does not contain financial totals (e.g., ID card)
            return {
                "agent_name": "arithmetic_audit",
                "sub_score": 0.0,
                "confidence": 1.0,
                "flag": False,
                "evidence_json": {
                    "discrepancies": [],
                    "expected_vs_stated": [],
                    "note": "No financial totals present in document; arithmetic check passed.",
                },
            }

        # Case A: If both subtotal and tax are present
        if subtotal is not None:
            expected_from_subtotal = subtotal + tax
            cmp_res = self.compare_values(expected_from_subtotal, stated_total)
            expected_vs_stated.append({
                "check": "Subtotal + Tax vs Stated Total",
                **cmp_res,
            })
            if cmp_res["mismatch"]:
                discrepancies.append({
                    "type": "subtotal_tax_mismatch",
                    "reason": f"Expected total ({expected_from_subtotal:.2f}) does not match stated total ({stated_total:.2f}). Discrepancy: {cmp_res['difference']:.2f}",
                    **cmp_res,
                })

        # Case B: If explicit line items list was found and distinct from single subtotal
        if len(line_items) > 1:
            expected_from_items = self.recompute_total(line_items, tax=tax)
            cmp_items = self.compare_values(expected_from_items, stated_total)
            expected_vs_stated.append({
                "check": "Sum of Line Items vs Stated Total",
                **cmp_items,
            })
            if cmp_items["mismatch"]:
                discrepancies.append({
                    "type": "line_items_mismatch",
                    "reason": f"Sum of {len(line_items)} items ({expected_from_items:.2f}) does not match stated total ({stated_total:.2f}).",
                    **cmp_items,
                })

        flag = len(discrepancies) > 0

        if not flag:
            sub_score = 0.0
        else:
            # Scale sub-score: high discrepancy leads to 0.8 - 1.0 risk signal
            max_rel_error = max(d["relative_error"] for d in discrepancies)
            sub_score = round(min(1.0, 0.7 + (max_rel_error * 0.3)), 3)

        return {
            "agent_name": "arithmetic_audit",
            "sub_score": sub_score,
            "confidence": 1.0,
            "flag": flag,
            "evidence_json": {
                "discrepancies": discrepancies,
                "expected_vs_stated": expected_vs_stated,
                "line_items_analyzed": len(line_items),
            },
        }
