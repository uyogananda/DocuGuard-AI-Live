"""Unit tests for Agent 3.1 CrossDocumentVerificationAgent."""

import pytest
from backend.app.agents.cross_document_agent import CrossDocumentVerificationAgent


def test_matching_identity_set():
    """Verify consistent documents yield no flags and a clean 0.0 sub-score."""
    agent = CrossDocumentVerificationAgent()
    doc_1 = {
        "document_id": "doc_id_card",
        "key_value_fields": {
            "applicant_name": "Ungarala Yogananda",
            "id_number": "AADHAAR 1234 5678",
            "date": "15-08-2026",
        },
    }
    doc_2 = {
        "document_id": "doc_salary_slip",
        "key_value_fields": {
            "applicant_name": "ungarala yogananda",
            "id_number": "12345678",
            "date": "15/08/2026",
        },
    }

    finding = agent.generate_finding([doc_1, doc_2])
    assert finding["flag"] is False
    assert finding["sub_score"] == 0.0
    assert len(finding["evidence_json"]["mismatched_fields"]) == 0
    assert finding["evidence_json"]["similarity_scores"]["applicant_name"] == 1.0


def test_deliberate_identity_mismatch():
    """Verify mismatched applicant names across documents triggers a flag and penalty score."""
    agent = CrossDocumentVerificationAgent()
    doc_1 = {
        "document_id": "doc_id_card",
        "key_value_fields": {
            "applicant_name": "Ungarala Yogananda",
            "id_number": "ID-9999",
        },
    }
    doc_2 = {
        "document_id": "doc_invoice",
        "key_value_fields": {
            "applicant_name": "Robert Carlos",
            "id_number": "ID-9999",
        },
    }

    finding = agent.generate_finding([doc_1, doc_2])
    assert finding["flag"] is True
    assert finding["sub_score"] >= 0.5
    mismatches = finding["evidence_json"]["mismatched_fields"]
    assert len(mismatches) == 1
    assert mismatches[0]["field"] == "applicant_name"
    assert "Discrepancy in applicant_name" in mismatches[0]["reason"]


def test_single_document_case():
    """Verify single document case gracefully passes without error."""
    agent = CrossDocumentVerificationAgent()
    doc = {
        "document_id": "doc_only",
        "key_value_fields": {"applicant_name": "Alice"},
    }
    finding = agent.generate_finding([doc])
    assert finding["flag"] is False
    assert finding["sub_score"] == 0.0
