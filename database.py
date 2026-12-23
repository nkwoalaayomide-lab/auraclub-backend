from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from config import settings

class Base(DeclarativeBase):
    pass

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, pool_pre_ping=True, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

# Lightweight, ordered schema-version tracking. SQLAlchemy creates current tables;
# this table records the backend schema baseline and future migration revisions.
def run_migrations():
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS auraclub_schema_version (
                version INTEGER PRIMARY KEY,
                applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """))
        conn.execute(text("""
            INSERT INTO auraclub_schema_version (version)
            SELECT 1 WHERE NOT EXISTS (
                SELECT 1 FROM auraclub_schema_version WHERE version = 1
            )
        """))

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
