"""Module 3.1: Cross-Document Verification Agent.

Extracts identity credentials (name, DOB, ID number, address) across all documents
belonging to a case and executes pairwise fuzzy and exact consistency checks.
"""

import re
from typing import Any, Dict, List, Tuple
from rapidfuzz import fuzz
from backend.app.core.config import settings
from backend.app.core.logging import logger


class CrossDocumentVerificationAgent:
    """Agent 3.1: Verifies identity and credential consistency across multi-document bundles."""

    def __init__(self, similarity_threshold: float = settings.CROSS_DOC_SIMILARITY_THRESHOLD):
        self.similarity_threshold = similarity_threshold

    def normalize_field(self, value: Any, field_type: str) -> str:
        """Standardizes casing, punctuation, and whitespace for comparative matching."""
        if value is None:
            return ""
        text = str(value).strip().lower()
        # Remove extra whitespace
        text = re.sub(r"\s+", " ", text)

        if field_type in ["id_number", "account_no"]:
            # Strip common prefixes like 'aadhaar', 'pan', 'id no' that OCR may have grouped with the value
            text = re.sub(r"^(?:aadhaar|pan|id|account|acc|no|num|number)\s*[:\-]?\s*", "", text)
            # Remove spaces, hyphens, underscores
            text = re.sub(r"[\s\-_]", "", text)
        elif field_type == "date":
            # Standardize date delimiters to hyphens
            text = re.sub(r"[\/\.]", "-", text)

        return text

    def extract_identity_fields(self, structured_docs: List[Dict[str, Any]]) -> Dict[str, List[Tuple[str, str]]]:
        """Collects identity fields mapped from all documents in the bundle.
        
        Returns a dict: {field_type: [(doc_identifier, normalized_value)]}
        """
        extracted_by_field: Dict[str, List[Tuple[str, str]]] = {
            "applicant_name": [],
            "id_number": [],
            "date": [],
        }

        for idx, doc in enumerate(structured_docs):
            doc_id = doc.get("document_id", f"doc_{idx+1}")
            fields = doc.get("key_value_fields", {})

            for field_type in extracted_by_field.keys():
                if field_type in fields and fields[field_type]:
                    norm_val = self.normalize_field(fields[field_type], field_type)
                    if norm_val:
                        extracted_by_field[field_type].append((doc_id, norm_val))

        return extracted_by_field

    def compare_fields(self, val_a: str, val_b: str, field_type: str) -> float:
        """Computes similarity score [0.0 - 1.0] between two values."""
        if not val_a or not val_b:
            return 0.0

        if field_type in ["id_number", "date"]:
            # Exact match or substring containment for identifier codes
            if val_a == val_b or val_a in val_b or val_b in val_a:
                return 1.0
            return 0.0

        # Fuzzy token sort matching for names and addresses
        ratio = fuzz.token_sort_ratio(val_a, val_b) / 100.0
        return round(float(ratio), 3)

    def find_mismatches(self, structured_docs: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, float]]:
        """Performs pairwise comparison across all documents and identifies discrepancies."""
        extracted = self.extract_identity_fields(structured_docs)
        mismatches: List[Dict[str, Any]] = []
        similarity_scores: Dict[str, float] = {}

        for field_type, instances in extracted.items():
            if len(instances) < 2:
                continue

            field_scores: List[float] = []
            for i in range(len(instances)):
                for j in range(i + 1, len(instances)):
                    doc_a, val_a = instances[i]
                    doc_b, val_b = instances[j]
                    score = self.compare_fields(val_a, val_b, field_type)
                    field_scores.append(score)

                    if score < self.similarity_threshold:
                        mismatches.append({
                            "field": field_type,
                            "doc_a": doc_a,
                            "val_a": val_a,
                            "doc_b": doc_b,
                            "val_b": val_b,
                            "similarity": score,
                            "reason": f"Discrepancy in {field_type} between {doc_a} ('{val_a}') and {doc_b} ('{val_b}').",
                        })

            if field_scores:
                similarity_scores[field_type] = round(sum(field_scores) / len(field_scores), 3)

        return mismatches, similarity_scores

    def generate_finding(self, structured_docs: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Produces the formal AgentFinding structured payload."""
        logger.info(f"Running Cross-Document Verification on {len(structured_docs)} documents.")

        if len(structured_docs) < 2:
            return {
                "agent_name": "cross_document",
                "sub_score": 0.0,
                "confidence": 1.0,
                "flag": False,
                "evidence_json": {
                    "mismatched_fields": [],
                    "similarity_scores": {},
                    "note": "Single document case; cross-document verification passed by default.",
                },
            }

        mismatches, similarity_scores = self.find_mismatches(structured_docs)
        flag = len(mismatches) > 0

        if not flag:
            sub_score = 0.0
        else:
            avg_sim = (
                sum(similarity_scores.values()) / len(similarity_scores)
                if similarity_scores
                else 0.0
            )
            sub_score = round(max(0.5, 1.0 - avg_sim), 3)

        return {
            "agent_name": "cross_document",
            "sub_score": sub_score,
            "confidence": 0.95,
            "flag": flag,
            "evidence_json": {
                "mismatched_fields": mismatches,
                "similarity_scores": similarity_scores,
                "total_comparisons": len(similarity_scores),
            },
        }
