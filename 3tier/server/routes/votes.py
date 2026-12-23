# 시간 투표 API. 형식은 contract/API.md를 따릅니다.
# 2단계: POST /api/meetings/<code>/time-slots, PUT /api/meetings/<code>/votes
from flask import Blueprint, jsonify, request

import db
from routes.meetings import _verify_pin_or_error
bp = Blueprint("votes", __name__)


def _error(message, status):
    return jsonify({"error": message}), status


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _clean(value, max_len):
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value or len(value) > max_len:
        return None
    return value


@bp.post("/api/meetings/<code>/time-slots")
def add_time_slot(code):
    body = request.get_json(silent=True) or {}
    participant_token = _clean(body.get("participant_token"), 64)
    slot_label = _clean(body.get("slot_label"), 50)

    if participant_token is None:
        return _error("참여 토큰이 필요합니다.", 403)
    if slot_label is None:
        return _error("후보 시간을 1~50자로 적어 주세요.", 400)

    try:
        slot_id = db.add_time_slot(code, participant_token, slot_label)
    except db.MeetingConfirmed:
        return _error("이미 확정된 모임이라 후보 시간을 추가할 수 없습니다.", 409)
    except db.InvalidParticipant:
        return _error("참여 토큰이 올바르지 않습니다.", 403)
    except db.DuplicateTimeSlot:
        return _error("이미 등록된 시간입니다.", 409)

    if slot_id is None:
        return _error("없는 모임입니다.", 404)
    return jsonify({"id": slot_id, "slot_label": slot_label}), 201


@bp.put("/api/meetings/<code>/votes")
def save_votes(code):
    body = request.get_json(silent=True) or {}
    participant_token = _clean(body.get("participant_token"), 64)
    raw_votes = body.get("votes")

    if participant_token is None:
        return _error("참여 토큰이 필요합니다.", 403)
    if not isinstance(raw_votes, list) or not raw_votes:
        return _error("투표할 시간 목록을 보내 주세요.", 400)

    parsed_votes = []
    for item in raw_votes:
        if not isinstance(item, dict):
            return _error("투표 형식이 올바르지 않습니다.", 400)
        slot_id = item.get("slot_id")
        available = item.get("available")
        if not _is_int(slot_id) or not isinstance(available, bool):
            return _error("slot_id와 available(true/false)을 확인해 주세요.", 400)
        parsed_votes.append((slot_id, available))

    try:
        saved = db.save_time_votes(code, participant_token, parsed_votes)
    except db.MeetingConfirmed:
        return _error("이미 확정된 모임이라 투표를 바꿀 수 없습니다.", 409)
    except db.InvalidParticipant:
        return _error("참여 토큰이 올바르지 않습니다.", 403)
    except db.InvalidTimeSlot:
        return _error("존재하지 않는 후보 시간입니다.", 400)

    if saved is None:
        return _error("없는 모임입니다.", 404)
    return jsonify({"ok": True, "saved": saved})


@bp.post("/api/meetings/<code>/places")
def add_place(code):
    body = request.get_json(silent=True) or {}
    participant_token = _clean(body.get("participant_token"), 64)
    place_name = _clean(body.get("place_name"), 100)

    if participant_token is None:
        return _error("참여 토큰이 필요합니다.", 403)
    if place_name is None:
        return _error("후보 장소를 1~100자로 적어 주세요.", 400)

    try:
        place_id = db.add_place(code, participant_token, place_name)
    except db.MeetingConfirmed:
        return _error("이미 확정된 모임이라 후보 장소를 추가할 수 없습니다.", 409)
    except db.InvalidParticipant:
        return _error("참여 토큰이 올바르지 않습니다.", 403)
    except db.DuplicatePlace:
        return _error("이미 등록된 장소입니다.", 409)

    if place_id is None:
        return _error("없는 모임입니다.", 404)
    return jsonify({"id": place_id, "place_name": place_name}), 201


@bp.put("/api/meetings/<code>/place-votes")
def save_place_vote(code):
    body = request.get_json(silent=True) or {}
    participant_token = _clean(body.get("participant_token"), 64)
    place_id = body.get("place_id")
    voted = body.get("voted")

    if participant_token is None:
        return _error("참여 토큰이 필요합니다.", 403)
    if not _is_int(place_id) or not isinstance(voted, bool):
        return _error("place_id와 voted(true/false)를 확인해 주세요.", 400)

    try:
        ok = db.save_place_vote(code, participant_token, place_id, voted)
    except db.MeetingConfirmed:
        return _error("이미 확정된 모임이라 투표를 바꿀 수 없습니다.", 409)
    except db.InvalidParticipant:
        return _error("참여 토큰이 올바르지 않습니다.", 403)
    except db.InvalidPlace:
        return _error("존재하지 않는 후보 장소입니다.", 400)

    if ok is None:
        return _error("없는 모임입니다.", 404)
    return jsonify({"ok": True, "place_id": place_id, "voted": voted})


# ---- 총무 전용: 후보 시간·장소 수정과 삭제 (X-Meeting-Pin 헤더) ----
@bp.patch("/api/meetings/<code>/time-slots/<int:slot_id>")
def update_time_slot(code, slot_id):
    _, err = _verify_pin_or_error(code)
    if err is not None:
        return err

    body = request.get_json(silent=True) or {}
    slot_label = _clean(body.get("slot_label"), 50)
    if slot_label is None:
        return _error("후보 시간을 1~50자로 적어 주세요.", 400)

    try:
        result = db.update_time_slot(code, slot_id, slot_label)
    except db.MeetingConfirmed:
        return _error("이미 확정된 모임이라 후보 시간을 바꿀 수 없습니다.", 409)
    except db.DuplicateTimeSlot:
        return _error("이미 등록된 시간입니다.", 409)
    except db.InvalidTimeSlot:
        return _error("없는 후보 시간입니다.", 404)

    if result is None:
        return _error("없는 모임입니다.", 404)
    return jsonify(result)


@bp.delete("/api/meetings/<code>/time-slots/<int:slot_id>")
def delete_time_slot(code, slot_id):
    _, err = _verify_pin_or_error(code)
    if err is not None:
        return err

    try:
        result = db.delete_time_slot(code, slot_id)
    except db.MeetingConfirmed:
        return _error("이미 확정된 모임이라 후보 시간을 지울 수 없습니다.", 409)
    except db.InvalidTimeSlot:
        return _error("없는 후보 시간입니다.", 404)

    if result is None:
        return _error("없는 모임입니다.", 404)
    return jsonify({"ok": True, "id": slot_id})


@bp.patch("/api/meetings/<code>/places/<int:place_id>")
def update_place(code, place_id):
    _, err = _verify_pin_or_error(code)
    if err is not None:
        return err

    body = request.get_json(silent=True) or {}
    place_name = _clean(body.get("place_name"), 100)
    if place_name is None:
        return _error("후보 장소를 1~100자로 적어 주세요.", 400)

    try:
        result = db.update_place(code, place_id, place_name)
    except db.MeetingConfirmed:
        return _error("이미 확정된 모임이라 후보 장소를 바꿀 수 없습니다.", 409)
    except db.DuplicatePlace:
        return _error("이미 등록된 장소입니다.", 409)
    except db.InvalidPlace:
        return _error("없는 후보 장소입니다.", 404)

    if result is None:
        return _error("없는 모임입니다.", 404)
    return jsonify(result)


@bp.delete("/api/meetings/<code>/places/<int:place_id>")
def delete_place(code, place_id):
    _, err = _verify_pin_or_error(code)
    if err is not None:
        return err

    try:
        result = db.delete_place(code, place_id)
    except db.MeetingConfirmed:
        return _error("이미 확정된 모임이라 후보 장소를 지울 수 없습니다.", 409)
    except db.InvalidPlace:
        return _error("없는 후보 장소입니다.", 404)

    if result is None:
        return _error("없는 모임입니다.", 404)
    return jsonify({"ok": True, "id": place_id})