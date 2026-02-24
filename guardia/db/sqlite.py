import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from guardia.config import settings


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = get_connection()
    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER UNIQUE NOT NULL,
                first_name TEXT,
                username TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                telegram_file_id TEXT,
                original_filename TEXT,
                document_type TEXT,
                raw_text TEXT,
                chunk_count INTEGER DEFAULT 0,
                uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                processed_at TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS health_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                document_id INTEGER,
                document_type TEXT,
                document_date TEXT,
                primary_diagnosis TEXT,
                summary_json TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id),
                FOREIGN KEY (document_id) REFERENCES documents(id)
            );
        """)
        conn.commit()
    finally:
        conn.close()


def upsert_user(telegram_id: int, first_name: str, username: Optional[str]) -> int:
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO users (telegram_id, first_name, username)
            VALUES (?, ?, ?)
            ON CONFLICT(telegram_id) DO UPDATE SET
                first_name = excluded.first_name,
                username = excluded.username
            """,
            (telegram_id, first_name, username),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id FROM users WHERE telegram_id = ?", (telegram_id,)
        ).fetchone()
        return row["id"]
    finally:
        conn.close()


def get_user_by_telegram_id(telegram_id: int) -> Optional[dict]:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM users WHERE telegram_id = ?", (telegram_id,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def insert_document(
    user_id: int,
    telegram_file_id: str,
    original_filename: str,
    document_type: str,
    raw_text: str,
    chunk_count: int,
) -> int | None:
    conn = get_connection()
    try:
        cursor = conn.execute(
            """
            INSERT INTO documents
                (user_id, telegram_file_id, original_filename, document_type,
                 raw_text, chunk_count, processed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                telegram_file_id,
                original_filename,
                document_type,
                raw_text,
                chunk_count,
                datetime.now(timezone.utc),
            ),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def update_document_type(document_id: int, document_type: str) -> None:
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE documents SET document_type = ? WHERE id = ?",
            (document_type, document_id),
        )
        conn.commit()
    finally:
        conn.close()


def insert_health_record(
    user_id: int,
    document_id: int,
    document_type: str,
    document_date: Optional[str],
    primary_diagnosis: Optional[str],
    summary_json: str,
) -> int | None:
    conn = get_connection()
    try:
        cursor = conn.execute(
            """
            INSERT INTO health_records
                (user_id, document_id, document_type, document_date,
                 primary_diagnosis, summary_json)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_id, document_id, document_type, document_date,
             primary_diagnosis, summary_json),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def get_user_health_records(user_id: int) -> list[dict]:
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT hr.*, d.original_filename
            FROM health_records hr
            LEFT JOIN documents d ON hr.document_id = d.id
            WHERE hr.user_id = ?
            ORDER BY hr.created_at DESC
            """,
            (user_id,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def delete_user_data(telegram_id: int) -> None:
    """Permanently delete all data for a user identified by their Telegram ID."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id FROM users WHERE telegram_id = ?", (telegram_id,)
        ).fetchone()
        if row is None:
            return
        user_id = row["id"]
        conn.execute("DELETE FROM health_records WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM documents WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
    finally:
        conn.close()


def get_user_records_formatted(user_id: int) -> str:
    records = get_user_health_records(user_id)
    if not records:
        return "No health records found."

    lines = []
    for rec in records:
        date_str = rec.get("document_date") or "Unknown date"
        diagnosis = rec.get("primary_diagnosis") or "No diagnosis recorded"
        doc_type = (rec.get("document_type") or "UNKNOWN").replace("_", " ").title()
        filename = rec.get("original_filename") or "unknown file"
        lines.append(f"• [{doc_type}] {date_str}: {diagnosis} ({filename})")

    return "\n".join(lines)
