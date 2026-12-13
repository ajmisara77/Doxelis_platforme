"""Outils métier de l'agent : lecture seule, ils renvoient des dictionnaires simples.

Les descriptions (docstrings) sont lues par le modèle pour choisir l'outil :
elles doivent être claires.
"""
from datetime import date
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database.models import (
    Contract,
    Customer,
    Invoice,
    InvoiceStatus,
    Order,
    OrderStatus,
    SourceDocument,
)
from app.retrieval.search import hybrid_search

MAX_RESULTS = 10


# ---------- petits utilitaires de mise en forme ----------

def _num(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.3f}"


def _day(value: date | None) -> str | None:
    return value.isoformat() if value else None


def _find_customer(db: Session, name: str) -> Customer | None:
    name = name.strip()
    stmt = (
        select(Customer)
        .where(or_(Customer.name.ilike(f"%{name}%"), Customer.matricule_fiscal == name))
        .order_by(Customer.name)
    )
    return db.scalars(stmt).first()


def _invoice_dict(inv: Invoice) -> dict:
    days_overdue = 0
    if inv.status == InvoiceStatus.IMPAYEE and inv.due_date and inv.due_date < date.today():
        days_overdue = (date.today() - inv.due_date).days
    return {
        "reference": inv.reference,
        "customer": inv.customer.name,
        "contract": inv.contract.reference if inv.contract else None,
        "order": inv.order.reference if inv.order else None,
        "issue_date": _day(inv.issue_date),
        "due_date": _day(inv.due_date),
        "amount_ht": _num(inv.amount_ht),
        "vat_rate": _num(inv.vat_rate),
        "stamp_duty": _num(inv.stamp_duty),
        "amount_ttc": _num(inv.amount_ttc),
        "status": inv.status.value,
        "days_overdue": days_overdue,
    }


def _contract_dict(c: Contract) -> dict:
    return {
        "reference": c.reference,
        "title": c.title,
        "customer": c.customer.name,
        "start_date": _day(c.start_date),
        "end_date": _day(c.end_date),
        "amount_ht": _num(c.amount_ht),
        "status": c.status.value,
        "invoices": [i.reference for i in c.invoices],
    }


def _order_dict(o: Order) -> dict:
    return {
        "reference": o.reference,
        "customer": o.customer.name,
        "order_date": _day(o.order_date),
        "amount_ht": _num(o.amount_ht),
        "status": o.status.value,
        "invoices": [i.reference for i in o.invoices],
    }


# ---------- les outils ----------

def search_documents(
    db: Session,
    query: str,
    document_type: str | None = None,
    company: str | None = None,
    limit: int = 5,
) -> list[dict]:
    """Cherche dans le TEXTE des documents (clauses de contrat, lignes de facture, conditions...).

    À utiliser pour toute question sur le contenu d'un document : délais, pénalités,
    durée, conditions de paiement, détail des articles commandés.
    document_type : contrat, facture, bon_commande ou autre. company : nom de société (facultatif).
    """
    hits = hybrid_search(
        db, query, limit=min(limit, MAX_RESULTS), document_type=document_type, company=company
    )
    return [
        {
            "chunk_id": str(h.chunk_id),
            "document": h.document_title,
            "reference": h.reference_number,
            "company": h.company_name,
            "section": h.section,
            "excerpt": h.content[:600],
        }
        for h in hits
    ]


def get_customer(db: Session, name: str) -> dict:
    """Fiche d'une société (client ou partenaire) : coordonnées, contrats, commandes,
    factures qui la concernent, et documents qu'elle a émis.

    name : nom complet ou partiel (ex. « SOTEMA ») ou matricule fiscal.
    """
    customer = _find_customer(db, name)
    if customer is None:
        return {"error": f"Aucun client ou partenaire ne correspond à « {name} »."}

    issued = db.scalars(
        select(SourceDocument)
        .where(SourceDocument.company_name.ilike(f"%{customer.name}%"))
        .order_by(SourceDocument.document_date)
    ).all()
    return {
        "name": customer.name,
        "matricule_fiscal": customer.matricule_fiscal,
        "rne": customer.rne,
        "address": customer.address,
        "email": customer.email,
        "phone": customer.phone,
        "contracts_as_client": [{"reference": c.reference, "title": c.title, "status": c.status.value} for c in customer.contracts],
        "orders_as_client": [{"reference": o.reference, "status": o.status.value} for o in customer.orders],
        "invoices_as_client": [{"reference": i.reference, "status": i.status.value} for i in customer.invoices],
        "documents_issued": [
            {"reference": d.reference_number, "type": d.document_type.value, "title": d.title} for d in issued
        ],
    }


def get_contract(db: Session, reference: str) -> dict:
    """Détails d'un contrat à partir de sa référence (ex. « CT-2025-014 ») : client, dates,
    montant HT, statut et factures liées."""
    contract = db.scalar(select(Contract).where(func.upper(Contract.reference) == reference.strip().upper()))
    if contract is None:
        return {"error": f"Contrat « {reference} » introuvable."}
    return _contract_dict(contract)


def get_invoice(db: Session, reference: str) -> dict:
    """Détails d'une facture à partir de sa référence (ex. « FAC-2025-00147 ») : montants HT, TVA,
    timbre, TTC, échéance, statut de paiement et jours de retard."""
    invoice = db.scalar(select(Invoice).where(func.upper(Invoice.reference) == reference.strip().upper()))
    if invoice is None:
        return {"error": f"Facture « {reference} » introuvable."}
    return _invoice_dict(invoice)


def search_orders(db: Session, customer: str | None = None, status: str | None = None) -> list[dict] | dict:
    """Liste les bons de commande, filtrables par nom de client (partiel) et par statut."""
    stmt = select(Order).join(Customer).order_by(Order.order_date.desc()).limit(MAX_RESULTS)
    if customer:
        stmt = stmt.where(Customer.name.ilike(f"%{customer.strip()}%"))
    if status:
        try:
            stmt = stmt.where(Order.status == OrderStatus(status.strip().lower()))
        except ValueError:
            return {"error": f"Statut inconnu. Valeurs possibles : {[s.value for s in OrderStatus]}"}
    return [_order_dict(o) for o in db.scalars(stmt).all()]


def search_invoices(
    db: Session, customer: str | None = None, status: str | None = None, overdue_only: bool = False
) -> list[dict] | dict:
    """Liste les factures, filtrables par nom de client (partiel), par statut de paiement,
    et seulement celles en retard (overdue_only=True)."""
    stmt = select(Invoice).join(Customer, Invoice.customer_id == Customer.id).order_by(Invoice.issue_date.desc())
    if customer:
        stmt = stmt.where(Customer.name.ilike(f"%{customer.strip()}%"))
    if status:
        try:
            stmt = stmt.where(Invoice.status == InvoiceStatus(status.strip().lower()))
        except ValueError:
            return {"error": f"Statut inconnu. Valeurs possibles : {[s.value for s in InvoiceStatus]}"}
    rows = [_invoice_dict(i) for i in db.scalars(stmt).all()]
    if overdue_only:
        rows = [r for r in rows if r["days_overdue"] > 0]
    return rows[:MAX_RESULTS]