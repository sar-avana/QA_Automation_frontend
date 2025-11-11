import os

class Config:
    # Prefer an env var, but fallback to a template (replace with real creds)
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "postgresql://qa_user:qa_password@localhost:5432/qa_config_db"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key")  # replace in production

