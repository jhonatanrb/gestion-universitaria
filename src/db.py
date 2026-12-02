from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from src.config import load_db_config


@contextmanager
def get_db_connection():
    cfg = load_db_config()
    conn = psycopg.connect(
        host=cfg.host,
        port=cfg.port,
        dbname=cfg.dbname,
        user=cfg.user,
        password=cfg.password,
        row_factory=dict_row,
    )
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
