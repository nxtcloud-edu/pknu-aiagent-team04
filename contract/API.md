# 두 서비스가 함께 지키는 약속

두 사람이 합의한 뒤에만 고칩니다. 고치면 예시 JSON도 함께 고칩니다.

- [meeting-export.json](meeting-export.json): when_meet가 내보내는 모양
- [settlement.json](settlement.json): 총무 비서가 돌려주는 모양

## 요청

| 요청 | 하는 일 | PIN |
| --- | --- | --- |
| `POST /api/meetings` | 모임을 만들고 코드와 PIN 발급 | 없음 |
| `GET /api/meetings/:code` | 모임과 투표 결과 보기 | 없음 |
| `POST /api/meetings/:code/participants` | 닉네임으로 참여하고 참여 번호와 참여 토큰 받기 | 없음 |
| `POST /api/meetings/:code/time-slots` | 후보 시간 추가. 참여 토큰 필요 | 없음 |
| `PUT /api/meetings/:code/votes` | 내 시간 투표 저장. 참여 토큰 필요 | 없음 |
| `POST /api/meetings/:code/places` | 후보 장소 추가. 참여 토큰 필요 | 없음 |
| `PUT /api/meetings/:code/place-votes` | 내 장소 투표 저장. 참여 토큰 필요 | 없음 |
| `POST /api/meetings/:code/confirm` | 시간과 장소 확정 | 필요 |
| `GET /api/meetings/:code/export` | 결과 JSON 내보내기 | 필요 |
| `POST /api/meetings/:code/settlement` | 정산 결과 받기 | 필요 |
| `GET /api/meetings/:code/settlement?name=` | 내 정산 보기 | 없음 |
| `PATCH /api/meetings/:code/payments` | 입금 상태 바꾸기 | 필요 |
| `PATCH /api/meetings/:code/bank-account` | 입금 계좌번호 저장. 정산 등록 전에도 가능 | 필요 |

PIN은 `X-Meeting-Pin` 헤더로 보냅니다. 입금 상태는 `{"name": "지연", "paid": true}`로 보냅니다.

## 참여 토큰

참여 토큰(`participant_token`)은 서버가 참여자마다 무작위로 만든 문자열(`secrets.token_urlsafe(16)`)입니다. 참여 번호(`participant_id`)는 순서대로 매겨져 추측할 수 있으므로, 본인 확인에는 토큰만 씁니다.

- 받는 곳: `POST /api/meetings`와 `POST /api/meetings/:code/participants`의 응답. 응답에는 `participant_id`도 함께 들어 있습니다.
  - `POST /api/meetings` 응답: `{"meeting_code": "...", "pin": "...", "participant_id": 1, "participant_token": "..."}` (201)
  - `POST /api/meetings/:code/participants` 응답: `{"participant_id": 2, "participant_token": "...", "nickname": "..."}` (201)
- 보내는 곳: `time-slots`, `votes`, `places`, `place-votes` 요청의 본문에 `"participant_token": "..."`을 넣습니다. 예전의 `participant_id`는 보내지 않습니다.
- 검증: 토큰은 1~64자 문자열이어야 합니다. 빠졌거나, 문자열이 아니거나, 이 모임의 참여자 토큰과 다르면 403입니다. 다른 모임의 토큰도 403입니다.
- 토큰은 `GET /api/meetings/:code`, 내보내기 JSON, 정산 JSON에 넣지 않습니다.

## 계좌번호 저장

`PATCH /api/meetings/:code/bank-account`

- 헤더: `X-Meeting-Pin` (PIN 확인은 서버에서 합니다)
- 본문: `{"bank_account": "카카오뱅크 3333-01-1234567"}`. 앞뒤 공백을 지운 뒤 1~100자여야 합니다.
- 응답(200): `{"meeting_code": "abc123", "bank_account": "카카오뱅크 3333-01-1234567"}`
- 오류: 계좌번호가 비었거나 문자열이 아니거나 100자를 넘으면 400, PIN이 틀리면 403, 없는 모임이면 404, PIN을 5번 틀려 막혔으면 429입니다.
- 저장한 계좌번호는 `GET /api/meetings/:code`의 `bank_account`와 `GET /api/meetings/:code/settlement`의 `bank_account`로 돌아옵니다. `POST /api/meetings/:code/settlement`에 `bank_account`를 함께 보내도 같은 칸에 저장됩니다.

## 값

| 칸 | 규칙 |
| --- | --- |
| 금액 | 쉼표 없는 정수(원) |
| `confirmed_time` | `YYYY-MM-DD HH:MM`, 한국 시간 |
| `targets`, `member_summary`의 이름 | `participants`에 있는 이름만 |
| `per_person_amount` | 총금액 ÷ 인원, 1원 단위 올림 |
| `organizer` | 총무. 전액 결제한 것으로 보고 `paid`는 `true` |

PIN과 계좌번호는 내보내기/정산 예시 JSON(meeting-export.json, settlement.json)에 넣지 않습니다.

## 오류

오류는 `{"error": "설명"}`으로 돌려줍니다.

| 코드 | 뜻 |
| --- | --- |
| 400 | 값이 빠졌거나 명단에 없는 이름, 맞지 않는 금액, 비었거나 100자를 넘는 계좌번호 |
| 403 | PIN이나 참여 토큰이 틀림 |
| 404 | 없는 모임 |
| 409 | 이미 있는 닉네임이거나 확정된 뒤의 투표 |
| 429 | PIN을 5번 틀려 10분 동안 막힘 |