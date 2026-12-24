"""Unit tests for Agent 3.2 ArithmeticAuditAgent."""

import pytest
from backend.app.agents.arithmetic_agent import ArithmeticAuditAgent


def test_correct_arithmetic_totals():
    """Verify that a document with mathematically sound totals yields no flags."""
    agent = ArithmeticAuditAgent()
    doc = {
        "key_value_fields": {
            "subtotal": 1000.0,
            "tax": 100.0,
            "stated_total": 1100.0,
        },
        "tables": [],
    }

    finding = agent.generate_finding(doc)
    assert finding["flag"] is False
    assert finding["sub_score"] == 0.0
    assert len(finding["evidence_json"]["discrepancies"]) == 0


def test_injected_arithmetic_error():
    """Verify an injected total mismatch is detected and flagged with exact discrepancy value."""
    agent = ArithmeticAuditAgent()
    doc = {
        "key_value_fields": {
            "subtotal": 1000.0,
            "tax": 100.0,
            "stated_total": 1500.0,  # Deliberate 400.0 manipulation
        },
        "tables": [],
    }

    finding = agent.generate_finding(doc)
    assert finding["flag"] is True
    assert finding["sub_score"] >= 0.70
    discrepancies = finding["evidence_json"]["discrepancies"]
    assert len(discrepancies) == 1
    assert discrepancies[0]["difference"] == 400.0
    assert discrepancies[0]["expected"] == 1100.0
    assert discrepancies[0]["stated"] == 1500.0


def test_table_line_items_sum():
    """Verify sum of items extracted from table cells matches stated total."""
    agent = ArithmeticAuditAgent()
    doc = {
        "key_value_fields": {
            "stated_total": 350.0,
        },
        "tables": [
            {
                "rows": [
                    ["Consulting", "100.0"],
                    ["Design", "150.0"],
                    ["Hosting", "100.0"],
                ]
            }
        ],
    }

    finding = agent.generate_finding(doc)
    assert finding["flag"] is False
    assert finding["sub_score"] == 0.0


def test_non_financial_doc():
    """Verify non-financial documents without stated totals pass cleanly."""
    agent = ArithmeticAuditAgent()
    doc = {
        "key_value_fields": {"applicant_name": "John Doe"},
        "tables": [],
    }
    finding = agent.generate_finding(doc)
    assert finding["flag"] is False
    assert finding["sub_score"] == 0.0
