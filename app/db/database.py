"""
Sets up the connection to the database (SQLite by default) and gives FastAPI
routes a clean way to borrow a session and return it when done.

Swapping to Postgres later = changing DATABASE_URL in .env. Nothing else
in the app needs to change — that's the point of keeping this in one file.
"""
import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./app.db")

# SQLite needs this flag when used with a multi-threaded server like uvicorn.
# Postgres doesn't need it, so we only add it for sqlite:// URLs.
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith(
    "sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Every table model inherits from this."""
    pass


def get_db():
    """
    FastAPI dependency: opens one DB session per request, always closes it
    afterwards (even if the request raised an error).
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
