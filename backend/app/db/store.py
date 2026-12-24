"""Unified Data Store supporting MongoDB (Collections + GridFS) and SQLAlchemy SQLite fallback."""

from __future__ import annotations

import hashlib
import mimetypes
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import certifi
import gridfs
from bson import ObjectId
from pymongo import ASCENDING, DESCENDING, MongoClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.core.security import get_password_hash
from backend.app.models.entities import (
    AgentFinding,
    AuditLog,
    Case,
    Document,
    ExtractionResult,
    ReviewDecision,
    RiskReport,
    User,
)

DEFAULT_USERS = [
    {"role": "Applicant", "name": "Applicant Alice", "password": "applicant_pass"},
    {"role": "Reviewer", "name": "Reviewer Bob", "password": "reviewer_pass"},
    {"role": "Administrator", "name": "Admin Charlie", "password": "admin_pass"},
    {"role": "Compliance Officer", "name": "Officer Dana", "password": "compliance_pass"},
    {"role": "Researcher", "name": "Dr. Evelyn Wright", "password": "researcher_pass"},
]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _uuid4() -> str:
    return str(uuid.uuid4())


def _guess_content_type(filename: str, fallback: str = "application/octet-stream") -> str:
    guessed, _ = mimetypes.guess_type(filename)
    return guessed or fallback


class RecordProxy:
    """Lightweight object view over a MongoDB dict compatible with SQLAlchemy attribute access."""

    def __init__(self, data: Dict[str, Any]):
        cleaned = {k: v for k, v in data.items() if k != "_id"}
        self._data = cleaned
        for k, v in cleaned.items():
            setattr(self, k, v)

    def to_dict(self) -> Dict[str, Any]:
        return dict(self._data)


class BaseDataStore(ABC):
    """Persistence contract implemented identically by MongoDataStore and SqlAlchemyDataStore."""

    backend_name: str = "unknown"

    @abstractmethod
    def init_and_seed(self) -> None:
        ...

    # Users
    @abstractmethod
    def get_user_by_id(self, user_id: str) -> Optional[Any]:
        ...

    @abstractmethod
    def get_user_by_name(self, name: str) -> Optional[Any]:
        ...

    @abstractmethod
    def get_user_by_role(self, role: str) -> Optional[Any]:
        ...

    # Cases
    @abstractmethod
    def create_case(self, applicant_ref: str, status: str = "SUBMITTED") -> Any:
        ...

    @abstractmethod
    def get_case(self, case_id: str) -> Optional[Any]:
        ...

    @abstractmethod
    def list_cases(self) -> List[Dict[str, Any]]:
        ...

    @abstractmethod
    def update_case_status(self, case_id: str, status: str) -> None:
        ...

    @abstractmethod
    def clear_case_processing_artifacts(self, case_id: str) -> None:
        ...

    # Documents & Binary File Storage (GridFS in MongoDB mode)
    @abstractmethod
    def save_document(
        self,
        case_id: str,
        doc_type: str,
        filename: str,
        content_bytes: bytes,
        content_type: Optional[str] = None,
        local_path: Optional[Path] = None,
    ) -> Any:
        ...

    @abstractmethod
    def get_case_documents(self, case_id: str) -> List[Any]:
        ...

    @abstractmethod
    def get_document(self, case_id: str, document_id: str) -> Optional[Any]:
        ...

    @abstractmethod
    def read_document_bytes(self, doc: Any) -> Optional[Tuple[bytes, str, str]]:
        ...

    @abstractmethod
    def ensure_local_file(self, doc: Any) -> str:
        ...

    # Generated visual artifacts (overlays / ELA heatmaps)
    def save_artifact(
        self,
        artifact_name: str,
        content_bytes: bytes,
        content_type: str = "image/png",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[str]:
        return None

    def read_artifact(self, artifact_name: str) -> Optional[Tuple[bytes, str]]:
        return None

    # Extractions (Store D2)
    @abstractmethod
    def save_extraction_result(
        self,
        document_id: str,
        case_id: str,
        ocr_text: str,
        layout_json: Dict[str, Any],
        ocr_confidence: float,
    ) -> Any:
        ...

    # Agent Findings (Store D3)
    @abstractmethod
    def save_agent_finding(
        self,
        case_id: str,
        agent_name: str,
        evidence_json: Dict[str, Any],
        sub_score: float,
        confidence: float,
    ) -> Any:
        ...

    @abstractmethod
    def get_case_findings(self, case_id: str) -> List[Any]:
        ...

    # Risk Reports (Store D4)
    @abstractmethod
    def save_risk_report(
        self,
        case_id: str,
        composite_score: float,
        risk_tier: str,
        reasoning_text: str,
    ) -> Any:
        ...

    @abstractmethod
    def get_latest_risk_report(self, case_id: str) -> Optional[Any]:
        ...

    @abstractmethod
    def count_case_reports(self, case_id: str) -> int:
        ...

    @abstractmethod
    def list_compliance_reports(self, risk_tier: Optional[str] = None, limit: int = 50) -> List[Any]:
        ...

    # Reviews & Compliance Ledger (Store D5)
    @abstractmethod
    def get_pending_reviews(self) -> List[Dict[str, Any]]:
        ...

    @abstractmethod
    def create_review_decision(self, case_id: str, reviewer_id: str, decision: str, remarks: str) -> Any:
        ...

    @abstractmethod
    def create_audit_log(self, case_id: Optional[str], event_type: str, event_detail: Dict[str, Any]) -> Any:
        ...

    @abstractmethod
    def list_audit_logs(self, limit: int = 100) -> List[Any]:
        ...


class MongoDataStore(BaseDataStore):
    """MongoDB + GridFS primary persistence implementation."""

    backend_name = "mongodb"

    def __init__(
        self,
        client: Optional[MongoClient] = None,
        uri: Optional[str] = None,
        db_name: Optional[str] = None,
        bucket_name: Optional[str] = None,
    ):
        self.uri = uri or settings.MONGODB_URI
        self.db_name = db_name or settings.MONGODB_DB_NAME
        self.bucket_name = bucket_name or settings.MONGODB_GRIDFS_BUCKET

        if client is not None:
            self.client = client
        else:
            kwargs: Dict[str, Any] = {
                "serverSelectionTimeoutMS": 5000,
                "tz_aware": True,
            }
            low_uri = (self.uri or "").lower()
            if low_uri.startswith("mongodb+srv://") or "tls=true" in low_uri or "ssl=true" in low_uri:
                kwargs["tlsCAFile"] = certifi.where()
            self.client = MongoClient(self.uri, **kwargs)

        self.db = self.client[self.db_name]
        self.fs = gridfs.GridFS(self.db, collection=self.bucket_name)

        self.users = self.db["users"]
        self.cases = self.db["cases"]
        self.documents = self.db["documents"]
        self.extraction_results = self.db["extraction_results"]
        self.agent_findings = self.db["agent_findings"]
        self.risk_reports = self.db["risk_reports"]
        self.review_decisions = self.db["review_decisions"]
        self.audit_logs = self.db["audit_logs"]

    def ping(self) -> bool:
        self.client.admin.command("ping")
        return True

    def init_and_seed(self) -> None:
        self.ping()
        # Indexes
        self.users.create_index([("user_id", ASCENDING)], unique=True)
        self.users.create_index([("name", ASCENDING)], unique=True)
        self.cases.create_index([("case_id", ASCENDING)], unique=True)
        self.cases.create_index([("created_at", DESCENDING)])
        self.documents.create_index([("document_id", ASCENDING)], unique=True)
        self.documents.create_index([("case_id", ASCENDING)])
        self.extraction_results.create_index([("extraction_id", ASCENDING)], unique=True)
        self.extraction_results.create_index([("document_id", ASCENDING)])
        self.extraction_results.create_index([("case_id", ASCENDING)])
        self.agent_findings.create_index([("finding_id", ASCENDING)], unique=True)
        self.agent_findings.create_index([("case_id", ASCENDING)])
        self.risk_reports.create_index([("report_id", ASCENDING)], unique=True)
        self.risk_reports.create_index([("case_id", ASCENDING), ("generated_at", DESCENDING)])
        self.review_decisions.create_index([("decision_id", ASCENDING)], unique=True)
        self.review_decisions.create_index([("case_id", ASCENDING)])
        self.audit_logs.create_index([("log_id", ASCENDING)], unique=True)
        self.audit_logs.create_index([("event_timestamp", DESCENDING)])

        for u in DEFAULT_USERS:
            if not self.users.find_one({"name": u["name"]}):
                self.users.insert_one({
                    "user_id": _uuid4(),
                    "role": u["role"],
                    "name": u["name"],
                    "password_hash": get_password_hash(u["password"]),
                    "created_at": _utc_now(),
                })
        logger.info(f"MongoDB store initialized (db='{self.db_name}', GridFS='{self.bucket_name}').")

    def _wrap(self, doc: Optional[Dict[str, Any]]) -> Optional[RecordProxy]:
        return RecordProxy(doc) if doc is not None else None

    # Users
    def get_user_by_id(self, user_id: str) -> Optional[RecordProxy]:
        return self._wrap(self.users.find_one({"user_id": user_id}))

    def get_user_by_name(self, name: str) -> Optional[RecordProxy]:
        return self._wrap(self.users.find_one({"name": name}))

    def get_user_by_role(self, role: str) -> Optional[RecordProxy]:
        return self._wrap(self.users.find_one({"role": role}))

    # Cases
    def create_case(self, applicant_ref: str, status: str = "SUBMITTED") -> RecordProxy:
        payload = {
            "case_id": _uuid4(),
            "applicant_ref": applicant_ref,
            "status": status,
            "created_at": _utc_now(),
        }
        self.cases.insert_one(dict(payload))
        return RecordProxy(payload)

    def get_case(self, case_id: str) -> Optional[RecordProxy]:
        return self._wrap(self.cases.find_one({"case_id": case_id}))

    def list_cases(self) -> List[Dict[str, Any]]:
        counts_cursor = self.documents.aggregate([{"$group": {"_id": "$case_id", "count": {"$sum": 1}}}])
        counts = {row["_id"]: row["count"] for row in counts_cursor}
        rows = list(self.cases.find().sort("created_at", DESCENDING))
        return [
            {
                "case_id": r["case_id"],
                "applicant_ref": r["applicant_ref"],
                "status": r["status"],
                "created_at": r["created_at"],
                "document_count": counts.get(r["case_id"], 0),
            }
            for r in rows
        ]

    def update_case_status(self, case_id: str, status: str) -> None:
        self.cases.update_one({"case_id": case_id}, {"$set": {"status": status}})

    def clear_case_processing_artifacts(self, case_id: str) -> None:
        self.extraction_results.delete_many({"case_id": case_id})
        self.agent_findings.delete_many({"case_id": case_id})
        self.risk_reports.delete_many({"case_id": case_id})

    # Documents & GridFS
    def save_document(
        self,
        case_id: str,
        doc_type: str,
        filename: str,
        content_bytes: bytes,
        content_type: Optional[str] = None,
        local_path: Optional[Path] = None,
    ) -> RecordProxy:
        document_id = _uuid4()
        now = _utc_now()
        sha256_hex = hashlib.sha256(content_bytes).hexdigest()
        resolved_ct = content_type or _guess_content_type(filename)

        # Write local cache path for CV/OCR engines
        if local_path is None:
            case_dir = settings.UPLOAD_DIR / case_id
            case_dir.mkdir(parents=True, exist_ok=True)
            local_path = case_dir / f"{uuid.uuid4().hex[:8]}_{filename}"
        else:
            local_path.parent.mkdir(parents=True, exist_ok=True)

        local_path.write_bytes(content_bytes)

        # Save raw file bytes in MongoDB GridFS
        gridfs_obj_id = self.fs.put(
            content_bytes,
            filename=filename,
            metadata={
                "kind": "uploaded_document",
                "content_type": resolved_ct,
                "case_id": case_id,
                "document_id": document_id,
                "doc_type": doc_type.lower(),
                "sha256": sha256_hex,
                "uploaded_at": now.isoformat(),
            },
        )
        gridfs_id = str(gridfs_obj_id)

        doc_payload = {
            "document_id": document_id,
            "case_id": case_id,
            "doc_type": doc_type.lower(),
            "file_path": str(local_path),
            "filename": filename,
            "content_type": resolved_ct,
            "file_size": len(content_bytes),
            "sha256": sha256_hex,
            "storage_backend": "mongodb_gridfs",
            "gridfs_id": gridfs_id,
            "uploaded_at": now,
        }
        self.documents.insert_one(dict(doc_payload))
        logger.info(f"Saved uploaded document '{filename}' ({len(content_bytes)} bytes) to MongoDB GridFS id={gridfs_id}.")
        return RecordProxy(doc_payload)

    def get_case_documents(self, case_id: str) -> List[RecordProxy]:
        rows = list(self.documents.find({"case_id": case_id}).sort("uploaded_at", ASCENDING))
        return [RecordProxy(r) for r in rows]

    def get_document(self, case_id: str, document_id: str) -> Optional[RecordProxy]:
        return self._wrap(self.documents.find_one({"case_id": case_id, "document_id": document_id}))

    def read_document_bytes(self, doc: Any) -> Optional[Tuple[bytes, str, str]]:
        gridfs_id = getattr(doc, "gridfs_id", None)
        filename = getattr(doc, "filename", None) or Path(getattr(doc, "file_path", "document")).name
        content_type = getattr(doc, "content_type", None) or _guess_content_type(filename)

        if gridfs_id and ObjectId.is_valid(gridfs_id):
            try:
                grid_out = self.fs.get(ObjectId(gridfs_id))
                data = grid_out.read()
                meta = getattr(grid_out, "metadata", None) or {}
                fname = getattr(grid_out, "filename", None) or filename
                ctype = meta.get("content_type") or content_type
                return data, fname, ctype
            except Exception as e:
                logger.warning(f"GridFS read failed for id={gridfs_id}: {e}")

        fp = Path(getattr(doc, "file_path", ""))
        if fp.exists():
            return fp.read_bytes(), filename, content_type
        return None

    def ensure_local_file(self, doc: Any) -> str:
        fp = Path(getattr(doc, "file_path", ""))
        if fp.exists():
            return str(fp)

        loaded = self.read_document_bytes(doc)
        if not loaded:
            raise FileNotFoundError(f"Document {getattr(doc, 'document_id', '')} not found in GridFS or local disk.")

        raw_bytes, fname, _ = loaded
        cache_dir = settings.UPLOAD_DIR / str(getattr(doc, "case_id"))
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_path = fp if fp.name else (cache_dir / f"{getattr(doc, 'document_id')}_{fname}")
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_bytes(raw_bytes)
        return str(cache_path)

    def save_artifact(
        self,
        artifact_name: str,
        content_bytes: bytes,
        content_type: str = "image/png",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[str]:
        meta = dict(metadata or {})
        meta["kind"] = "forensic_artifact"
        meta["content_type"] = content_type
        for existing in list(self.fs.find({"filename": artifact_name, "metadata.kind": "forensic_artifact"})):
            self.fs.delete(existing._id)
        fid = self.fs.put(content_bytes, filename=artifact_name, metadata=meta)
        return str(fid)

    def read_artifact(self, artifact_name: str) -> Optional[Tuple[bytes, str]]:
        cursor = self.fs.find({"filename": artifact_name, "metadata.kind": "forensic_artifact"}).sort("uploadDate", DESCENDING).limit(1)
        items = list(cursor)
        if not items:
            return None
        grid_out = items[0]
        meta = getattr(grid_out, "metadata", None) or {}
        return grid_out.read(), meta.get("content_type") or "image/png"

    # Store D2
    def save_extraction_result(
        self,
        document_id: str,
        case_id: str,
        ocr_text: str,
        layout_json: Dict[str, Any],
        ocr_confidence: float,
    ) -> RecordProxy:
        payload = {
            "extraction_id": _uuid4(),
            "document_id": document_id,
            "case_id": case_id,
            "ocr_text": ocr_text,
            "layout_json": layout_json,
            "ocr_confidence": float(ocr_confidence),
        }
        self.extraction_results.insert_one(dict(payload))
        return RecordProxy(payload)

    # Store D3
    def save_agent_finding(
        self,
        case_id: str,
        agent_name: str,
        evidence_json: Dict[str, Any],
        sub_score: float,
        confidence: float,
    ) -> RecordProxy:
        payload = {
            "finding_id": _uuid4(),
            "case_id": case_id,
            "agent_name": agent_name,
            "evidence_json": evidence_json,
            "sub_score": float(sub_score),
            "confidence": float(confidence),
        }
        self.agent_findings.insert_one(dict(payload))
        return RecordProxy(payload)

    def get_case_findings(self, case_id: str) -> List[RecordProxy]:
        return [RecordProxy(r) for r in self.agent_findings.find({"case_id": case_id})]

    # Store D4
    def save_risk_report(
        self,
        case_id: str,
        composite_score: float,
        risk_tier: str,
        reasoning_text: str,
    ) -> RecordProxy:
        payload = {
            "report_id": _uuid4(),
            "case_id": case_id,
            "composite_score": float(composite_score),
            "risk_tier": risk_tier,
            "reasoning_text": reasoning_text,
            "generated_at": _utc_now(),
        }
        self.risk_reports.insert_one(dict(payload))
        return RecordProxy(payload)

    def get_latest_risk_report(self, case_id: str) -> Optional[RecordProxy]:
        row = self.risk_reports.find_one({"case_id": case_id}, sort=[("generated_at", DESCENDING)])
        return self._wrap(row)

    def count_case_reports(self, case_id: str) -> int:
        return self.risk_reports.count_documents({"case_id": case_id})

    def list_compliance_reports(self, risk_tier: Optional[str] = None, limit: int = 50) -> List[RecordProxy]:
        q: Dict[str, Any] = {}
        if risk_tier:
            q["risk_tier"] = risk_tier.upper()
        rows = list(self.risk_reports.find(q).sort("generated_at", DESCENDING).limit(limit))
        return [RecordProxy(r) for r in rows]

    # Store D5
    def get_pending_reviews(self) -> List[Dict[str, Any]]:
        cases = list(self.cases.find({"status": "FLAGGED_REVIEW"}).sort("created_at", DESCENDING))
        results: List[Dict[str, Any]] = []
        for c in cases:
            latest = self.risk_reports.find_one({"case_id": c["case_id"]}, sort=[("generated_at", DESCENDING)])
            created_at = c.get("created_at")
            results.append({
                "case_id": c["case_id"],
                "applicant_ref": c["applicant_ref"],
                "status": c["status"],
                "created_at": created_at.isoformat() if isinstance(created_at, datetime) else created_at,
                "risk_tier": latest["risk_tier"] if latest else "UNKNOWN",
                "composite_score": latest["composite_score"] if latest else 0.0,
                "reasoning_text": latest["reasoning_text"] if latest else "",
            })
        return results

    def create_review_decision(self, case_id: str, reviewer_id: str, decision: str, remarks: str) -> RecordProxy:
        payload = {
            "decision_id": _uuid4(),
            "case_id": case_id,
            "reviewer_id": reviewer_id,
            "decision": decision,
            "remarks": remarks,
            "decided_at": _utc_now(),
        }
        self.review_decisions.insert_one(dict(payload))
        return RecordProxy(payload)

    def create_audit_log(self, case_id: Optional[str], event_type: str, event_detail: Dict[str, Any]) -> RecordProxy:
        payload = {
            "log_id": _uuid4(),
            "case_id": case_id,
            "event_type": event_type,
            "event_detail": event_detail,
            "event_timestamp": _utc_now(),
        }
        self.audit_logs.insert_one(dict(payload))
        return RecordProxy(payload)

    def list_audit_logs(self, limit: int = 100) -> List[RecordProxy]:
        rows = list(self.audit_logs.find().sort("event_timestamp", DESCENDING).limit(limit))
        return [RecordProxy(r) for r in rows]


class SqlAlchemyDataStore(BaseDataStore):
    """SQLAlchemy local fallback implementation keeping existing Session unit tests 100% intact."""

    backend_name = "sqlite_fallback"

    def __init__(self, db: Session):
        self.db = db

    def init_and_seed(self) -> None:
        from backend.app.db.session import Base, engine
        bind = self.db.get_bind() or engine
        Base.metadata.create_all(bind=bind)

        # Upgrade pre-existing SQLite documents tables that lack MongoDB metadata columns
        if str(bind.url).startswith("sqlite"):
            cols = {row[1] for row in self.db.execute(text("PRAGMA table_info(documents)")).fetchall()}
            migrations = {
                "filename": "VARCHAR(255)",
                "content_type": "VARCHAR(100)",
                "file_size": "INTEGER",
                "sha256": "VARCHAR(64)",
                "storage_backend": "VARCHAR(50) DEFAULT 'local_disk'",
                "gridfs_id": "VARCHAR(64)",
            }
            for col_name, col_type in migrations.items():
                if col_name not in cols:
                    self.db.execute(text(f"ALTER TABLE documents ADD COLUMN {col_name} {col_type}"))
            self.db.commit()

        for u in DEFAULT_USERS:
            if not self.db.query(User).filter(User.name == u["name"]).first():
                self.db.add(User(
                    role=u["role"],
                    name=u["name"],
                    password_hash=get_password_hash(u["password"]),
                ))
        self.db.commit()

    def get_user_by_id(self, user_id: str) -> Optional[User]:
        return self.db.query(User).filter(User.user_id == user_id).first()

    def get_user_by_name(self, name: str) -> Optional[User]:
        return self.db.query(User).filter(User.name == name).first()

    def get_user_by_role(self, role: str) -> Optional[User]:
        return self.db.query(User).filter(User.role == role).first()

    def create_case(self, applicant_ref: str, status: str = "SUBMITTED") -> Case:
        new_case = Case(applicant_ref=applicant_ref, status=status)
        self.db.add(new_case)
        self.db.commit()
        self.db.refresh(new_case)
        return new_case

    def get_case(self, case_id: str) -> Optional[Case]:
        return self.db.query(Case).filter(Case.case_id == case_id).first()

    def list_cases(self) -> List[Dict[str, Any]]:
        cases = self.db.query(Case).order_by(Case.created_at.desc()).all()
        return [
            {
                "case_id": c.case_id,
                "applicant_ref": c.applicant_ref,
                "status": c.status,
                "created_at": c.created_at,
                "document_count": len(c.documents),
            }
            for c in cases
        ]

    def update_case_status(self, case_id: str, status: str) -> None:
        case = self.get_case(case_id)
        if case:
            case.status = status
            self.db.commit()

    def clear_case_processing_artifacts(self, case_id: str) -> None:
        docs = self.get_case_documents(case_id)
        for d in docs:
            self.db.query(ExtractionResult).filter(ExtractionResult.document_id == d.document_id).delete()
        self.db.query(AgentFinding).filter(AgentFinding.case_id == case_id).delete()
        self.db.query(RiskReport).filter(RiskReport.case_id == case_id).delete()
        self.db.commit()

    def save_document(
        self,
        case_id: str,
        doc_type: str,
        filename: str,
        content_bytes: bytes,
        content_type: Optional[str] = None,
        local_path: Optional[Path] = None,
    ) -> Document:
        sha256_hex = hashlib.sha256(content_bytes).hexdigest()
        resolved_ct = content_type or _guess_content_type(filename)

        if local_path is None:
            case_dir = settings.UPLOAD_DIR / case_id
            case_dir.mkdir(parents=True, exist_ok=True)
            local_path = case_dir / filename
        else:
            local_path.parent.mkdir(parents=True, exist_ok=True)

        local_path.write_bytes(content_bytes)

        doc_record = Document(
            case_id=case_id,
            doc_type=doc_type.lower(),
            file_path=str(local_path),
            filename=filename,
            content_type=resolved_ct,
            file_size=len(content_bytes),
            sha256=sha256_hex,
            storage_backend="local_disk",
            gridfs_id=None,
        )
        self.db.add(doc_record)
        self.db.commit()
        self.db.refresh(doc_record)
        return doc_record

    def get_case_documents(self, case_id: str) -> List[Document]:
        return self.db.query(Document).filter(Document.case_id == case_id).order_by(Document.uploaded_at.asc()).all()

    def get_document(self, case_id: str, document_id: str) -> Optional[Document]:
        return self.db.query(Document).filter(Document.case_id == case_id, Document.document_id == document_id).first()

    def read_document_bytes(self, doc: Any) -> Optional[Tuple[bytes, str, str]]:
        fp = Path(doc.file_path)
        if not fp.exists():
            return None
        fname = getattr(doc, "filename", None) or fp.name
        ctype = getattr(doc, "content_type", None) or _guess_content_type(fname)
        return fp.read_bytes(), fname, ctype

    def ensure_local_file(self, doc: Any) -> str:
        return str(doc.file_path)

    def save_extraction_result(
        self,
        document_id: str,
        case_id: str,
        ocr_text: str,
        layout_json: Dict[str, Any],
        ocr_confidence: float,
    ) -> ExtractionResult:
        rec = ExtractionResult(
            document_id=document_id,
            ocr_text=ocr_text,
            layout_json=layout_json,
            ocr_confidence=ocr_confidence,
        )
        self.db.add(rec)
        self.db.commit()
        return rec

    def save_agent_finding(
        self,
        case_id: str,
        agent_name: str,
        evidence_json: Dict[str, Any],
        sub_score: float,
        confidence: float,
    ) -> AgentFinding:
        rec = AgentFinding(
            case_id=case_id,
            agent_name=agent_name,
            evidence_json=evidence_json,
            sub_score=sub_score,
            confidence=confidence,
        )
        self.db.add(rec)
        self.db.commit()
        return rec

    def get_case_findings(self, case_id: str) -> List[AgentFinding]:
        return self.db.query(AgentFinding).filter(AgentFinding.case_id == case_id).all()

    def save_risk_report(
        self,
        case_id: str,
        composite_score: float,
        risk_tier: str,
        reasoning_text: str,
    ) -> RiskReport:
        rec = RiskReport(
            case_id=case_id,
            composite_score=composite_score,
            risk_tier=risk_tier,
            reasoning_text=reasoning_text,
        )
        self.db.add(rec)
        self.db.commit()
        self.db.refresh(rec)
        return rec

    def get_latest_risk_report(self, case_id: str) -> Optional[RiskReport]:
        return (
            self.db.query(RiskReport)
            .filter(RiskReport.case_id == case_id)
            .order_by(RiskReport.generated_at.desc())
            .first()
        )

    def count_case_reports(self, case_id: str) -> int:
        return self.db.query(RiskReport).filter(RiskReport.case_id == case_id).count()

    def list_compliance_reports(self, risk_tier: Optional[str] = None, limit: int = 50) -> List[RiskReport]:
        query = self.db.query(RiskReport)
        if risk_tier:
            query = query.filter(RiskReport.risk_tier == risk_tier.upper())
        return query.order_by(RiskReport.generated_at.desc()).limit(limit).all()

    def get_pending_reviews(self) -> List[Dict[str, Any]]:
        cases = (
            self.db.query(Case)
            .filter(Case.status == "FLAGGED_REVIEW")
            .order_by(Case.created_at.desc())
            .all()
        )
        results = []
        for c in cases:
            latest_report = self.get_latest_risk_report(c.case_id)
            results.append({
                "case_id": c.case_id,
                "applicant_ref": c.applicant_ref,
                "status": c.status,
                "created_at": c.created_at.isoformat() if c.created_at else None,
                "risk_tier": latest_report.risk_tier if latest_report else "UNKNOWN",
                "composite_score": latest_report.composite_score if latest_report else 0.0,
                "reasoning_text": latest_report.reasoning_text if latest_report else "",
            })
        return results

    def create_review_decision(self, case_id: str, reviewer_id: str, decision: str, remarks: str) -> ReviewDecision:
        rec = ReviewDecision(
            case_id=case_id,
            reviewer_id=reviewer_id,
            decision=decision,
            remarks=remarks,
        )
        self.db.add(rec)
        self.db.commit()
        self.db.refresh(rec)
        return rec

    def create_audit_log(self, case_id: Optional[str], event_type: str, event_detail: Dict[str, Any]) -> AuditLog:
        entry = AuditLog(
            case_id=case_id,
            event_type=event_type,
            event_detail=event_detail,
        )
        self.db.add(entry)
        self.db.commit()
        self.db.refresh(entry)
        return entry

    def list_audit_logs(self, limit: int = 100) -> List[AuditLog]:
        return self.db.query(AuditLog).order_by(AuditLog.event_timestamp.desc()).limit(limit).all()


_mongo_store_singleton: Optional[MongoDataStore] = None


def set_mongo_store(store: Optional[MongoDataStore]) -> None:
    """Allows tests or custom runtime hooks to inject or clear the active MongoDataStore."""
    global _mongo_store_singleton
    _mongo_store_singleton = store


def get_mongo_store() -> Optional[MongoDataStore]:
    """Returns initialized MongoDataStore if MONGODB_URI is set or overridden."""
    global _mongo_store_singleton
    if _mongo_store_singleton is not None:
        return _mongo_store_singleton
    if settings.is_mongodb_configured:
        _mongo_store_singleton = MongoDataStore()
        return _mongo_store_singleton
    return None


def as_store(db: Any) -> Optional[BaseDataStore]:
    """Converts a FastAPI/unit-test db object (MongoDataStore, BaseDataStore, or SQLAlchemy Session) into BaseDataStore."""
    if db is None:
        return None
    if isinstance(db, BaseDataStore):
        return db
    return SqlAlchemyDataStore(db)
