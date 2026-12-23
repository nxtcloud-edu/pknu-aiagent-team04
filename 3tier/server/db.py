# DB 연결과 조회를 모은 파일. 접속 정보는 3tier/server/.env에서 읽습니다.
# 지금은 SQLite만 됩니다. MySQL(RDS)로 바꿀 때는 이 파일만 고칩니다.
import json
import os
import secrets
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
                "bank_account": "ALTER TABLE meetings ADD COLUMN bank_account VARCHAR(100)",
                "confirmed_time": "ALTER TABLE meetings ADD COLUMN confirmed_time VARCHAR(30)",
                "confirmed_place": "ALTER TABLE meetings ADD COLUMN confirmed_place VARCHAR(100)",
                "pin_fail_count": "ALTER TABLE meetings ADD COLUMN pin_fail_count INTEGER NOT NULL DEFAULT 0",
                "pin_locked_until": "ALTER TABLE meetings ADD COLUMN pin_locked_until VARCHAR(19)",
            }
            for col, sql in migrations.items():
                if col not in cols:
                    conn.execute(sql)
            p_cols = {r["name"] for r in conn.execute("PRAGMA table_info(participants)").fetchall()}
            if "token" not in p_cols:
                conn.execute("ALTER TABLE participants ADD COLUMN token VARCHAR(64)")
                conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_participants_token ON participants(token)")
                missing = conn.execute("SELECT id FROM participants WHERE token IS NULL").fetchall()
                for r in missing:
                    conn.execute(
                        "UPDATE participants SET token = ? WHERE id = ?",
                        (secrets.token_urlsafe(16), r["id"]),
                    )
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
    """모임을 만들고 총무도 참여자로 넣습니다. (participant_id, participant_token) 반환."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    token = secrets.token_urlsafe(16)
    conn = _connect()
    try:
        with conn:
            conn.execute(
                "INSERT INTO meetings (code, title, pin_hash, organizer, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (code, title, pin_hash, organizer, now),
            )
            cur = conn.execute(
                "INSERT INTO participants (meeting_code, nickname, token) VALUES (?, ?, ?)",
                (code, organizer, token),
            )
            return cur.lastrowid, token
    finally:
        conn.close()


def get_meeting(code):
    """모임 정보, 참여자 목록, 정렬된 시간/장소 투표 결과를 돌려줍니다. 없으면 None."""
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT code, title, organizer, bank_account, confirmed_time, confirmed_place "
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
            "bank_account": row["bank_account"],
            "confirmed_time": row["confirmed_time"],
            "confirmed_place": row["confirmed_place"],
            "participants": [n["nickname"] for n in names],
            "time_slots": time_slots,
            "places": places,
        }
    finally:
        conn.close()


def add_participant(code, nickname):
    """닉네임으로 참여하고 (참여 번호, 무작위 토큰)을 돌려줍니다. 같은 닉네임이면 DuplicateNickname."""
    token = secrets.token_urlsafe(16)
    conn = _connect()
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO participants (meeting_code, nickname, token) VALUES (?, ?, ?)",
                (code, nickname, token),
            )
            return cur.lastrowid, token
    except sqlite3.IntegrityError:
        raise DuplicateNickname()
    finally:
        conn.close()


def _check_votable(conn, code, participant_token):
    """모임 존재, 미확정 상태, 참여 토큰 일치 여부를 확인하고 participant_id를 돌려줍니다."""
    meeting = conn.execute(
        "SELECT confirmed_time, confirmed_place FROM meetings WHERE code = ?", (code,)
    ).fetchone()
    if meeting is None:
        return None
    if meeting["confirmed_time"] is not None or meeting["confirmed_place"] is not None:
        raise MeetingConfirmed()
    if not isinstance(participant_token, str) or not participant_token:
        raise InvalidParticipant()
    participant = conn.execute(
        "SELECT id FROM participants WHERE token = ? AND meeting_code = ?",
        (participant_token, code),
    ).fetchone()
    if participant is None:
        raise InvalidParticipant()
    return participant["id"]


def add_time_slot(code, participant_token, slot_label):
    """후보 시간대를 추가합니다. 확정 후이거나 중복이면 예외를 냅니다."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = _connect()
    try:
        pid = _check_votable(conn, code, participant_token)
        if pid is None:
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


def save_time_votes(code, participant_token, votes):
    """참여자의 가능/불가 투표를 저장하거나 수정합니다."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = _connect()
    try:
        pid = _check_votable(conn, code, participant_token)
        if pid is None:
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
                    (slot_id, pid, 1 if available else 0, now),
                )
        return len(votes)
    finally:
        conn.close()


def add_place(code, participant_token, place_name):
    """후보 장소를 추가합니다. 확정 후이거나 중복이면 예외를 냅니다."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = _connect()
    try:
        pid = _check_votable(conn, code, participant_token)
        if pid is None:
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


def save_place_vote(code, participant_token, place_id, voted):
    """참여자의 장소 투표를 저장하거나 취소합니다."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = _connect()
    try:
        pid = _check_votable(conn, code, participant_token)
        if pid is None:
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
                    (place_id, pid, now),
                )
            else:
                conn.execute(
                    "DELETE FROM place_votes WHERE place_id = ? AND participant_id = ?",
                    (place_id, pid),
                )
        return True
    finally:
        conn.close()


def _check_editable(conn, code):
    """총무가 후보를 고치거나 지울 수 있는지 확인합니다. 모임이 없으면 None, 확정됐으면 MeetingConfirmed."""
    meeting = conn.execute(
        "SELECT confirmed_time, confirmed_place FROM meetings WHERE code = ?", (code,)
    ).fetchone()
    if meeting is None:
        return None
    if meeting["confirmed_time"] is not None or meeting["confirmed_place"] is not None:
        raise MeetingConfirmed()
    return True


def update_time_slot(code, slot_id, slot_label):
    """후보 시간 이름을 바꿉니다. 모임이 없으면 None, 없는 후보면 InvalidTimeSlot."""
    conn = _connect()
    try:
        if _check_editable(conn, code) is None:
            return None
        try:
            with conn:
                cur = conn.execute(
                    "UPDATE time_slots SET slot_label = ? WHERE id = ? AND meeting_code = ?",
                    (slot_label, slot_id, code),
                )
        except sqlite3.IntegrityError:
            raise DuplicateTimeSlot()
        if cur.rowcount == 0:
            raise InvalidTimeSlot()
        return {"id": slot_id, "slot_label": slot_label}
    finally:
        conn.close()


def delete_time_slot(code, slot_id):
    """후보 시간과 그 투표를 지웁니다. 모임이 없으면 None, 없는 후보면 InvalidTimeSlot."""
    conn = _connect()
    try:
        if _check_editable(conn, code) is None:
            return None
        with conn:
            cur = conn.execute(
                "DELETE FROM time_slots WHERE id = ? AND meeting_code = ?",
                (slot_id, code),
            )
        if cur.rowcount == 0:
            raise InvalidTimeSlot()
        return True
    finally:
        conn.close()


def update_place(code, place_id, place_name):
    """후보 장소 이름을 바꿉니다. 모임이 없으면 None, 없는 후보면 InvalidPlace."""
    conn = _connect()
    try:
        if _check_editable(conn, code) is None:
            return None
        try:
            with conn:
                cur = conn.execute(
                    "UPDATE places SET place_name = ? WHERE id = ? AND meeting_code = ?",
                    (place_name, place_id, code),
                )
        except sqlite3.IntegrityError:
            raise DuplicatePlace()
        if cur.rowcount == 0:
            raise InvalidPlace()
        return {"id": place_id, "place_name": place_name}
    finally:
        conn.close()


def delete_place(code, place_id):
    """후보 장소와 그 투표를 지웁니다. 모임이 없으면 None, 없는 후보면 InvalidPlace."""
    conn = _connect()
    try:
        if _check_editable(conn, code) is None:
            return None
        with conn:
            cur = conn.execute(
                "DELETE FROM places WHERE id = ? AND meeting_code = ?",
                (place_id, code),
            )
        if cur.rowcount == 0:
            raise InvalidPlace()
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


class InvalidSettlement(Exception):
    pass


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def save_settlement(code, expenses, member_summary, bank_account=None):
    """정산 결과를 검증해 저장합니다. 재전송 시 금액이 같은 사람은 입금 상태를 유지합니다."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = _connect()
    try:
        meeting = conn.execute(
            "SELECT organizer FROM meetings WHERE code = ?", (code,)
        ).fetchone()
        if meeting is None:
            return None

        organizer = meeting["organizer"]
        participants = [
            r["nickname"]
            for r in conn.execute(
                "SELECT nickname FROM participants WHERE meeting_code = ? ORDER BY id",
                (code,),
            ).fetchall()
        ]
        participant_set = set(participants)

        if not isinstance(expenses, list) or not expenses:
            raise InvalidSettlement("expenses는 1개 이상의 목록이어야 합니다.")
        if not isinstance(member_summary, list) or not member_summary:
            raise InvalidSettlement("member_summary는 1개 이상의 목록이어야 합니다.")

        expected_due = {name: 0 for name in participants}
        cleaned_expenses = []
        for exp in expenses:
            if not isinstance(exp, dict):
                raise InvalidSettlement("지출 항목 형식이 올바르지 않습니다.")
            item = exp.get("item")
            total_amount = exp.get("total_amount")
            targets = exp.get("targets")
            per_person = exp.get("per_person_amount")

            if not isinstance(item, str) or not item.strip() or len(item.strip()) > 100:
                raise InvalidSettlement("사용처 이름을 1~100자로 적어 주세요.")
            if not _is_int(total_amount) or total_amount <= 0:
                raise InvalidSettlement("총금액은 0보다 큰 정수여야 합니다.")
            if not isinstance(targets, list) or not targets:
                raise InvalidSettlement("참여자 목록(targets)이 비어 있거나 목록이 아닙니다.")
            for name in targets:
                if not isinstance(name, str) or not name.strip():
                    raise InvalidSettlement("참여자 이름(targets)은 빈 문자열이 아닌 문자열이어야 합니다.")
                if name not in participant_set:
                    raise InvalidSettlement(f"명단에 없는 이름입니다: {name}")
            if len(set(targets)) != len(targets):
                raise InvalidSettlement("참여자 목록에 중복된 이름이 있습니다.")

            calc_per_person = (total_amount + len(targets) - 1) // len(targets)
            if not _is_int(per_person) or per_person != calc_per_person:
                raise InvalidSettlement(
                    f"1인당 금액이 올림 계산({calc_per_person}원)과 다릅니다: {item.strip()}"
                )

            for name in targets:
                expected_due[name] += per_person

            cleaned_expenses.append({
                "item": item.strip(),
                "total_amount": total_amount,
                "targets": list(targets),
                "per_person_amount": per_person,
            })

        seen_members = set()
        cleaned_members = []
        for member in member_summary:
            if not isinstance(member, dict):
                raise InvalidSettlement("member_summary 형식이 올바르지 않습니다.")
            name = member.get("name")
            total_due = member.get("total_due")
            paid = member.get("paid")
            if not isinstance(name, str) or not name.strip():
                raise InvalidSettlement("참여자 이름(name)은 빈 문자열이 아닌 문자열이어야 합니다.")
            if name not in participant_set:
                raise InvalidSettlement(f"명단에 없는 이름입니다: {name}")
            if name in seen_members:
                raise InvalidSettlement(f"member_summary에 중복된 이름이 있습니다: {name}")
            if not _is_int(total_due) or total_due < 0:
                raise InvalidSettlement("낼 금액은 0 이상의 정수여야 합니다.")
            if not isinstance(paid, bool):
                raise InvalidSettlement("paid는 true 또는 false여야 합니다.")
            if total_due != expected_due[name]:
                raise InvalidSettlement(
                    f"{name}님의 합계 금액({total_due}원)이 사용처 합산({expected_due[name]}원)과 다릅니다."
                )
            seen_members.add(name)
            cleaned_members.append({"name": name, "total_due": total_due, "paid": paid})

        for name, due in expected_due.items():
            if due > 0 and name not in seen_members:
                raise InvalidSettlement(f"{name}님이 member_summary에서 빠졌습니다.")

        old_rows = conn.execute(
            "SELECT name, total_due, paid FROM settlement_members WHERE meeting_code = ?",
            (code,),
        ).fetchall()
        old_map = {r["name"]: (r["total_due"], bool(r["paid"])) for r in old_rows}

        final_members = []
        for m in cleaned_members:
            name = m["name"]
            total_due = m["total_due"]
            if name == organizer:
                paid = True
            elif name in old_map:
                old_due, old_paid = old_map[name]
                paid = old_paid if old_due == total_due else False
            else:
                paid = m["paid"]
            final_members.append({"name": name, "total_due": total_due, "paid": paid})

        with conn:
            if isinstance(bank_account, str):
                conn.execute(
                    "UPDATE meetings SET bank_account = ? WHERE code = ?",
                    (bank_account.strip() or None, code),
                )
            conn.execute(
                "INSERT INTO settlements (meeting_code, received_at) VALUES (?, ?) "
                "ON CONFLICT(meeting_code) DO UPDATE SET received_at = excluded.received_at",
                (code, now),
            )
            conn.execute("DELETE FROM settlement_items WHERE meeting_code = ?", (code,))
            conn.execute("DELETE FROM settlement_members WHERE meeting_code = ?", (code,))
            for exp in cleaned_expenses:
                conn.execute(
                    "INSERT INTO settlement_items "
                    "(meeting_code, item, total_amount, targets_json, per_person_amount) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (
                        code,
                        exp["item"],
                        exp["total_amount"],
                        json.dumps(exp["targets"], ensure_ascii=False),
                        exp["per_person_amount"],
                    ),
                )
            for m in final_members:
                conn.execute(
                    "INSERT INTO settlement_members (meeting_code, name, total_due, paid) "
                    "VALUES (?, ?, ?, ?)",
                    (code, m["name"], m["total_due"], 1 if m["paid"] else 0),
                )

        return get_settlement(code)
    finally:
        conn.close()


def get_settlement(code, name=None):
    """정산 현황을 돌려줍니다. name이 있으면 해당 참여자의 내 정산을 함께 돌려줍니다."""
    conn = _connect()
    try:
        meeting = conn.execute(
            "SELECT code, title, organizer, bank_account FROM meetings WHERE code = ?",
            (code,),
        ).fetchone()
        if meeting is None:
            return None

        settlement = conn.execute(
            "SELECT received_at FROM settlements WHERE meeting_code = ?",
            (code,),
        ).fetchone()
        if settlement is None:
            return False

        item_rows = conn.execute(
            "SELECT item, total_amount, targets_json, per_person_amount "
            "FROM settlement_items WHERE meeting_code = ? ORDER BY id",
            (code,),
        ).fetchall()
        member_rows = conn.execute(
            "SELECT name, total_due, paid FROM settlement_members "
            "WHERE meeting_code = ? ORDER BY id",
            (code,),
        ).fetchall()

        expenses = [
            {
                "item": r["item"],
                "total_amount": r["total_amount"],
                "targets": json.loads(r["targets_json"]),
                "per_person_amount": r["per_person_amount"],
            }
            for r in item_rows
        ]
        member_summary = [
            {
                "name": r["name"],
                "total_due": r["total_due"],
                "paid": bool(r["paid"]),
            }
            for r in member_rows
        ]

        my_settlement = None
        if name is not None:
            participants = {
                r["nickname"]
                for r in conn.execute(
                    "SELECT nickname FROM participants WHERE meeting_code = ?",
                    (code,),
                ).fetchall()
            }
            if name not in participants:
                raise InvalidSettlement(f"명단에 없는 이름입니다: {name}")

            member_info = next((m for m in member_summary if m["name"] == name), None)
            my_items = [exp for exp in expenses if name in exp["targets"]]
            my_settlement = {
                "name": name,
                "is_organizer": name == meeting["organizer"],
                "total_due": member_info["total_due"] if member_info else 0,
                "paid": member_info["paid"] if member_info else (name == meeting["organizer"]),
                "items": my_items,
            }

        return {
            "meeting_code": meeting["code"],
            "title": meeting["title"],
            "organizer": meeting["organizer"],
            "bank_account": meeting["bank_account"],
            "received_at": settlement["received_at"],
            "expenses": expenses,
            "member_summary": member_summary,
            "my_settlement": my_settlement,
        }
    finally:
        conn.close()


def update_bank_account(code, bank_account):
    """모임의 입금 계좌번호를 저장합니다. 모임이 없으면 None."""
    conn = _connect()
    try:
        row = conn.execute("SELECT 1 FROM meetings WHERE code = ?", (code,)).fetchone()
        if row is None:
            return None
        with conn:
            conn.execute(
                "UPDATE meetings SET bank_account = ? WHERE code = ?",
                (bank_account, code),
            )
        return {"meeting_code": code, "bank_account": bank_account}
    finally:
        conn.close()


def update_payment_status(code, name, paid):
    """참여자의 입금 여부를 바꿉니다. 총무 본인이거나 정산 대상이 아니면 InvalidSettlement."""
    conn = _connect()
    try:
        meeting = conn.execute(
            "SELECT organizer FROM meetings WHERE code = ?", (code,)
        ).fetchone()
        if meeting is None:
            return None
        settlement = conn.execute(
            "SELECT 1 FROM settlements WHERE meeting_code = ?", (code,)
        ).fetchone()
        if settlement is None:
            return False
        if name == meeting["organizer"]:
            raise InvalidSettlement("총무 본인은 입금 대상이 아닙니다.")

        member = conn.execute(
            "SELECT 1 FROM settlement_members WHERE meeting_code = ? AND name = ?",
            (code, name),
        ).fetchone()
        if member is None:
            raise InvalidSettlement(f"정산 대상에 없는 이름입니다: {name}")

        with conn:
            conn.execute(
                "UPDATE settlement_members SET paid = ? WHERE meeting_code = ? AND name = ?",
                (1 if paid else 0, code, name),
            )
        return get_settlement(code)
    finally:
        conn.close()
