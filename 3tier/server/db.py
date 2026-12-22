# DB 연결과 조회를 모은 파일. 접속 정보는 3tier/server/.env에서 읽습니다.
# 지금은 SQLite만 됩니다. MySQL(RDS)로 바꿀 때는 이 파일만 고칩니다.
import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from werkzeug.security import check_password_hash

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


class DuplicatePlace(Exception):
    pass


class InvalidPlace(Exception):
    pass


class InvalidPin(Exception):
    def __init__(self, fail_count):
        self.fail_count = fail_count


class PinLocked(Exception):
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
    conn = _connect()
    try:
        with conn:
            conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
            # 이전 단계에서 만든 DB 파일에도 새 칸을 안전하게 더합니다.
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(meetings)").fetchall()}
            migrations = {
                "confirmed_time": "ALTER TABLE meetings ADD COLUMN confirmed_time VARCHAR(30)",
                "confirmed_place": "ALTER TABLE meetings ADD COLUMN confirmed_place VARCHAR(100)",
                "pin_fail_count": "ALTER TABLE meetings ADD COLUMN pin_fail_count INTEGER NOT NULL DEFAULT 0",
                "pin_locked_until": "ALTER TABLE meetings ADD COLUMN pin_locked_until VARCHAR(19)",
            }
            for col, sql in migrations.items():
                if col not in cols:
                    conn.execute(sql)
    finally:
        conn.close()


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
    """모임 정보, 참여자 목록, 정렬된 시간/장소 투표 결과를 돌려줍니다. 없으면 None."""
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT code, title, organizer, confirmed_time, confirmed_place "
            "FROM meetings WHERE code = ?",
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

        place_rows = conn.execute(
            "SELECT id, place_name FROM places WHERE meeting_code = ? ORDER BY id",
            (code,),
        ).fetchall()
        place_vote_rows = conn.execute(
            "SELECT pv.place_id, p.nickname "
            "FROM place_votes pv "
            "JOIN places pl ON pl.id = pv.place_id "
            "JOIN participants p ON p.id = pv.participant_id "
            "WHERE pl.meeting_code = ? "
            "ORDER BY p.id",
            (code,),
        ).fetchall()

        voters_by_place = {}
        for pv in place_vote_rows:
            voters_by_place.setdefault(pv["place_id"], []).append(pv["nickname"])

        places = []
        for pl in place_rows:
            voter_names = voters_by_place.get(pl["id"], [])
            places.append({
                "id": pl["id"],
                "place_name": pl["place_name"],
                "vote_count": len(voter_names),
                "voter_names": voter_names,
            })

        # 득표가 많은 장소부터 정렬합니다.
        places.sort(key=lambda item: (-item["vote_count"], item["place_name"], item["id"]))

        return {
            "meeting_code": row["code"],
            "title": row["title"],
            "organizer": row["organizer"],
            "confirmed_time": row["confirmed_time"],
            "confirmed_place": row["confirmed_place"],
            "participants": [n["nickname"] for n in names],
            "time_slots": time_slots,
            "places": places,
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
        "SELECT confirmed_time, confirmed_place FROM meetings WHERE code = ?", (code,)
    ).fetchone()
    if meeting is None:
        return False
    if meeting["confirmed_time"] is not None or meeting["confirmed_place"] is not None:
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


def add_place(code, participant_id, place_name):
    """후보 장소를 추가합니다. 확정 후이거나 중복이면 예외를 냅니다."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = _connect()
    try:
        if not _check_votable(conn, code, participant_id):
            return None
        with conn:
            cur = conn.execute(
                "INSERT INTO places (meeting_code, place_name, created_at) "
                "VALUES (?, ?, ?)",
                (code, place_name, now),
            )
            return cur.lastrowid
    except sqlite3.IntegrityError:
        raise DuplicatePlace()
    finally:
        conn.close()


def save_place_vote(code, participant_id, place_id, voted):
    """참여자의 장소 투표를 저장하거나 취소합니다."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = _connect()
    try:
        if not _check_votable(conn, code, participant_id):
            return None
        place = conn.execute(
            "SELECT 1 FROM places WHERE id = ? AND meeting_code = ?",
            (place_id, code),
        ).fetchone()
        if place is None:
            raise InvalidPlace()

        with conn:
            if voted:
                conn.execute(
                    "INSERT INTO place_votes (place_id, participant_id, updated_at) "
                    "VALUES (?, ?, ?) "
                    "ON CONFLICT(place_id, participant_id) DO UPDATE SET "
                    "updated_at = excluded.updated_at",
                    (place_id, participant_id, now),
                )
            else:
                conn.execute(
                    "DELETE FROM place_votes WHERE place_id = ? AND participant_id = ?",
                    (place_id, participant_id),
                )
        return True
    finally:
        conn.close()


def verify_pin(code, pin):
    """PIN을 확인하고 5번 틀리면 10분 동안 잠급니다. 모임이 없으면 False."""
    now_dt = datetime.now()
    now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT pin_hash, pin_fail_count, pin_locked_until FROM meetings WHERE code = ?",
            (code,),
        ).fetchone()
        if row is None:
            return False

        locked_until = row["pin_locked_until"]
        if locked_until:
            locked_dt = datetime.strptime(locked_until, "%Y-%m-%d %H:%M:%S")
            if now_dt < locked_dt:
                raise PinLocked()

        if pin and check_password_hash(row["pin_hash"], pin):
            with conn:
                conn.execute(
                    "UPDATE meetings SET pin_fail_count = 0, pin_locked_until = NULL WHERE code = ?",
                    (code,),
                )
            return True

        # 잠금이 풀린 뒤 첫 실패라면 실패 횟수를 1부터 다시 셉니다.
        prev_fails = 0 if locked_until else (row["pin_fail_count"] or 0)
        new_fails = prev_fails + 1
        if new_fails >= 5:
            lock_until = (now_dt + timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S")
            with conn:
                conn.execute(
                    "UPDATE meetings SET pin_fail_count = ?, pin_locked_until = ? WHERE code = ?",
                    (new_fails, lock_until, code),
                )
            raise PinLocked()

        with conn:
            conn.execute(
                "UPDATE meetings SET pin_fail_count = ?, pin_locked_until = NULL WHERE code = ?",
                (new_fails, code),
            )
        raise InvalidPin(new_fails)
    finally:
        conn.close()


def confirm_meeting(code, confirmed_time, confirmed_place):
    """시간과 장소를 최종 확정합니다. 이미 확정되었으면 MeetingConfirmed."""
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT confirmed_time, confirmed_place FROM meetings WHERE code = ?",
            (code,),
        ).fetchone()
        if row is None:
            return None
        if row["confirmed_time"] is not None or row["confirmed_place"] is not None:
            raise MeetingConfirmed()
        with conn:
            conn.execute(
                "UPDATE meetings SET confirmed_time = ?, confirmed_place = ? WHERE code = ?",
                (confirmed_time, confirmed_place, code),
            )
        return {
            "meeting_code": code,
            "confirmed_time": confirmed_time,
            "confirmed_place": confirmed_place,
        }
    finally:
        conn.close()


def export_meeting(code):
    """확정된 모임의 결과 JSON(contract/meeting-export.json 형식)을 돌려줍니다."""
    meeting = get_meeting(code)
    if meeting is None:
        return None
    if not meeting["confirmed_time"] or not meeting["confirmed_place"]:
        return False
    return {
        "meeting_code": meeting["meeting_code"],
        "title": meeting["title"],
        "confirmed_time": meeting["confirmed_time"],
        "confirmed_place": meeting["confirmed_place"],
        "organizer": meeting["organizer"],
        "participants": meeting["participants"],
        "expenses": [],
        "member_summary": [],
    }
