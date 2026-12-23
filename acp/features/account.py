"""채팅으로 총무 계좌번호 저장하기. 총무의 말에서 계좌번호를 찾는다.

계좌번호는 개인정보라서 AI에게 보내지 않는다. dashboard.py가 엔진에 보내기 전에 이 파일로 먼저 보고,
계좌번호가 든 말이면 엔진 대신 화면의 확인 카드로 보낸다. 대화 기록과 작업 폴더에도 남기지 않는다.
총무가 카드에서 PIN을 넣고 "저장"을 눌러야 web_link.py가 웹에 보낸다.
"""

import re

MAX_LENGTH = 100   # ../contract/API.md의 약속
# 숫자 8자리 이상. 사이에 하이픈이나 빈칸을 하나씩 넣어도 된다. 뒤에 "원"이나 "만"이 오면 금액이다.
NUMBER = re.compile(r"(?<![\d,])\d(?:[ -]?\d){7,}(?![\d,]|\s*[원만])")
BANK = re.compile(r"(?:[가-힣A-Za-z]*(?:은행|뱅크|금고|증권)|농협|국민|신한|우리|하나|기업|수협|신협|우체국|토스|카카오|케이|부산|경남|대구|광주|전북|제주|SC제일|씨티|KB|NH|IBK)", re.I)
DATE = re.compile(r"20\d\d-\d{1,2}-\d{1,2}(?![\d-])")
# "계좌 등록할게"처럼 번호 없이 저장해 달라는 말
WANT = re.compile(r"계좌(?:\s*번호)?(?:를|을|도)?\s*(?:좀\s*)?(?:등록|저장|추가|입력|변경|수정|바꾸|바꿔|바꿀|넣)")


def find(text):
    """계좌번호를 저장하려는 말이면 카드에 채울 글(번호가 없으면 ""), 아니면 None을 돌려준다."""
    text = DATE.sub("", text)
    match = NUMBER.search(text)
    if match:
        before, after = BANK.findall(text[:match.start()]), BANK.findall(text[match.end():])
        bank = before[-1] if before else after[0] if after else ""
        if bank or "계좌" in text or match.group() == text.strip():   # 번호만 적어도 AI에게 보내지 않는다
            return f"{bank} {match.group()}".strip()
    return "" if WANT.search(text) else None


def check(value):
    """저장할 계좌번호를 다듬어 돌려준다. 잘못됐으면 ValueError."""
    value = value.strip() if isinstance(value, str) else ""
    if not value:
        raise ValueError("계좌번호를 적어 주세요.")
    if len(value) > MAX_LENGTH:
        raise ValueError(f"계좌번호는 {MAX_LENGTH}자까지 적을 수 있습니다.")
    if not re.search(r"\d", value):
        raise ValueError("계좌번호에 숫자가 없습니다.")
    return value
