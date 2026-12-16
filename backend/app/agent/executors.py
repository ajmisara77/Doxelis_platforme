"""Exécution des actions APRÈS validation humaine."""
from datetime import datetime, timezone


def _send_email(payload: dict) -> dict:
    # SIMULATION : aucun email réel n'est envoyé. Pour un vrai envoi, brancher ici un service
    # (SMTP, Resend...) : c'est le seul endroit à modifier.
    return {
        "mode": "simulation",
        "to": payload["to_email"],
        "subject": payload["subject"],
        "simulated_at": datetime.now(timezone.utc).isoformat(),
    }


EXECUTORS = {"send_email": _send_email}


def execute_action(action_type: str, payload: dict) -> dict:
    executor = EXECUTORS.get(action_type)
    if executor is None:
        raise ValueError(f"Type d'action inconnu : {action_type}")
    return executor(payload)