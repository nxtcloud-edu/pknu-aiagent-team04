"""nice_meet 웹과 잇는 곳. 확정한 모임을 가져와 workspace/meeting.json에 저장하고, 정산 결과, 입금 상태, 입금 계좌를 보낸다.

형식은 ../contract/API.md를 따른다.

- 웹 서버의 주소는 환경변수 NICE_MEET_API로 바꾼다(.env에 적어도 된다). 없으면 내 PC의 http://127.0.0.1:8080이다.
- PIN은 요청 헤더로만 보낸다. 주소, 파일, 대화, 오류 글에 넣지 않는다.
- 다른 모임으로 바꿀 때 앞 모임의 지출은 지우지 않고 workspace/이전모임-<코드>-<시각>/에 옮긴다.
- 보내는 정산은 ../contract/settlement.json의 모양이다. PIN과 계좌번호는 넣지 않는다. 계좌번호는 save_account로 따로 보낸다.
"""

import datetime
import http.client
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request
from urllib.parse import urlparse

from features import notice, payments, settlement

DEFAULT_API = "http://127.0.0.1:8080"
TIMEOUT_SECONDS = 5
MAX_BYTES = 1_000_000
CODE = re.compile(r"[A-Za-z0-9]{1,12}")
PIN = re.compile(r"[0-9]{4}")
PASS_STATUS = (400, 403, 404, 409, 429)   # 웹 서버가 까닭을 알려 주는 오류. 그대로 화면에 보인다
ARCHIVE = "이전모임"


class WebError(Exception):
    """웹과 주고받지 못한 까닭. 메시지는 화면에 그대로 보인다. status는 대시보드가 돌려줄 HTTP 코드다.

    unknown은 웹 서버가 약속한 오류 글 없이 돌려준 HTTP 코드다. 그 요청을 모르는 서버인지 볼 때 쓴다.
    """

    def __init__(self, message, status=502, unknown=None):
        super().__init__(message)
        self.status = status
        self.unknown = unknown


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """다른 주소로 넘기는 응답을 따라가지 않는다. 따라가면 PIN이 그 주소로 간다."""

    def redirect_request(self, *args):
        return None


def api_base():
    base = (os.environ.get("NICE_MEET_API") or DEFAULT_API).strip().rstrip("/")
    parts = urlparse(base)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise WebError("nice_meet 웹의 주소(NICE_MEET_API)가 올바르지 않습니다. http:// 또는 https://로 시작해야 합니다.", 500)
    return base


def _error_from(error, pin):
    """웹 서버가 돌려준 오류를 화면에 보일 글로 바꾼다."""
    if 300 <= error.code < 400:
        return WebError("웹 서버가 다른 주소로 넘기려고 해서 멈췄습니다. NICE_MEET_API의 주소를 확인하세요.")
    try:
        message = json.loads(error.read(MAX_BYTES))["error"]
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
        message = None
    if error.code in PASS_STATUS and isinstance(message, str) and message:
        return WebError(message.replace(pin, "****"), error.code)
    return WebError(f"웹 서버에서 오류가 났습니다({error.code}). nice_meet 웹 서버의 주소가 맞는지 확인하세요.",
                    unknown=error.code)


def _ask_web(method, code, path, pin, body=None):
    """웹 서버에 총무로서 요청하고 받은 JSON을 돌려준다."""
    if not CODE.fullmatch(code):
        raise WebError("모임 코드는 영문자와 숫자로 적어 주세요.", 400)
    if not PIN.fullmatch(pin):
        raise WebError("PIN은 숫자 4자리로 적어 주세요.", 400)
    headers, data = {"X-Meeting-Pin": pin}, None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(f"{api_base()}/api/meetings/{code}/{path}", data=data, headers=headers,
                                     method=method)
    opener = urllib.request.build_opener(_NoRedirect, urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            raw = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as error:
        with error:
            raise _error_from(error, pin) from None
    except (OSError, http.client.HTTPException):   # 서버가 꺼졌거나 늦거나 중간에 끊겼다
        raise WebError("nice_meet 웹 서버에 연결하지 못했습니다. 웹 서버가 켜져 있는지 확인하세요.") from None
    if len(raw) > MAX_BYTES:
        raise WebError("웹 서버의 응답이 너무 큽니다.")
    try:
        return json.loads(raw)
    except ValueError:
        raise WebError("웹 서버의 응답을 읽지 못했습니다. nice_meet 웹 서버의 주소가 맞는지 확인하세요.") from None


def fetch_meeting(code, pin):
    """웹에서 확정한 모임을 가져온다. 실패하면 WebError."""
    code, pin = str(code or "").strip(), str(pin or "").strip()
    return check_meeting(_ask_web("GET", code, "export", pin), code)


def send_settlement(result, pin):
    """settlement.settle()의 결과를 웹에 보내고, 웹에 같은 금액이 저장됐는지 본다. 실패하면 WebError.

    같은 모임에 다시 보내면 웹의 정산이 새 내용으로 바뀐다. 두 번 더해지지 않는다.
    """
    saved = _ask_web("POST", str(result["meeting_code"] or ""), "settlement", str(pin or "").strip(), result)
    try:
        dues = {m["name"]: m["total_due"] for m in saved["member_summary"]}
        same = saved["expenses"] == result["expenses"]
    except (KeyError, TypeError):
        raise WebError("보냈지만 웹 서버의 응답이 약속한 모양이 아닙니다. 웹의 정산 현황을 확인하세요.") from None
    if not same or dues != {m["name"]: m["total_due"] for m in result["member_summary"]}:
        raise WebError("보냈지만 웹에 저장된 금액이 정산표와 다릅니다. 웹의 정산 현황을 확인하고 다시 보내 주세요.")


def change_payment(code, change, pin):
    """한 사람의 입금 상태를 웹에서 바꾸고, 정말 바뀌었는지 본다. change는 {"name", "paid"}. 실패하면 WebError."""
    try:
        saved = _ask_web("PATCH", str(code or ""), "payments", str(pin or "").strip(), change)
    except WebError as error:
        if error.unknown in (404, 405):
            raise WebError("이 웹 서버에는 입금 상태를 바꾸는 기능이 아직 없습니다. 웹 서버를 최신 코드로 다시 켜 주세요.") from None
        if error.status == 404 and "정산" in str(error):
            raise WebError(f'{error} 먼저 정산표 아래의 "nice_meet 웹으로 보내기"를 눌러 주세요.', 404) from None
        raise
    try:
        paid = {m["name"]: m["paid"] for m in saved["member_summary"]}.get(change["name"])
    except (KeyError, TypeError):
        paid = None
    if paid is not change["paid"]:
        raise WebError("웹에서 입금 상태가 바뀌었는지 확인하지 못했습니다. 웹의 정산 현황을 확인하세요.")


def save_account(code, value, pin):
    """총무의 입금 계좌를 웹에 저장하고, 정말 저장됐는지 본다. 정산을 보내기 전에도 된다. 실패하면 WebError."""
    try:
        saved = _ask_web("PATCH", str(code or ""), "bank-account", str(pin or "").strip(), {"bank_account": value})
    except WebError as error:
        if error.unknown in (404, 405):
            raise WebError("이 웹 서버에는 계좌번호를 저장하는 기능이 아직 없습니다. 웹 서버를 최신 코드로 다시 켜 주세요.") from None
        raise
    if not isinstance(saved, dict) or saved.get("bank_account") != value:
        raise WebError("웹에 계좌번호가 저장됐는지 확인하지 못했습니다. 웹의 입금 계좌를 확인하세요.")


def check_meeting(data, code):
    """../contract/meeting-export.json의 모양인지 보고, 약속한 칸만 골라 돌려준다."""
    try:
        names = settlement.check_meeting(data)
    except settlement.SettlementError as error:
        raise WebError(f"받은 모임의 모양이 올바르지 않습니다. {error}") from None
    if data.get("meeting_code") != code:
        raise WebError("요청한 모임과 다른 모임이 왔습니다.")
    texts = ("meeting_code", "title", "confirmed_time", "confirmed_place", "organizer")
    missing = [key for key in texts if not isinstance(data.get(key), str) or not data[key].strip()]
    if missing:
        raise WebError(f"받은 모임의 모양이 올바르지 않습니다. 빠진 칸: {', '.join(missing)}")
    return {**{key: data[key] for key in texts}, "participants": list(names), "expenses": [], "member_summary": []}


def _read(path):
    """파일의 내용. 없으면 None, 읽지 못하면 빈 객체."""
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def compare(workspace, meeting):
    """지금 작업 폴더의 모임과 견준다. changed: 다른 모임으로 바뀐다, title: 지금 모임, expenses: 적어 둔 지출이 있다."""
    old = _read(workspace / "meeting.json")
    has_expenses = _read(workspace / "expenses.json") not in (None, [])   # 깨진 파일도 지출로 보고 보관한다
    old_code = old.get("meeting_code") if isinstance(old, dict) else None
    return {"changed": old_code != meeting["meeting_code"] and (old is not None or has_expenses),
            "title": old.get("title") if isinstance(old, dict) else None, "expenses": has_expenses}


def _archive(workspace):
    """앞 모임의 파일을 보관할 폴더를 만들고 모임 정보를 복사해 둔다."""
    old = _read(workspace / "meeting.json")
    code = old.get("meeting_code") if isinstance(old, dict) else None
    code = code if isinstance(code, str) and CODE.fullmatch(code) else "모름"
    folder = workspace / f"{ARCHIVE}-{code}-{datetime.datetime.now():%Y%m%d-%H%M%S-%f}"
    folder.mkdir()
    if (workspace / "meeting.json").is_file():
        shutil.copy2(workspace / "meeting.json", folder / "meeting.json")
    return folder


def save_meeting(workspace, meeting):
    """meeting.json을 바꾼다. 다른 모임이면 앞 모임의 지출을 보관한다. 보관한 폴더 이름(없으면 None)을 돌려준다.

    모임을 바꾸다 실패하면 지출을 제자리에 돌려놓고 OSError를 낸다. 공지문을 못 고친 것은 실패로 보지 않는다.
    """
    before = compare(workspace, meeting)
    expenses, temp = workspace / "expenses.json", workspace / "meeting.json.tmp"
    folder = None
    try:
        temp.write_text(json.dumps(meeting, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if before["changed"] and before["expenses"]:
            folder = _archive(workspace)
            expenses.replace(folder / expenses.name)
        elif before["changed"]:
            expenses.unlink(missing_ok=True)   # 빈 목록
        if before["changed"] or not (workspace / "meeting.json").is_file():
            payments.keep(workspace, [])   # 앞 모임에서 확인을 기다리던 입금 상태를 새 모임에 쓰지 않는다
        temp.replace(workspace / "meeting.json")
    except OSError:
        if folder and (folder / expenses.name).is_file():
            (folder / expenses.name).replace(expenses)
        temp.unlink(missing_ok=True)
        raise
    try:
        notice.save(workspace)   # 앞 모임의 공지문이 남지 않게 새로 쓰거나 지운다
    except OSError as error:   # 모임은 이미 저장했다. 공지문은 "공지문 보기"를 누를 때 다시 만든다
        print(f"옛 공지문이 남았을 수 있습니다: {error}", file=sys.stderr)
    return folder.name if folder else None
