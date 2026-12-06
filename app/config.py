import os
from pathlib import Path
from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH, override=True)


class Settings:
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "").strip()
    SUPABASE_SERVICE_KEY: str = os.getenv("SUPABASE_SERVICE_KEY", "").strip()
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

    def validate(self) -> None:
        faltantes = []
        if not self.SUPABASE_URL:
            faltantes.append("SUPABASE_URL")
        if not self.SUPABASE_SERVICE_KEY:
            faltantes.append("SUPABASE_SERVICE_KEY")
        if faltantes:
            raise ValueError(f"Faltan variables en .env: {', '.join(faltantes)}")


settings = Settings()
settings.validate()