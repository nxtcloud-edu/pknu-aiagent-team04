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
    participant_id = db.create_meeting(code, title, generate_password_hash(pin), organizer)
    # PIN은 지금 한 번만 보여 줍니다. 서버에는 해시만 남습니다.
    return jsonify({
        "meeting_code": code,
        "pin": pin,
        "participant_id": participant_id,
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
        participant_id = db.add_participant(code, nickname)
    except db.DuplicateNickname:
        return _error("이미 있는 닉네임입니다.", 409)
    return jsonify({"participant_id": participant_id, "nickname": nickname}), 201
