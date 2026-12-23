"""채팅으로 입금 상태 바꾸기. 엔진이 총무의 말에서 찾아 쓴 workspace/payments.json을 검사한다.

payments.json은 "바꿔 달라는 부탁"이다. 이 파일만으로는 아무것도 바뀌지 않는다.
총무가 화면의 확인 카드에서 PIN을 넣고 "바꾸기"를 눌러야 web_link.py가 웹에 보낸다. 다 보내거나 취소하면 앱이 파일을 지운다.
실제 계좌에 돈이 들어왔는지는 확인하지 않는다.
"""

import json

from features import settlement

FILE_NAME = "payments.json"


def _check(changes, meeting):
    """바꿀 목록을 [{"name", "paid"}]로 돌려준다. 잘못됐으면 SettlementError."""
    names = settlement.check_meeting(meeting)
    if not isinstance(changes, list) or not all(isinstance(c, dict) for c in changes):
        raise settlement.SettlementError("입금 상태의 모양이 올바르지 않습니다.")
    seen = []
    for change in changes:
        name = change.get("name")
        if name not in names:
            raise settlement.SettlementError(f"명단에 없는 이름입니다: {name}")
        if name == meeting["organizer"]:
            raise settlement.SettlementError(f"{name}: 총무 본인은 입금 대상이 아닙니다.")
        if name in seen:
            raise settlement.SettlementError(f"같은 이름이 두 번 들어 있습니다: {name}")
        if not isinstance(change.get("paid"), bool):
            raise settlement.SettlementError(f"{name}: 입금 완료인지 미입금인지 알 수 없습니다.")
        seen.append(name)
    return [{"name": c["name"], "paid": c["paid"]} for c in changes]


def pending(workspace):
    """총무의 확인을 기다리는 입금 상태.

    state: "none"(없음), "error"(잘못된 내용. message에 까닭), "ready"(meeting_code, title, changes)
    """
    path, meeting_file = workspace / FILE_NAME, workspace / "meeting.json"
    if not path.is_file():
        return {"state": "none"}
    try:
        changes = json.loads(path.read_text(encoding="utf-8"))
        if changes == []:
            return {"state": "none"}
        if not meeting_file.is_file():
            return {"state": "error", "message": "모임 정보가 없습니다. 먼저 모임을 불러오세요."}
        meeting = json.loads(meeting_file.read_text(encoding="utf-8"))
        return {"state": "ready", "changes": _check(changes, meeting),
                "meeting_code": meeting.get("meeting_code"), "title": meeting.get("title")}
    except settlement.SettlementError as error:
        return {"state": "error", "message": str(error)}
    except (OSError, ValueError):
        return {"state": "error", "message": "입금 상태 파일을 읽지 못했습니다. 채팅으로 다시 말해 주세요."}


def keep(workspace, changes):
    """아직 바꾸지 못한 사람만 남긴다. 남은 사람이 없으면 파일을 지운다."""
    path = workspace / FILE_NAME
    if not changes:
        path.unlink(missing_ok=True)
        return
    draft = path.with_suffix(".tmp")
    draft.write_text(json.dumps(changes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    draft.replace(path)


def label(change):
    """화면과 대화 기록에 보일 글. 예: "지연 입금 완료"."""
    return f"{change['name']} {'입금 완료' if change['paid'] else '미입금'}"
