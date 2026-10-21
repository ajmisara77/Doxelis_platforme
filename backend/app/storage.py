from supabase import Client, create_client

from app.config import settings

BUCKET = "documents"


def get_supabase_admin() -> Client:
    """Client avec la clé service_role : usage backend uniquement, jamais côté frontend."""
    return create_client(settings.supabase_url, settings.supabase_service_role_key)