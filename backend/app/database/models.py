"""

Schéma SQLAlchemy complet pour Document Copilot.

Regroupe :
- les 6 tables du tuto d'origine (profiles, chat_threads, chat_messages,
  message_citations, source_documents, document_chunks) — adaptées au
  domaine métier tunisien (contrats / factures / bons de commande) plutôt
  qu'aux filings SEC ;
- les tables métier ajoutées pour respecter le cahier des charges :
  customers, contracts, orders, invoices, agent_actions.

Convention : UUID comme clé primaire partout, timestamps timezone-aware,
`Mapped` / `mapped_column` (SQLAlchemy 2.0 style), comme dans le tuto.

Rappel (cf. architecture.md du tuto) :
- Ces modèles sont la source de vérité pour le schéma. Les migrations
  Alembic sont générées à partir d'eux (`alembic revision --autogenerate`).
- `create extension if not exists vector`, les colonnes `tsvector`
  générées, les index HNSW/GIN et les policies RLS doivent être écrits
  explicitement dans les fichiers de migration (autogenerate ne les
  infère pas de façon fiable) — voir le guide `supabase-setup.md` du tuto.

Note (correction) : tous les `Enum(...)` ci-dessous passent
`values_callable=lambda x: [e.value for e in x]`. Sans ça, SQLAlchemy
stocke par défaut le *nom* du membre Python (ex. "ANALYSTE") plutôt que
sa valeur (ex. "analyste"), ce qui casse tout code SQL écrit à la main
(triggers, requêtes) qui s'attend aux valeurs en minuscules définies ici.
"""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from pgvector.sqlalchemy import Vector  # noqa: OLS02001
from sqlalchemy import (
    Boolean,
    Computed,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

EMBEDDING_DIM = 768

# Toujours stocker la .value de l'enum Python (minuscules), jamais le .name
_ENUM_VALUES = lambda x: [e.value for e in x]  # noqa: E731


class Base(DeclarativeBase):
    pass


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def created_at_col() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class UserRole(str, enum.Enum):
    """Fonctionnalité 1 du cahier des charges : gestion des rôles et permissions."""
    ADMIN = "admin"            # gère les utilisateurs, les rôles, supervise l'agent
    GESTIONNAIRE = "gestionnaire"  # gère les documents, contrats, factures, commandes
    ANALYSTE = "analyste"      # consulte et interroge les documents (lecture + chat)


class DocumentType(str, enum.Enum):
    CONTRAT = "contrat"
    FACTURE = "facture"
    BON_COMMANDE = "bon_commande"
    AUTRE = "autre"


class DocumentStatus(str, enum.Enum):
    EN_ATTENTE = "en_attente"
    EN_COURS = "en_cours"
    INDEXE = "indexe"
    ERREUR = "erreur"


class ContractStatus(str, enum.Enum):
    ACTIF = "actif"
    EXPIRE = "expire"
    RESILIE = "resilie"


class OrderStatus(str, enum.Enum):
    EN_ATTENTE = "en_attente"
    CONFIRMEE = "confirmee"
    LIVREE = "livree"
    ANNULEE = "annulee"


class InvoiceStatus(str, enum.Enum):
    IMPAYEE = "impayee"
    PAYEE = "payee"
    EN_RETARD = "en_retard"


class AgentActionStatus(str, enum.Enum):
    """Fonctionnalité 7 : human-in-the-loop."""
    EN_ATTENTE = "en_attente"      # proposée par l'agent, pas encore traitée
    APPROUVEE = "approuvee"
    MODIFIEE = "modifiee"          # approuvée après modification par l'utilisateur
    REFUSEE = "refusee"
    EXECUTEE = "executee"          # approuvée ET exécutée avec succès


# ---------------------------------------------------------------------------
# 1. profiles — un utilisateur = une ligne (clé = auth.users.id de Supabase)
# ---------------------------------------------------------------------------

class Profile(Base):
    __tablename__ = "profiles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role", values_callable=_ENUM_VALUES),
        nullable=False, default=UserRole.ANALYSTE,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = created_at_col()

    chat_threads: Mapped[list["ChatThread"]] = relationship(back_populates="owner")
    uploaded_documents: Mapped[list["SourceDocument"]] = relationship(back_populates="uploaded_by")
    reviewed_actions: Mapped[list["AgentAction"]] = relationship(back_populates="reviewed_by")


# ---------------------------------------------------------------------------
# 2. chat_threads / 3. chat_messages / 4. message_citations
# ---------------------------------------------------------------------------

class ChatThread(Base):
    __tablename__ = "chat_threads"

    id: Mapped[uuid.UUID] = uuid_pk()
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("profiles.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="Nouvelle conversation")
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    owner: Mapped["Profile"] = relationship(back_populates="chat_threads")
    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="thread", cascade="all, delete-orphan", order_by="ChatMessage.created_at"
    )
    agent_actions: Mapped[list["AgentAction"]] = relationship(back_populates="thread")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[uuid.UUID] = uuid_pk()
    thread_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("chat_threads.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # "user" | "assistant"
    content: Mapped[str] = mapped_column(Text, nullable=False)
    tool_calls: Mapped[list | None] = mapped_column(JSONB)  # outils appelés par l'agent
    created_at: Mapped[datetime] = created_at_col()

    thread: Mapped["ChatThread"] = relationship(back_populates="messages")
    citations: Mapped[list["MessageCitation"]] = relationship(
        back_populates="message", cascade="all, delete-orphan"
    )


class MessageCitation(Base):
    """Fonctionnalité 5 & 8 : chaque réponse RAG garde la trace de ses sources."""
    __tablename__ = "message_citations"

    id: Mapped[uuid.UUID] = uuid_pk()
    message_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("chat_messages.id"), nullable=False)
    chunk_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("document_chunks.id"), nullable=False)
    excerpt: Mapped[str] = mapped_column(Text, nullable=False)  # passage affiché à l'analyste
    created_at: Mapped[datetime] = created_at_col()

    message: Mapped["ChatMessage"] = relationship(back_populates="citations")
    chunk: Mapped["DocumentChunk"] = relationship(back_populates="citations")


# ---------------------------------------------------------------------------
# 5. source_documents / 6. document_chunks
# ---------------------------------------------------------------------------

class SourceDocument(Base):
    """
    Document original ingéré (contrat, facture, bon de commande...).
    Équivalent de `source_documents` dans le tuto, mais `metadata` porte des
    champs métier tunisiens plutôt que des champs de filing SEC (ticker,
    filing_type...).
    """
    __tablename__ = "source_documents"

    id: Mapped[uuid.UUID] = uuid_pk()
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    document_type: Mapped[DocumentType] = mapped_column(
        Enum(DocumentType, name="document_type", values_callable=_ENUM_VALUES), nullable=False
    )
    reference_number: Mapped[str | None] = mapped_column(String(100))  # ex. "CT-2025-014"
    company_name: Mapped[str | None] = mapped_column(String(255))      # entreprise concernée
    matricule_fiscal: Mapped[str | None] = mapped_column(String(50))
    document_date: Mapped[date | None] = mapped_column(Date)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)  # stockage du PDF original
    markdown_content: Mapped[str | None] = mapped_column(Text)  # texte normalisé après extraction
    status: Mapped[DocumentStatus] = mapped_column(
        Enum(DocumentStatus, name="document_status", values_callable=_ENUM_VALUES),
        nullable=False, default=DocumentStatus.EN_ATTENTE,
    )
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("profiles.id"), nullable=False)
    created_at: Mapped[datetime] = created_at_col()

    uploaded_by: Mapped["Profile"] = relationship(back_populates="uploaded_documents")
    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    # liens optionnels vers l'entité métier structurée extraite du document
    contract: Mapped["Contract | None"] = relationship(back_populates="source_document")
    invoice: Mapped["Invoice | None"] = relationship(back_populates="source_document")
    order: Mapped["Order | None"] = relationship(back_populates="source_document")


class DocumentChunk(Base):
    """
    Passage retrievable d'un document : texte + embedding + vecteur full-text.
    Équivalent de `document_chunks` dans le tuto.
    """
    __tablename__ = "document_chunks"

    id: Mapped[uuid.UUID] = uuid_pk()
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("source_documents.id"), nullable=False)
    chunk_index: Mapped[int] = mapped_column(nullable=False)
    section: Mapped[str | None] = mapped_column(String(255))  # ex. "Article 3", "Tableau des articles"
    page: Mapped[int | None] = mapped_column()
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int | None] = mapped_column()

    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))
    # colonne générée par PostgreSQL à partir de `content` (voir la migration)
    search_vector: Mapped[str | None] = mapped_column(
        TSVECTOR, Computed("to_tsvector('french', content)", persisted=True)
    )

    metadata_json: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created_at_col()

    document: Mapped["SourceDocument"] = relationship(back_populates="chunks")
    citations: Mapped[list["MessageCitation"]] = relationship(back_populates="chunk")


# ---------------------------------------------------------------------------
# Tables métier ajoutées (absentes du tuto) — fonctionnalités 6 et 8
# ---------------------------------------------------------------------------

class Customer(Base):
    """Client ou partenaire de l'entreprise (contrepartie des contrats/factures/commandes)."""
    __tablename__ = "customers"

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    matricule_fiscal: Mapped[str | None] = mapped_column(String(50))
    rne: Mapped[str | None] = mapped_column(String(50))
    address: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = created_at_col()

    contracts: Mapped[list["Contract"]] = relationship(back_populates="customer")
    orders: Mapped[list["Order"]] = relationship(back_populates="customer")
    invoices: Mapped[list["Invoice"]] = relationship(back_populates="customer")


class Contract(Base):
    __tablename__ = "contracts"

    id: Mapped[uuid.UUID] = uuid_pk()
    reference: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)  # "CT-2025-014"
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date)
    amount_ht: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)  # TND, 3 décimales
    status: Mapped[ContractStatus] = mapped_column(
        Enum(ContractStatus, name="contract_status", values_callable=_ENUM_VALUES),
        nullable=False, default=ContractStatus.ACTIF,
    )
    source_document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source_documents.id"), unique=True
    )
    created_at: Mapped[datetime] = created_at_col()

    customer: Mapped["Customer"] = relationship(back_populates="contracts")
    source_document: Mapped["SourceDocument | None"] = relationship(back_populates="contract")
    invoices: Mapped[list["Invoice"]] = relationship(back_populates="contract")


class Order(Base):
    """Bon de commande."""
    __tablename__ = "orders"

    id: Mapped[uuid.UUID] = uuid_pk()
    reference: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)  # "BC-2025-00056"
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), nullable=False)
    order_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[OrderStatus] = mapped_column(
        Enum(OrderStatus, name="order_status", values_callable=_ENUM_VALUES),
        nullable=False, default=OrderStatus.EN_ATTENTE,
    )
    amount_ht: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    source_document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source_documents.id"), unique=True
    )
    created_at: Mapped[datetime] = created_at_col()

    customer: Mapped["Customer"] = relationship(back_populates="orders")
    source_document: Mapped["SourceDocument | None"] = relationship(back_populates="order")
    invoices: Mapped[list["Invoice"]] = relationship(back_populates="order")


class Invoice(Base):
    __tablename__ = "invoices"

    id: Mapped[uuid.UUID] = uuid_pk()
    reference: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)  # "FAC-2025-00147"
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), nullable=False)
    contract_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contracts.id"))
    order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("orders.id"))
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date)
    amount_ht: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    vat_rate: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)  # 0.190 / 0.130 / 0.070
    stamp_duty: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False, default=Decimal("0.600"))
    amount_ttc: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    status: Mapped[InvoiceStatus] = mapped_column(
        Enum(InvoiceStatus, name="invoice_status", values_callable=_ENUM_VALUES),
        nullable=False, default=InvoiceStatus.IMPAYEE,
    )
    source_document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source_documents.id"), unique=True
    )
    created_at: Mapped[datetime] = created_at_col()

    customer: Mapped["Customer"] = relationship(back_populates="invoices")
    contract: Mapped["Contract | None"] = relationship(back_populates="invoices")
    order: Mapped["Order | None"] = relationship(back_populates="invoices")
    source_document: Mapped["SourceDocument | None"] = relationship(back_populates="invoice")


class AgentAction(Base):
    """
    Fonctionnalités 6, 7 & 8 : une action proposée par l'agent IA (via tool
    calling), soumise à validation humaine avant exécution.
    """
    __tablename__ = "agent_actions"

    id: Mapped[uuid.UUID] = uuid_pk()
    thread_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("chat_threads.id"))
    action_type: Mapped[str] = mapped_column(String(100), nullable=False)  # "generate_email", ...
    proposed_payload: Mapped[dict] = mapped_column(JSONB, nullable=False)  # paramètres proposés par l'agent
    final_payload: Mapped[dict | None] = mapped_column(JSONB)  # si l'utilisateur modifie avant validation
    status: Mapped[AgentActionStatus] = mapped_column(
        Enum(AgentActionStatus, name="agent_action_status", values_callable=_ENUM_VALUES),
        nullable=False, default=AgentActionStatus.EN_ATTENTE,
    )
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("profiles.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict | None] = mapped_column(JSONB)  # résultat de l'exécution (succès/erreur)
    created_at: Mapped[datetime] = created_at_col()

    thread: Mapped["ChatThread | None"] = relationship(back_populates="agent_actions")
    reviewed_by: Mapped["Profile | None"] = relationship(back_populates="reviewed_actions")