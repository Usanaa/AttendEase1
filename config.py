"""Application configuration loaded from environment variables."""

import os
from pathlib import Path
from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=ENV_PATH, override=True)


class Config:
    """Configuration values for Flask and PostgreSQL connectivity."""

    SECRET_KEY = os.getenv("SECRET_KEY", "attendease-dev-secret-key-change-in-prod")
    PORT = int(os.getenv("PORT", "5050"))
    DEBUG = os.getenv("FLASK_DEBUG", "false").lower() == "true"

    DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT = int(os.getenv("DB_PORT", "5432"))
    DB_NAME = os.getenv("DB_NAME", "attendease_db")
    DB_USER = os.getenv("DB_USER", "postgres")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "postgres")
    DATABASE_URL = os.getenv("DATABASE_URL", "")
