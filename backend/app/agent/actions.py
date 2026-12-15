"""Actions proposées par l'agent. Elles ne sont JAMAIS exécutées ici :
elles sont enregistrées en attente de validation humaine."""
import uuid

from sqlalchemy.orm import Session

from app.agent.tools import _find_customer
from app.database.models import AgentAction, AgentActionStatus


def propose_email(
    db: Session,
    thread_id: uuid.UUID | None,
    company: str,
    subject: str,
    body: str,
    references: list[str],
) -> dict:
    customer = _find_customer(db, company)
    if customer is None:
        return {"error": f"Société « {company} » introuvable : impossible de préparer l'email."}
    if not customer.email:
        return {"error": f"Aucune adresse email enregistrée pour {customer.name}."}

    action = AgentAction(
        thread_id=thread_id,
        action_type="send_email",
        proposed_payload={
            "company": customer.name,
            "to_email": customer.email,  # adresse prise en base, jamais fournie par l'IA
            "subject": subject.strip(),
            "body": body.strip(),
            "references": references,
        },
        status=AgentActionStatus.EN_ATTENTE,
    )
    db.add(action)
    db.flush()  # donne un id, sans valider : le commit se fait avec le message de la conversation
    return {
        "status": "proposition enregistrée, en attente de validation humaine (rien n'a été envoyé)",
        "action_id": str(action.id),
        "to_email": customer.email,
    }