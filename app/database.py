from functools import lru_cache
from supabase import Client, create_client
from app.config import settings


@lru_cache(maxsize=1)
def get_supabase_client() -> Client:
    if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_KEY:
        raise RuntimeError(
            "Faltan SUPABASE_URL o SUPABASE_SERVICE_KEY en el archivo .env."
        )
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)