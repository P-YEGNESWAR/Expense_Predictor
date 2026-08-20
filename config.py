import os
from datetime import timedelta
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")

    # ---- Database ----
    # Primary target: MySQL. Set these in a .env file (see .env.example).
    DB_USER = os.environ.get("DB_USER", "root")
    DB_PASSWORD = os.environ.get("DB_PASSWORD", "password")
    DB_HOST = os.environ.get("DB_HOST", "localhost")
    DB_PORT = os.environ.get("DB_PORT", "3306")
    DB_NAME = os.environ.get("DB_NAME", "expense_predictor")

    # If USE_SQLITE=1 is set, app falls back to a local SQLite file.
    # Handy for quickly running/demoing the project without a MySQL server.
    if os.environ.get("USE_SQLITE") == "1":
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{os.path.join(BASE_DIR, 'expense_predictor.db')}"
    else:
        SQLALCHEMY_DATABASE_URI = os.environ.get(
            "DATABASE_URL",
            f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}",
        )

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    PERMANENT_SESSION_LIFETIME = timedelta(days=7)

    # ML
    MODEL_DIR = os.path.join(BASE_DIR, "ml", "saved_models")
    MIN_MONTHS_FOR_TREND_MODEL = 4  # below this, fall back to moving average
