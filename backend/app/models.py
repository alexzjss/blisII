from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, func, text, true
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Company(Base):
    __tablename__ = "companies"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(180))
    cnpj: Mapped[str] = mapped_column(String(32), unique=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(180))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))


class LawyerAssignment(Base):
    __tablename__ = "lawyer_assignments"
    lawyer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), primary_key=True)


class Supplier(Base):
    __tablename__ = "suppliers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(180), unique=True)
    cnpj: Mapped[str | None] = mapped_column(String(32))


class Contract(Base):
    __tablename__ = "contracts"
    __table_args__ = (UniqueConstraint("company_id", "code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id"))
    code: Mapped[str] = mapped_column(String(80))
    title: Mapped[str | None] = mapped_column(String(240))
    start_date: Mapped[object | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[object | None] = mapped_column(Date, nullable=True)
    stage: Mapped[str] = mapped_column(String(30), default="vigente")
    archived_at: Mapped[object | None] = mapped_column(DateTime(timezone=True))
    metadata_pending: Mapped[list | None] = mapped_column(JSON)
    date_overrides: Mapped[list | None] = mapped_column(JSON)
    previous_codes: Mapped[list | None] = mapped_column(JSON)


class DateOverride(Base):
    __tablename__ = "date_overrides"
    __table_args__ = (
        CheckConstraint("campo IN ('inicio_vigencia', 'termino_vigencia', 'data_limite_aviso')",
                        name="ck_date_overrides_campo"),
        Index("uq_date_overrides_active", "contract_id", "campo", unique=True,
              sqlite_where=text("revoked_at IS NULL"), postgresql_where=text("revoked_at IS NULL")),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    contract_id: Mapped[int] = mapped_column(ForeignKey("contracts.id"), index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    campo: Mapped[str] = mapped_column(String(30))
    valor: Mapped[date] = mapped_column(Date)
    justificativa: Mapped[str] = mapped_column(Text)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    previous_value: Mapped[date | None] = mapped_column(Date)
    previously_overridden: Mapped[bool] = mapped_column(Boolean, default=False)
    previously_pending: Mapped[bool] = mapped_column(Boolean, default=False)


ALERT_ANTECEDENCIAS = (90, 60, 30, 7)
ALERT_CATEGORIAS = ("aviso_nao_renovacao", "termino_vigencia")
ALERT_CANAIS = ("app", "email_simulado")


class AlertConfig(Base):
    __tablename__ = "alert_configs"
    __table_args__ = (
        UniqueConstraint("user_id", "company_id"),
        Index("uq_alert_configs_user_default", "user_id", unique=True,
              sqlite_where=text("company_id IS NULL"), postgresql_where=text("company_id IS NULL")),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"))
    antecedencias: Mapped[list[int]] = mapped_column(JSON, default=lambda: list(ALERT_ANTECEDENCIAS))
    categorias: Mapped[list[str]] = mapped_column(JSON, default=lambda: list(ALERT_CATEGORIAS))
    canais: Mapped[list[str]] = mapped_column(JSON, default=lambda: list(ALERT_CANAIS))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    contract_id: Mapped[int] = mapped_column(ForeignKey("contracts.id"), index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(240))
    formal_status: Mapped[str] = mapped_column(String(20))
    effective_date: Mapped[object | None] = mapped_column(Date, nullable=True)
    effective_date_override: Mapped[bool] = mapped_column(Boolean, default=False)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    storage_key: Mapped[str] = mapped_column(String(500))
    filename: Mapped[str] = mapped_column(String(255))
    pages: Mapped[int] = mapped_column(Integer, default=0)
    visibility: Mapped[str] = mapped_column(String(20), default="interno")
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    uploaded_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())
    processing_status: Mapped[str] = mapped_column(String(20), default="pendente", index=True)
    processing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    ocr: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    alerta_seguranca: Mapped[str | None] = mapped_column(Text, nullable=True)
    amendment_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    documents_referenced_missing: Mapped[list] = mapped_column(JSON, default=list)
    documents_referenced: Mapped[list] = mapped_column(JSON, default=list)
    extracted_kind: Mapped[str | None] = mapped_column(String(20), nullable=True)
    extracted_formalized: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    changed_clauses_json: Mapped[list] = mapped_column(JSON, default=list)
    extraction_warning: Mapped[str | None] = mapped_column(Text, nullable=True)
    seed_key: Mapped[str | None] = mapped_column(String(180), unique=True, nullable=True)
    seed_phase: Mapped[str | None] = mapped_column(String(20), nullable=True)
    archived_at: Mapped[object | None] = mapped_column(DateTime(timezone=True))
    populate_contract: Mapped[bool | None] = mapped_column(Boolean)


class Clause(Base):
    __tablename__ = "clauses"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    page: Mapped[int] = mapped_column(Integer)
    clause_ref: Mapped[str] = mapped_column(String(120))
    text: Mapped[str] = mapped_column(Text)


class DocumentExtraction(Base):
    __tablename__ = "document_extractions"
    __table_args__ = (UniqueConstraint("sha256", "prompt_version", name="uq_extraction_hash_prompt"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    prompt_version: Mapped[str] = mapped_column(String(80))
    model_id: Mapped[str] = mapped_column(String(180))
    raw_json: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DocumentFact(Base):
    __tablename__ = "document_facts"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    category: Mapped[str] = mapped_column(String(60), index=True)
    value_json: Mapped[dict] = mapped_column(JSON)
    quote: Mapped[str] = mapped_column(Text)
    page: Mapped[int] = mapped_column(Integer)
    clause_ref: Mapped[str] = mapped_column(String(120))
    quote_verified: Mapped[bool] = mapped_column(Boolean, default=False)


class AmendmentLink(Base):
    __tablename__ = "amendment_links"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), unique=True)
    target_contract_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    amendment_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    effective_date: Mapped[object | None] = mapped_column(Date, nullable=True)
    categories_changed: Mapped[list] = mapped_column(JSON, default=list)


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    contract_id: Mapped[int] = mapped_column(ForeignKey("contracts.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="pendente", index=True)
    started_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)
    model_id: Mapped[str | None] = mapped_column(String(180), nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    context_snapshot_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class Finding(Base):
    __tablename__ = "findings"
    id: Mapped[int] = mapped_column(primary_key=True)
    contract_id: Mapped[int] = mapped_column(ForeignKey("contracts.id"), index=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("analysis_runs.id"))
    category: Mapped[str] = mapped_column(String(60), index=True)
    value_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="aguardando_revisao", index=True)
    gap_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_json: Mapped[list] = mapped_column(JSON, default=list)
    ignored_json: Mapped[list] = mapped_column(JSON, default=list)
    calculation_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    linked_publication_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Review(Base):
    __tablename__ = "reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id"), index=True)
    decision: Mapped[str] = mapped_column(String(30))
    old_value_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    new_value_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    justification: Mapped[str] = mapped_column(Text)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Publication(Base):
    __tablename__ = "publications"
    id: Mapped[int] = mapped_column(primary_key=True)
    contract_id: Mapped[int] = mapped_column(ForeignKey("contracts.id"), index=True)
    category: Mapped[str] = mapped_column(String(60))
    finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id"))
    value_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    evidence_json: Mapped[list] = mapped_column(JSON, default=list)
    calculation_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="publicado", index=True)
    published_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    published_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Question(Base):
    __tablename__ = "questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    contract_id: Mapped[int | None] = mapped_column(ForeignKey("contracts.id"), nullable=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="aberta")
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    answered_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    answered_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)
    from_chat: Mapped[bool] = mapped_column(Boolean, default=False)
    chat_context_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    evidence_json: Mapped[list] = mapped_column(JSON, default=list)
    agent_trace_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AgentTrace(Base):
    __tablename__ = "agent_traces"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), nullable=True)
    scope_company_ids_json: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    contract_id: Mapped[int | None] = mapped_column(ForeignKey("contracts.id"), nullable=True)
    question: Mapped[str] = mapped_column(Text)
    tool_calls_json: Mapped[list] = mapped_column(JSON, default=list)
    answer: Mapped[str] = mapped_column(Text)
    model_id: Mapped[str | None] = mapped_column(String(180), nullable=True)
    tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    verification_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    entity: Mapped[str] = mapped_column(String(80))
    entity_id: Mapped[int] = mapped_column(Integer, index=True)
    action: Mapped[str] = mapped_column(String(80))
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    data_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())


class NegotiationRecord(Base):
    __tablename__ = "negotiation_records"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('proposta', 'reuniao', 'aprovacao', 'registro')",
            name="ck_negotiation_records_kind",
        ),
        CheckConstraint(
            "visibility IN ('interno', 'compartilhado')",
            name="ck_negotiation_records_visibility",
        ),
        CheckConstraint("length(content) <= 2000", name="ck_negotiation_records_content_length"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    contract_id: Mapped[int] = mapped_column(ForeignKey("contracts.id"), index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    occurred_on: Mapped[object] = mapped_column(Date, nullable=False)
    kind: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    visibility: Mapped[str] = mapped_column(String(20))
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"), nullable=True)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())
    archived_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)
