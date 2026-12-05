"""Configuration shared by the API, CLI and database initialization."""
import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")
ENVIRONMENT = os.getenv("APP_ENV", "development")
DATA_DIR = BACKEND_DIR / "data"
DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("Configura DATABASE_URL de PostgreSQL en Backend/.env. Ejecuta: python Backend/setup_postgres.py")
if not DATABASE_URL.startswith(("postgresql://", "postgresql+psycopg2://")):
    if ENVIRONMENT != "test" or not DATABASE_URL.startswith("sqlite:///"):
        raise RuntimeError("El aplicativo requiere PostgreSQL. SQLite solo se admite en pruebas aisladas (APP_ENV=test).")

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("Configura una SECRET_KEY privada de al menos 32 caracteres en Backend/.env.")
if len(SECRET_KEY) < 32:
    raise RuntimeError("SECRET_KEY debe contener al menos 32 caracteres.")

MEDIA_ROOT = Path(os.getenv("MULTIMEDIA_ROOT", str(DATA_DIR / "images"))).resolve()
CORS_ORIGINS = [value.strip() for value in os.getenv(
    "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
).split(",") if value.strip()]
TOKEN_MINUTES = int(os.getenv("ACCESS_TOKEN_MINUTES", "60"))


def _positive_int(name: str, default: int) -> int:
    try:
        return max(1, int(os.getenv(name, str(default))))
    except ValueError:
        return default


def _flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _positive_int_list(name: str, default: str) -> tuple[int, ...]:
    values = []
    for part in os.getenv(name, default).split(","):
        try:
            value = int(part.strip())
        except ValueError:
            continue
        if value > 0:
            values.append(value)
    return tuple(values) or (300, 900, 3600, 86400)


# Authentication limits. Windows are expressed in seconds.
AUTH_LOGIN_IP_LIMIT = _positive_int("AUTH_LOGIN_IP_LIMIT", 5)
AUTH_LOGIN_IP_WINDOW = _positive_int("AUTH_LOGIN_IP_WINDOW", 60)
AUTH_LOGIN_IDENTITY_LIMIT = _positive_int("AUTH_LOGIN_IDENTITY_LIMIT", 5)
AUTH_LOGIN_IDENTITY_WINDOW = _positive_int("AUTH_LOGIN_IDENTITY_WINDOW", 60)
AUTH_REGISTER_IP_LIMIT = _positive_int("AUTH_REGISTER_IP_LIMIT", 5)
AUTH_REGISTER_IP_WINDOW = _positive_int("AUTH_REGISTER_IP_WINDOW", 3600)
AUTH_PASSWORD_IP_LIMIT = _positive_int("AUTH_PASSWORD_IP_LIMIT", 5)
AUTH_PASSWORD_IP_WINDOW = _positive_int("AUTH_PASSWORD_IP_WINDOW", 3600)
AUTH_PASSWORD_USER_LIMIT = _positive_int("AUTH_PASSWORD_USER_LIMIT", 5)
AUTH_PASSWORD_USER_WINDOW = _positive_int("AUTH_PASSWORD_USER_WINDOW", 3600)
AUTH_RESET_IP_LIMIT = _positive_int("AUTH_RESET_IP_LIMIT", 10)
AUTH_RESET_IP_WINDOW = _positive_int("AUTH_RESET_IP_WINDOW", 3600)
AUTH_RESET_IDENTITY_LIMIT = _positive_int("AUTH_RESET_IDENTITY_LIMIT", 5)
AUTH_RESET_IDENTITY_WINDOW = _positive_int("AUTH_RESET_IDENTITY_WINDOW", 3600)
# A login lockout starts after 10 failures in 15 minutes. Each new lockout
# doubles: 5 min, 15 min, 1 h and finally 24 h.
AUTH_LOCK_THRESHOLD = _positive_int("AUTH_LOCK_THRESHOLD", 10)
AUTH_LOCK_WINDOW = _positive_int("AUTH_LOCK_WINDOW", 900)
AUTH_LOCK_STEPS = _positive_int_list("AUTH_LOCK_STEPS", "300,900,3600,86400")

# Swagger/ReDoc and the raw OpenAPI schema are development aids. Outside
# development they are disabled unless DOCS_ENABLED=true is set explicitly.
DOCS_ENABLED = _flag("DOCS_ENABLED", ENVIRONMENT == "development")
