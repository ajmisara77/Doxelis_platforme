"""Charge tout le corpus de data/corpus_tunisien/ dans la plateforme.

Usage (dans backend/, avec uvicorn lancé) :
    uv run python scripts/ingest_corpus.py
    uv run python scripts/ingest_corpus.py --reindex   (ré-analyse aussi les documents déjà indexés)

Nom de fichier attendu : <société>_<type>_<référence>_<date>.pdf
Le script peut être relancé sans risque : les documents déjà envoyés sont ignorés,
et ceux restés en attente ou en erreur sont (ré)analysés.
"""
import getpass
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # pour importer `app`

import httpx  # noqa: E402

from app.config import settings  # noqa: E402

BACKEND = "http://localhost:8000"
CORPUS_DIR = Path(__file__).resolve().parents[2] / "data" / "corpus_tunisien"
BATCH_SIZE = 4
REINDEX = "--reindex" in sys.argv

TYPES = {
    "contrat": ("contrat", "Contrat"),
    "facture": ("facture", "Facture"),
    "bon-commande": ("bon_commande", "Bon de commande"),
}
COMPANIES = {
    "numeria": "NUMERIA Solutions SARL",
    "sotema": "SOTEMA Industries SA",
    "agroplus": "AGROPLUS Distribution SARL",
    "alamen": "Supermarché Al Amen SARL",
    "tunibat": "TUNIBAT Construction SA",
}


def parse_filename(path: Path) -> dict | None:
    parts = path.stem.split("_")
    if len(parts) != 4:
        return None
    company_key, type_key, reference, date_str = parts
    if company_key not in COMPANIES or type_key not in TYPES:
        return None
    try:
        document_date = date.fromisoformat(date_str)
    except ValueError:
        return None
    document_type, label = TYPES[type_key]
    reference = reference.upper()
    return {
        "title": f"{label} {reference}",
        "document_type": document_type,
        "reference_number": reference,
        "company_name": COMPANIES[company_key],
        "document_date": document_date.isoformat(),
    }


def login() -> dict:
    email = input("Email : ")
    password = getpass.getpass("Mot de passe : ")
    r = httpx.post(
        f"{settings.supabase_url}/auth/v1/token",
        params={"grant_type": "password"},
        headers={"apikey": settings.supabase_anon_key},
        json={"email": email, "password": password},
        timeout=15,
    )
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def main() -> None:
    files = sorted(CORPUS_DIR.rglob("*.pdf"))
    if not files:
        print(f"Aucun PDF trouvé dans {CORPUS_DIR}")
        return

    headers = login()
    existing = httpx.get(f"{BACKEND}/documents", headers=headers, timeout=30).json()
    known_refs = {d["reference_number"] for d in existing if d["reference_number"]}
    to_ingest = [
        d["id"] for d in existing if REINDEX or d["status"] in ("en_attente", "erreur")
    ]

    for path in files:
        meta = parse_filename(path)
        if meta is None:
            print(f"IGNORÉ (nom non reconnu) : {path.name}")
            continue
        if meta["reference_number"] in known_refs:
            print(f"DÉJÀ PRÉSENT : {meta['reference_number']}")
            continue
        with path.open("rb") as f:
            r = httpx.post(
                f"{BACKEND}/documents",
                headers=headers,
                files={"file": (path.name, f, "application/pdf")},
                data=meta,
                timeout=60,
            )
        if r.status_code != 201:
            print(f"ÉCHEC envoi {path.name} : {r.status_code} {r.text}")
            continue
        print(f"Envoyé : {meta['title']}")
        to_ingest.append(r.json()["id"])

    print(f"\nAnalyse de {len(to_ingest)} document(s)...")
    for i in range(0, len(to_ingest), BATCH_SIZE):
        batch = to_ingest[i : i + BATCH_SIZE]
        r = httpx.post(
            f"{BACKEND}/documents/ingest",
            headers=headers,
            json={"document_ids": batch},
            timeout=300,
        )
        if r.status_code != 200:
            print(f"ÉCHEC analyse : {r.status_code} {r.text}")
            continue
        for res in r.json():
            print(f"  {res['id'][:8]}  {res['status']:8}  {res['chunks']} chunks  {res['error'] or ''}")


if __name__ == "__main__":
    main()