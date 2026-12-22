# DB 연결과 조회를 모은 파일. 접속 정보는 3tier/server/.env에서 읽습니다.
# 지금은 SQLite만 됩니다. MySQL(RDS)로 바꿀 때는 이 파일만 고칩니다.
import os
import sqlite3
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

SERVER_DIR = Path(__file__).resolve().parent
load_dotenv(SERVER_DIR / ".env")

SCHEMA_PATH = SERVER_DIR.parent / "db" / "schema.sql"


class DuplicateNickname(Exception):
    pass


def _sqlite_path():
    path = Path(os.getenv("SQLITE_PATH") or "nice_meet.db")
    return path if path.is_absolute() else SERVER_DIR / path


def _connect():
    engine = os.getenv("DB_ENGINE", "sqlite")
    if engine != "sqlite":
        raise NotImplementedError("지금은 DB_ENGINE=sqlite만 됩니다.")
    conn = sqlite3.connect(_sqlite_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with _connect() as conn:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))


def code_exists(code):
    conn = _connect()
    try:
        row = conn.execute("SELECT 1 FROM meetings WHERE code = ?", (code,)).fetchone()
        return row is not None
    finally:
        conn.close()


def create_meeting(code, title, pin_hash, organizer):
    """모임을 만들고 총무도 참여자로 넣습니다."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = _connect()
    try:
        with conn:
            conn.execute(
                "INSERT INTO meetings (code, title, pin_hash, organizer, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (code, title, pin_hash, organizer, now),
            )
            cur = conn.execute(
                "INSERT INTO participants (meeting_code, nickname) VALUES (?, ?)",
                (code, organizer),
            )
            return cur.lastrowid
    finally:
        conn.close()


def get_meeting(code):
    """모임 정보와 참여자 닉네임 목록. 없으면 None. PIN 해시는 돌려주지 않습니다."""
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT code, title, organizer FROM meetings WHERE code = ?", (code,)
        ).fetchone()
        if row is None:
            return None
        names = conn.execute(
            "SELECT nickname FROM participants WHERE meeting_code = ? ORDER BY id",
            (code,),
        ).fetchall()
        return {
            "meeting_code": row["code"],
            "title": row["title"],
            "organizer": row["organizer"],
            "participants": [n["nickname"] for n in names],
        }
    finally:
        conn.close()


def add_participant(code, nickname):
    """닉네임으로 참여하고 참여 번호를 돌려줍니다. 같은 닉네임이면 DuplicateNickname."""
    conn = _connect()
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO participants (meeting_code, nickname) VALUES (?, ?)",
                (code, nickname),
            )
            return cur.lastrowid
    except sqlite3.IntegrityError:
        raise DuplicateNickname()
    finally:
        conn.close()
