# db/database.py
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from config import DB_URL  # возьми из config.py (если его там нет — добавь)

engine = create_engine(DB_URL, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
