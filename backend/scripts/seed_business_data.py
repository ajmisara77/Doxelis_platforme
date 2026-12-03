"""Remplit customers, contracts, orders et invoices à partir des 8 documents du corpus.

Relançable sans risque : une ligne déjà présente n'est pas recréée.
"""
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import func, select  # noqa: E402

from app.database.models import (  # noqa: E402
    Contract,
    ContractStatus,
    Customer,
    Invoice,
    Order,
    OrderStatus,
    SourceDocument,
)
from app.database.session import SessionLocal  # noqa: E402

D = Decimal

CUSTOMERS = {
    "NUMERIA": dict(
        name="NUMERIA Solutions SARL", matricule_fiscal="1234567A/A/M/000", rne="B123452024",
        address="Immeuble Zinc, Rue du Lac Windermere, Les Berges du Lac, 1053 Tunis",
        email="contact@numeria-solutions.tn", phone="+216 71 234 567",
    ),
    "SOTEMA": dict(
        name="SOTEMA Industries SA", matricule_fiscal="0876543B/P/M/000", rne="B087652019",
        address="Zone Industrielle Sidi Salem, Route de Tunis Km 8, 3000 Sfax",
        email="contact@sotema-industries.tn", phone="+216 74 345 678",
    ),
    "AGROPLUS": dict(
        name="AGROPLUS Distribution SARL", matricule_fiscal="1122334C/A/M/000", rne="B112232021",
        address="Route de Grombalia Km 3, Zone Industrielle, 8000 Nabeul",
        email="commercial@agroplus-distribution.tn", phone="+216 72 456 789",
    ),
    "ALAMEN": dict(
        name="Supermarché Al Amen SARL", matricule_fiscal="0998877D/P/M/000", rne="B099872020",
        address="Avenue Habib Bourguiba, 4000 Sousse",
        email="direction@alamen-market.tn", phone="+216 73 567 890",
    ),
    "TUNIBAT": dict(
        name="TUNIBAT Construction SA", matricule_fiscal="1357924E/A/M/000", rne="B135792018",
        address="Rue Mongi Slim, Zone Industrielle Ben Arous, 2013 Ben Arous",
        email="contact@tunibat-construction.tn", phone="+216 79 678 901",
    ),
}

# customer = la partie cliente du document (celle qui reçoit la prestation ou la facture)
CONTRACTS = [
    dict(reference="CT-2025-014", title="Contrat de prestation de services informatiques",
         customer="SOTEMA", start=date(2025, 1, 1), end=date(2025, 12, 31),
         amount_ht=D("30000.000"),  # 12 mois x 2 500,000 TND
         status=ContractStatus.ACTIF),  # tacite reconduction
    dict(reference="CT-2025-027", title="Contrat de fourniture de produits agroalimentaires",
         customer="ALAMEN", start=date(2025, 3, 1), end=date(2026, 2, 28),
         amount_ht=D("0.000"),  # pas de montant forfaitaire : commandes hebdomadaires
         status=ContractStatus.ACTIF),
    dict(reference="CT-2025-009", title="Contrat de travaux de rénovation industrielle",
         customer="SOTEMA", start=date(2025, 3, 1), end=date(2025, 6, 30),
         amount_ht=D("185000.000"), status=ContractStatus.EXPIRE),
]

ORDERS = [
    dict(reference="BC-2025-00056", customer="SOTEMA", order_date=date(2025, 9, 22),
         amount_ht=D("13820.000"), status=OrderStatus.EN_ATTENTE),
    dict(reference="BC-2025-00201", customer="ALAMEN", order_date=date(2025, 9, 9),
         amount_ht=D("2425.500"), status=OrderStatus.LIVREE),
]

INVOICES = [
    dict(reference="FAC-2025-00089", customer="SOTEMA", contract="CT-2025-009", order=None,
         issue=date(2025, 3, 3), due=date(2025, 3, 18),
         ht=D("55500.000"), vat=D("0.190"), ttc=D("66045.600")),
    dict(reference="FAC-2025-00147", customer="SOTEMA", contract="CT-2025-014", order=None,
         issue=date(2025, 10, 5), due=date(2025, 11, 4),
         ht=D("2500.000"), vat=D("0.190"), ttc=D("2975.600")),
    dict(reference="FAC-2025-00312", customer="ALAMEN", contract="CT-2025-027", order="BC-2025-00201",
         issue=date(2025, 9, 14), due=date(2025, 10, 14),
         ht=D("2425.500"), vat=D("0.130"), ttc=D("2741.415")),
]
STAMP = D("0.600")


def source_doc_id(db, reference: str):
    doc = db.scalar(
        select(SourceDocument).where(func.upper(SourceDocument.reference_number) == reference)
    )
    if doc is None:
        print(f"  ! document source introuvable pour {reference} (lien laissé vide)")
        return None
    return doc.id


def main() -> None:
    for inv in INVOICES:  # contrôle d'intégrité avant d'écrire quoi que ce soit
        assert inv["ht"] * (1 + inv["vat"]) + STAMP == inv["ttc"], f"TTC incohérent : {inv['reference']}"

    with SessionLocal() as db:
        customers: dict[str, Customer] = {}
        for key, data in CUSTOMERS.items():
            row = db.scalar(select(Customer).where(Customer.matricule_fiscal == data["matricule_fiscal"]))
            if row is None:
                row = Customer(**data)
                db.add(row)
                print(f"+ client   {data['name']}")
            customers[key] = row
        db.flush()

        contracts: dict[str, Contract] = {}
        for d in CONTRACTS:
            row = db.scalar(select(Contract).where(Contract.reference == d["reference"]))
            if row is None:
                row = Contract(
                    reference=d["reference"], title=d["title"], customer_id=customers[d["customer"]].id,
                    start_date=d["start"], end_date=d["end"], amount_ht=d["amount_ht"],
                    status=d["status"], source_document_id=source_doc_id(db, d["reference"]),
                )
                db.add(row)
                print(f"+ contrat  {d['reference']}")
            contracts[d["reference"]] = row
        db.flush()

        orders: dict[str, Order] = {}
        for d in ORDERS:
            row = db.scalar(select(Order).where(Order.reference == d["reference"]))
            if row is None:
                row = Order(
                    reference=d["reference"], customer_id=customers[d["customer"]].id,
                    order_date=d["order_date"], amount_ht=d["amount_ht"], status=d["status"],
                    source_document_id=source_doc_id(db, d["reference"]),
                )
                db.add(row)
                print(f"+ commande {d['reference']}")
            orders[d["reference"]] = row
        db.flush()

        for d in INVOICES:
            if db.scalar(select(Invoice).where(Invoice.reference == d["reference"])) is None:
                db.add(Invoice(
                    reference=d["reference"], customer_id=customers[d["customer"]].id,
                    contract_id=contracts[d["contract"]].id if d["contract"] else None,
                    order_id=orders[d["order"]].id if d["order"] else None,
                    issue_date=d["issue"], due_date=d["due"], amount_ht=d["ht"],
                    vat_rate=d["vat"], stamp_duty=STAMP, amount_ttc=d["ttc"],
                    source_document_id=source_doc_id(db, d["reference"]),
                ))
                print(f"+ facture  {d['reference']}")

        db.commit()
        print("Terminé.")


if __name__ == "__main__":
    main()