# 두 서비스가 함께 지키는 약속

두 사람이 합의한 뒤에만 고칩니다. 고치면 예시 JSON도 함께 고칩니다.

- [meeting-export.json](meeting-export.json): 언제봐가 내보내는 모양
- [settlement.json](settlement.json): 총무 비서가 돌려주는 모양

## 요청

| 요청 | 하는 일 | PIN |
| --- | --- | --- |
| `POST /api/meetings` | 모임을 만들고 코드와 PIN 발급 | 없음 |
| `GET /api/meetings/:code` | 모임과 투표 결과 보기 | 없음 |
| `POST /api/meetings/:code/participants` | 닉네임으로 참여하고 참여 번호 받기 | 없음 |
| `POST /api/meetings/:code/time-slots` | 후보 시간 추가. 참여 번호 필요 | 없음 |
| `PUT /api/meetings/:code/votes` | 내 시간 투표 저장. 참여 번호 필요 | 없음 |
| `POST /api/meetings/:code/places` | 후보 장소 추가. 참여 번호 필요 | 없음 |
| `PUT /api/meetings/:code/place-votes` | 내 장소 투표 저장. 참여 번호 필요 | 없음 |
| `POST /api/meetings/:code/confirm` | 시간과 장소 확정 | 필요 |
| `GET /api/meetings/:code/export` | 결과 JSON 내보내기 | 필요 |
| `POST /api/meetings/:code/settlement` | 정산 결과 받기 | 필요 |
| `GET /api/meetings/:code/settlement?name=` | 내 정산 보기 | 없음 |
| `PATCH /api/meetings/:code/payments` | 입금 상태 바꾸기 | 필요 |

PIN은 `X-Meeting-Pin` 헤더로 보냅니다. 입금 상태는 `{"name": "지연", "paid": true}`로 보냅니다.

## 값

| 칸 | 규칙 |
| --- | --- |
| 금액 | 쉼표 없는 정수(원) |
| `confirmed_time` | `YYYY-MM-DD HH:MM`, 한국 시간 |
| `targets`, `member_summary`의 이름 | `participants`에 있는 이름만 |
| `per_person_amount` | 총금액 ÷ 인원, 1원 단위 올림 |
| `organizer` | 총무. 전액 결제한 것으로 보고 `paid`는 `true` |

PIN과 계좌번호는 JSON에 넣지 않습니다.

## 오류

오류는 `{"error": "설명"}`으로 돌려줍니다.

| 코드 | 뜻 |
| --- | --- |
| 400 | 값이 빠졌거나 명단에 없는 이름, 맞지 않는 금액 |
| 403 | PIN이나 참여 번호가 틀림 |
| 404 | 없는 모임 |
| 409 | 이미 있는 닉네임이거나 확정된 뒤의 투표 |
| 429 | PIN을 5번 틀려 10분 동안 막힘 |
