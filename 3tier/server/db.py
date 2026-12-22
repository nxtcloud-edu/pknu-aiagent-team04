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


class DuplicateTimeSlot(Exception):
    pass


class InvalidParticipant(Exception):
    pass


class MeetingConfirmed(Exception):
    pass


class InvalidTimeSlot(Exception):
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
        # 1단계에서 만든 DB 파일에도 confirmed_time 칸을 안전하게 더합니다.
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(meetings)").fetchall()]
        if "confirmed_time" not in cols:
            conn.execute("ALTER TABLE meetings ADD COLUMN confirmed_time VARCHAR(30)")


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
    """모임 정보, 참여자 목록, 정렬된 시간 투표 결과를 돌려줍니다. 없으면 None."""
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT code, title, organizer, confirmed_time FROM meetings WHERE code = ?",
            (code,),
        ).fetchone()
        if row is None:
            return None
        names = conn.execute(
            "SELECT nickname FROM participants WHERE meeting_code = ? ORDER BY id",
            (code,),
        ).fetchall()
        slots = conn.execute(
            "SELECT id, slot_label FROM time_slots WHERE meeting_code = ? ORDER BY id",
            (code,),
        ).fetchall()
        vote_rows = conn.execute(
            "SELECT v.slot_id, p.nickname, v.available "
            "FROM time_votes v "
            "JOIN time_slots s ON s.id = v.slot_id "
            "JOIN participants p ON p.id = v.participant_id "
            "WHERE s.meeting_code = ? "
            "ORDER BY p.id",
            (code,),
        ).fetchall()

        votes_by_slot = {}
        for v in vote_rows:
            votes_by_slot.setdefault(v["slot_id"], []).append((v["nickname"], bool(v["available"])))

        time_slots = []
        for s in slots:
            slot_votes = votes_by_slot.get(s["id"], [])
            available_names = [n for n, ok in slot_votes if ok]
            unavailable_names = [n for n, ok in slot_votes if not ok]
            time_slots.append({
                "id": s["id"],
                "slot_label": s["slot_label"],
                "available_count": len(available_names),
                "unavailable_count": len(unavailable_names),
                "available_names": available_names,
                "unavailable_names": unavailable_names,
                "votes": {n: ok for n, ok in slot_votes},
            })

        # 불가인 사람이 적은 시간(전원 가능 → 1명 불가 순)부터 정렬합니다.
        time_slots.sort(
            key=lambda item: (
                item["unavailable_count"],
                -item["available_count"],
                item["slot_label"],
                item["id"],
            )
        )

        return {
            "meeting_code": row["code"],
            "title": row["title"],
            "organizer": row["organizer"],
            "confirmed_time": row["confirmed_time"],
            "participants": [n["nickname"] for n in names],
            "time_slots": time_slots,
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


def _check_votable(conn, code, participant_id):
    """모임 존재, 미확정 상태, 참여 번호 일치 여부를 확인합니다."""
    meeting = conn.execute(
        "SELECT confirmed_time FROM meetings WHERE code = ?", (code,)
    ).fetchone()
    if meeting is None:
        return False
    if meeting["confirmed_time"] is not None:
        raise MeetingConfirmed()
    participant = conn.execute(
        "SELECT 1 FROM participants WHERE id = ? AND meeting_code = ?",
        (participant_id, code),
    ).fetchone()
    if participant is None:
        raise InvalidParticipant()
    return True


def add_time_slot(code, participant_id, slot_label):
    """후보 시간대를 추가합니다. 확정 후이거나 중복이면 예외를 냅니다."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = _connect()
    try:
        if not _check_votable(conn, code, participant_id):
            return None
        with conn:
            cur = conn.execute(
                "INSERT INTO time_slots (meeting_code, slot_label, created_at) "
                "VALUES (?, ?, ?)",
                (code, slot_label, now),
            )
            return cur.lastrowid
    except sqlite3.IntegrityError:
        raise DuplicateTimeSlot()
    finally:
        conn.close()


def save_time_votes(code, participant_id, votes):
    """참여자의 가능/불가 투표를 저장하거나 수정합니다."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = _connect()
    try:
        if not _check_votable(conn, code, participant_id):
            return None
        valid_ids = {
            r["id"]
            for r in conn.execute(
                "SELECT id FROM time_slots WHERE meeting_code = ?", (code,)
            ).fetchall()
        }
        for slot_id, _ in votes:
            if slot_id not in valid_ids:
                raise InvalidTimeSlot()

        with conn:
            for slot_id, available in votes:
                conn.execute(
                    "INSERT INTO time_votes (slot_id, participant_id, available, updated_at) "
                    "VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(slot_id, participant_id) DO UPDATE SET "
                    "available = excluded.available, updated_at = excluded.updated_at",
                    (slot_id, participant_id, 1 if available else 0, now),
                )
        return len(votes)
    finally:
        conn.close()
