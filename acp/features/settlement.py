"""정산 계산. AI가 정리한 지출을 받아 이름을 검사하고 금액을 계산한다.

- 1인당 금액은 1원 단위로 올린다. 소수를 쓰지 않고 정수로만 계산한다.
- 총무가 모두 결제한 것으로 본다. 그래서 총무의 paid는 true다.
- 돌려주는 모양은 ../contract/settlement.json과 같다.

눈으로 확인하기: acp 폴더에서 python -m features.settlement
workspace/에 meeting.json과 expenses.json이 둘 다 있으면 그것을, 둘 다 없으면 예시 모임을 계산한다.
하나만 있으면 계산하지 않고 없는 파일을 알린다. 계산하지 못하면 종료 코드 1로 끝난다.
"""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKSPACE = ROOT / "workspace"
EXAMPLE = ROOT.parent / "contract" / "settlement.json"


class SettlementError(Exception):
    """계산하면 안 되는 입력. 메시지는 화면에 그대로 보여 준다."""


def per_person(total, count):
    """1인당 금액. 나누어떨어지지 않으면 1원 단위로 올린다."""
    return -(-total // count)


def check_meeting(meeting):
    """참여자 명단을 돌려준다. 명단이나 총무가 이상하면 SettlementError."""
    names = meeting.get("participants") if isinstance(meeting, dict) else None
    if not isinstance(names, list) or not names or not all(isinstance(n, str) and n for n in names):
        raise SettlementError("모임의 참여자 명단이 없습니다.")
    if len(set(names)) != len(names):
        raise SettlementError("참여자 명단에 같은 이름이 있습니다.")
    if meeting.get("organizer") not in names:
        raise SettlementError("총무가 참여자 명단에 없습니다.")
    return names


def _check_expense(expense, names):
    if not isinstance(expense, dict):
        raise SettlementError("지출의 모양이 올바르지 않습니다.")
    item = expense.get("item")
    if not isinstance(item, str) or not item.strip():
        raise SettlementError("사용처가 비어 있습니다.")
    item = item.strip()
    total = expense.get("total_amount")
    if not isinstance(total, int) or isinstance(total, bool) or total <= 0:
        raise SettlementError(f"{item}: 금액은 1원 이상의 정수여야 합니다.")
    targets = expense.get("targets")
    if not isinstance(targets, list) or not targets:
        raise SettlementError(f"{item}: 참여자가 한 명도 없습니다.")
    unknown = [str(t) for t in targets if t not in names]
    if unknown:
        raise SettlementError(f"{item}: 명단에 없는 이름입니다: {', '.join(unknown)}")
    if len(set(targets)) != len(targets):
        raise SettlementError(f"{item}: 같은 참여자가 두 번 들어 있습니다.")
    return item, total, targets


def settle(meeting, expenses):
    """모임과 지출 목록을 받아 정산 결과를 돌려준다. 입력이 틀리면 SettlementError."""
    names = check_meeting(meeting)
    if not isinstance(expenses, list) or not expenses:
        raise SettlementError("지출이 없습니다.")
    dues = {name: 0 for name in names}
    rows = []
    for expense in expenses:
        item, total, targets = _check_expense(expense, names)
        amount = per_person(total, len(targets))
        for name in targets:
            dues[name] += amount
        rows.append({"item": item, "total_amount": total, "targets": list(targets), "per_person_amount": amount})
    result = {key: meeting.get(key) for key in
              ("meeting_code", "title", "confirmed_time", "confirmed_place", "organizer")}
    result["participants"] = list(names)
    result["expenses"] = rows
    result["member_summary"] = [
        {"name": name, "total_due": due, "paid": name == meeting["organizer"]} for name, due in dues.items()]
    totals(result)   # 개인별 합계와 지출별 합계가 맞는지 다시 확인한다
    return result


def totals(settlement):
    """화면에 보일 합계. 개인별 합계와 지출별 합계가 다르면 SettlementError."""
    charged = sum(e["per_person_amount"] * len(e["targets"]) for e in settlement["expenses"])
    members = settlement["member_summary"]
    if sum(m["total_due"] for m in members) != charged:
        raise SettlementError("개인별 금액의 합이 지출의 합과 다릅니다.")
    return {
        "charged": charged,   # 개인별 금액의 합
        # 총무가 받을 돈. 총무 본인의 몫은 뺀다
        "to_collect": sum(m["total_due"] for m in members if m["name"] != settlement["organizer"]),
    }


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _load_workspace(path):
    try:
        return _load(path)
    except (OSError, ValueError):
        raise SettlementError(f"{path.name}을 읽지 못했습니다. 파일의 모양이 올바르지 않습니다.")


def table(workspace):
    """화면의 정산표. 작업 폴더의 파일을 읽을 때마다 새로 계산한다.

    state: "no_meeting"(모임 없음), "no_expenses"(지출 없음), "error"(계산하지 못함), "ready"(계산함)
    """
    meeting_file, expenses_file = workspace / "meeting.json", workspace / "expenses.json"
    if not meeting_file.is_file():
        return {"state": "no_meeting"}
    try:
        meeting = _load_workspace(meeting_file)
        names = check_meeting(meeting)
        expenses = _load_workspace(expenses_file) if expenses_file.is_file() else []
        if expenses == []:
            return {"state": "no_expenses", "title": meeting.get("title"), "organizer": meeting["organizer"],
                    "participants": names}
        result = settle(meeting, expenses)
        return {"state": "ready", "settlement": result, "totals": totals(result)}
    except SettlementError as error:
        return {"state": "error", "message": str(error)}


def main(workspace=WORKSPACE):
    """계산 결과를 출력하고 종료 코드를 돌려준다. 0은 계산함, 1은 계산하지 못함."""
    meeting_file, expenses_file = workspace / "meeting.json", workspace / "expenses.json"
    missing = [f.name for f in (meeting_file, expenses_file) if not f.is_file()]
    if len(missing) == 1:   # 예시를 보여 주면 실제 정산으로 오해할 수 있다
        print(f"계산하지 못했습니다: workspace에 {missing[0]} 파일이 없습니다.")
        return 1
    try:
        if not missing:
            print("workspace의 모임과 지출을 계산합니다.")
            meeting, expenses = _load(meeting_file), _load(expenses_file)
        else:
            print("예시 모임을 계산합니다. 실제 정산이 아닙니다.")
            meeting = _load(EXAMPLE)
            expenses = meeting["expenses"]
        result = settle(meeting, expenses)
    except (OSError, ValueError, SettlementError) as error:
        print(f"계산하지 못했습니다: {error}")
        return 1
    print(f"\n[{result['title']}]")
    for e in result["expenses"]:
        print(f"- {e['item']}: {e['total_amount']:,}원, {len(e['targets'])}명, 1인당 {e['per_person_amount']:,}원")
    print("\n[낼 돈]")
    for m in result["member_summary"]:
        note = " (총무, 보내지 않음)" if m["name"] == result["organizer"] else ""
        print(f"- {m['name']}: {m['total_due']:,}원{note}")
    total = totals(result)
    print(f"\n합계 {total['charged']:,}원, 총무가 받을 돈 {total['to_collect']:,}원")
    return 0


if __name__ == "__main__":
    sys.exit(main())
