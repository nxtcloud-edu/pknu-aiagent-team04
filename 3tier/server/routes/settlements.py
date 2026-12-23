# 정산 받기, 내 정산 보기 API. 형식은 contract/API.md를 따릅니다.
# 5단계: POST /api/meetings/<code>/settlement, GET /api/meetings/<code>/settlement?name=
from flask import Blueprint, jsonify, request

import db
from routes.meetings import _verify_pin_or_error

bp = Blueprint("settlements", __name__)


def _error(message, status):
    return jsonify({"error": message}), status


@bp.post("/api/meetings/<code>/settlement")
def receive_settlement(code):
    _, err = _verify_pin_or_error(code)
    if err is not None:
        return err

    body = request.get_json(silent=True) or {}
    expenses = body.get("expenses")
    member_summary = body.get("member_summary")
    bank_account = body.get("bank_account")

    if expenses is None or member_summary is None:
        return _error("expenses와 member_summary를 모두 보내 주세요.", 400)

    try:
        result = db.save_settlement(code, expenses, member_summary, bank_account=bank_account)
    except db.InvalidSettlement as e:
        return _error(str(e), 400)

    if result is None:
        return _error("없는 모임입니다.", 404)
    return jsonify(result)


@bp.get("/api/meetings/<code>/settlement")
def get_settlement(code):
    raw_name = request.args.get("name")
    name = raw_name.strip() if isinstance(raw_name, str) and raw_name.strip() else None

    try:
        result = db.get_settlement(code, name=name)
    except db.InvalidSettlement as e:
        return _error(str(e), 400)

    if result is None:
        return _error("없는 모임입니다.", 404)
    if result is False:
        return _error("아직 등록된 정산이 없습니다.", 404)
    return jsonify(result)


@bp.patch("/api/meetings/<code>/bank-account")
def set_bank_account(code):
    _, err = _verify_pin_or_error(code)
    if err is not None:
        return err

    body = request.get_json(silent=True) or {}
    raw = body.get("bank_account")
    if not isinstance(raw, str) or not raw.strip() or len(raw.strip()) > 100:
        return _error("계좌번호를 1~100자로 적어 주세요.", 400)

    result = db.update_bank_account(code, raw.strip())
    if result is None:
        return _error("없는 모임입니다.", 404)
    return jsonify(result)


@bp.patch("/api/meetings/<code>/payments")
def set_payment(code):
    _, err = _verify_pin_or_error(code)
    if err is not None:
        return err

    body = request.get_json(silent=True) or {}
    name = body.get("name")
    paid = body.get("paid")
    if not isinstance(name, str) or not name.strip():
        return _error("이름을 적어 주세요.", 400)
    if not isinstance(paid, bool):
        return _error("paid는 true 또는 false여야 합니다.", 400)

    try:
        result = db.update_payment_status(code, name.strip(), paid)
    except db.InvalidSettlement as e:
        return _error(str(e), 400)

    if result is None:
        return _error("없는 모임입니다.", 404)
    if result is False:
        return _error("아직 등록된 정산이 없습니다.", 404)
    return jsonify(result)
