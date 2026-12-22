# 모임 만들기, 보기, 참여 API. 형식은 contract/API.md를 따릅니다.
# 1단계: POST /api/meetings, GET /api/meetings/<code>, POST /api/meetings/<code>/participants
import secrets
import string

from flask import Blueprint, jsonify, request
from werkzeug.security import generate_password_hash

import db

bp = Blueprint("meetings", __name__)

CODE_CHARS = string.ascii_lowercase + string.digits


def _error(message, status):
    return jsonify({"error": message}), status


def _clean(value, max_len):
    """문자열이면 앞뒤 공백을 지우고, 비었거나 너무 길면 None."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value or len(value) > max_len:
        return None
    return value


def _new_code():
    while True:
        code = "".join(secrets.choice(CODE_CHARS) for _ in range(6))
        if not db.code_exists(code):
            return code


@bp.post("/api/meetings")
def create_meeting():
    body = request.get_json(silent=True) or {}
    title = _clean(body.get("title"), 100)
    organizer = _clean(body.get("organizer"), 30)
    if title is None:
        return _error("모임 이름을 1~100자로 적어 주세요.", 400)
    if organizer is None:
        return _error("총무 닉네임을 1~30자로 적어 주세요.", 400)

    code = _new_code()
    pin = "".join(secrets.choice(string.digits) for _ in range(4))
    participant_id, participant_token = db.create_meeting(
        code, title, generate_password_hash(pin), organizer
    )
    # PIN은 지금 한 번만 보여 줍니다. 서버에는 해시만 남습니다.
    return jsonify({
        "meeting_code": code,
        "pin": pin,
        "participant_id": participant_id,
        "participant_token": participant_token,
    }), 201


@bp.get("/api/meetings/<code>")
def get_meeting(code):
    meeting = db.get_meeting(code)
    if meeting is None:
        return _error("없는 모임입니다.", 404)
    return jsonify(meeting)


@bp.post("/api/meetings/<code>/participants")
def join_meeting(code):
    if db.get_meeting(code) is None:
        return _error("없는 모임입니다.", 404)
    body = request.get_json(silent=True) or {}
    nickname = _clean(body.get("nickname"), 30)
    if nickname is None:
        return _error("닉네임을 1~30자로 적어 주세요.", 400)
    try:
        participant_id, participant_token = db.add_participant(code, nickname)
    except db.DuplicateNickname:
        return _error("이미 있는 닉네임입니다.", 409)
    return jsonify({
        "participant_id": participant_id,
        "participant_token": participant_token,
        "nickname": nickname,
    }), 201


def _verify_pin_or_error(code):
    """X-Meeting-Pin 헤더를 검증하고, 실패 시 (None, 에러응답)을 돌려줍니다."""
    pin = request.headers.get("X-Meeting-Pin", "")
    try:
        found = db.verify_pin(code, pin)
    except db.PinLocked:
        return None, _error("PIN을 5번 틀려 10분 동안 막혔습니다.", 429)
    except db.InvalidPin as e:
        return None, _error(f"PIN이 올바르지 않습니다. ({e.fail_count}/5)", 403)
    if not found:
        return None, _error("없는 모임입니다.", 404)
    return True, None


@bp.post("/api/meetings/<code>/confirm")
def confirm_meeting(code):
    _, err = _verify_pin_or_error(code)
    if err is not None:
        return err

    body = request.get_json(silent=True) or {}
    confirmed_time = _clean(body.get("confirmed_time"), 30)
    confirmed_place = _clean(body.get("confirmed_place"), 100)
    if confirmed_time is None:
        return _error("확정 시간을 1~30자로 적어 주세요.", 400)
    if confirmed_place is None:
        return _error("확정 장소를 1~100자로 적어 주세요.", 400)

    try:
        result = db.confirm_meeting(code, confirmed_time, confirmed_place)
    except db.MeetingConfirmed:
        return _error("이미 확정된 모임입니다.", 409)

    if result is None:
        return _error("없는 모임입니다.", 404)
    return jsonify(result)


@bp.get("/api/meetings/<code>/export")
def export_meeting(code):
    _, err = _verify_pin_or_error(code)
    if err is not None:
        return err

    data = db.export_meeting(code)
    if data is None:
        return _error("없는 모임입니다.", 404)
    if data is False:
        return _error("시간과 장소가 확정된 뒤에만 결과 JSON을 내보낼 수 있습니다.", 409)
    return jsonify(data)
