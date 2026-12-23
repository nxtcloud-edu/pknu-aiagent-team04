# nice_meet

약속 전에는 여러 명이 웹에서 시간과 장소를 정하고, 약속 후에는 총무가 AI 에이전트에게 말로 부탁해 정산과 공지를 끝내는 모임 플랫폼입니다.

부경대학교 AI 에이전트 심화교육 4팀의 저장소입니다.

| nice_meet 웹 | 총무 비서 |
| --- | --- |
| <img src="발표/캡처/readme-web.png" alt="동아리 송년회의 시간 투표 화면. 모두 되는 시간이 맨 위에 있습니다" width="205"> | <img src="발표/캡처/readme-acp.png" alt="채팅으로 지출을 말하면 옆의 정산표에 낼 돈이 나오는 화면" width="580"> |

서비스는 두 개입니다. 중심은 3티어 서비스 "nice_meet 웹"(`3tier/`)이고, ACP 서비스 "총무 비서"(`acp/`)가 정산을 맡아 이어집니다.

| | nice_meet 웹 | 총무 비서 |
| --- | --- | --- |
| 구조 | 3티어, 클라우드(AWS) | ACP, 총무의 PC |
| 쓰는 사람 | 모임 사람 모두 | 총무 한 명 |
| 하는 일 | 시간·장소 투표, 정산 현황, 입금 상태 | 말로 한 지출을 정산표와 공지문으로 정리 |
| 서비스 주소 | [nice_meet 열기](http://pknu-aiagent-16-s3.s3-website-us-east-1.amazonaws.com) | `http://127.0.0.1:8765` (앱을 켠 PC에서만) |
| 설명 페이지 | [nice_meet 웹 소개](http://pknu-aiagent-09-nice-meet.s3-website-us-east-1.amazonaws.com/3tier/) | [총무 비서 소개](http://pknu-aiagent-09-nice-meet.s3-website-us-east-1.amazonaws.com/acp/) |

두 서비스를 한 번에 보려면 [합친 설명 페이지](http://pknu-aiagent-09-nice-meet.s3-website-us-east-1.amazonaws.com)를 엽니다.

> 완성하고 확인한 기능에 체크합니다.

## 기능

**nice_meet 웹**

- [x] 모임 만들기, 초대 링크, 총무 PIN
- [x] 시간 투표와 장소 투표
- [x] 확정하고 결과 내보내기(API)
- [x] 내 정산 보기
- [x] 총무의 입금 체크

**총무 비서**

- [x] "모임 불러오기" 버튼으로 확정한 모임 가져오기
- [x] 말로 지출과 예외 인원 넣기
- [x] Python으로 정산하고 검증하기
- [x] 공지문 `notice.html` 만들기
- [x] "nice_meet 웹으로 보내기" 버튼으로 정산 결과 자동 전송하기
- [x] 채팅으로 입금 상태 바꾸기
- [x] 채팅으로 총무 계좌번호 저장하기

## 두 서비스가 이어지는 방법

1. nice_meet 웹에서 시간과 장소를 확정합니다.
2. 총무 비서에서 "모임 불러오기"를 누르고 지출을 말합니다.
3. Claude가 말을 해석하고, 금액은 Python 코드가 계산합니다.
4. 총무가 확인하고 "nice_meet 웹으로 보내기"를 누르면 정산 결과가 웹으로 전송됩니다.

주고받는 형식은 [contract/API.md](contract/API.md)에 있습니다.

## 처음 보는 사람이 읽을 순서

1. [계획/계획서.md](계획/계획서.md)에서 무엇을 왜 만드는지 봅니다.
2. [contract/API.md](contract/API.md)에서 두 서비스가 주고받는 형식을 봅니다.
3. 맡은 폴더로 갑니다. 총무 비서는 [acp/README.md](acp/README.md)부터 읽습니다.

## 과제에서 남길 것

| 남길 것 | 있는 곳 |
| --- | --- |
| 계획서 | [계획/계획서.md](계획/계획서.md) |
| 작업 일지 | [기록/일지/](기록/일지/) |
| 변경 기록 | [기록/변경.md](기록/변경.md) |
| 발표 자료와 캡처 | [발표/](발표/) |
| 서비스 1. nice_meet 웹 (3티어) | [3tier/](3tier/) |
| 서비스 2. 총무 비서 (ACP) | [acp/](acp/) |
| 설명 페이지 2개와 합친 페이지 | [pages/3tier/](pages/3tier/), [pages/acp/](pages/acp/), [pages/index.html](pages/index.html) |

## 폴더 구조

수업에서 남길 문서는 맨 위에 두고, 코드는 서비스별로 나눴습니다. 이시연은 `3tier/`, 박유진은 `acp/`에서 일합니다. 총무 비서는 수업 예제 [acp-starter](https://github.com/nxtcloud-edu/acp-starter)에서 시작했습니다.

```text
nice_meet (저장소 pknu-aiagent-team04)
│
│  [수업에서 남길 문서 (함께)]
├─ 계획/
│  └─ 계획서.md                           무엇을 왜, 어떻게 만드는지
├─ 기록/
│  ├─ 변경.md                             고친 것과 바뀐 계획
│  └─ 일지/                               날짜-이름.md로 쓰는 일지. _틀.md를 복사
├─ 발표/
│  ├─ README.md                           발표 폴더 쓰는 방법
│  ├─ 발표구성.md                         발표에서 이야기할 내용과 시연 순서
│  └─ nice_meet_발표.pptx, .pdf           발표 자료 (12장, 메모에 대본)
├─ 안내/                                  강사님이 주신 안내
│  ├─ 최종과제.md                         남길 것과 발표에서 이야기할 것
│  └─ 코딩_에이전트와_일하기.md           코딩 에이전트에게 맡기는 방법
│
│  [서비스 1. nice_meet 웹 (3티어, 담당 이시연)]
├─ 3tier/
│  ├─ web/                                화면
│  │  ├─ index.html                       첫 화면
│  │  ├─ style.css                        화면 모양
│  │  └─ js/
│  │     ├─ api.js                        서버 API 부르기
│  │     ├─ meeting.js                    모임 만들기와 참여
│  │     ├─ vote.js                       시간·장소 투표
│  │     ├─ settlement.js                 내 정산 보기
│  │     └─ admin.js                      총무 관리 화면
│  ├─ server/                             서버
│  │  ├─ app.py                           서버 시작
│  │  ├─ db.py                            DB 연결
│  │  ├─ requirements.txt                 필요한 패키지
│  │  ├─ .env.example                     설정값 예시
│  │  ├─ routes/
│  │  │  ├─ __init__.py                   폴더 표시 파일
│  │  │  ├─ meetings.py                   모임 만들기, 보기, 참여
│  │  │  ├─ votes.py                      시간·장소 투표
│  │  │  └─ settlements.py                정산, 입금 체크
│  │  └─ tests/
│  │     ├─ test_settlements.py           정산 테스트
│  │     └─ test_votes.py                 투표 테스트
│  └─ db/                                 DB
│     └─ schema.sql                       DB 테이블
│
│  [서비스 2. 총무 비서 (ACP, 담당 박유진). 예제 acp-starter에서 시작]
├─ acp/
│  ├─ features/                           우리가 더하는 기능
│  │  ├─ __init__.py                      폴더 표시 파일
│  │  ├─ settlement.py                    정산 계산
│  │  ├─ notice.py                        공지문 만들기
│  │  ├─ account.py                       채팅에 적은 계좌번호 찾기
│  │  ├─ payments.py                      채팅으로 말한 입금 상태 검사
│  │  └─ web_link.py                      모임 불러오기, 정산, 입금 상태, 계좌번호 보내기
│  ├─ dashboard.py                        앱 서버. 이 파일로 실행합니다
│  ├─ app/
│  │  └─ static/                          앱 화면 (index.html, style.css, app.js)
│  ├─ custom/
│  │  ├─ brand.json                       앱 이름, 한 줄 소개, 색
│  │  ├─ 업무.md                          엔진에게 알리는 업무 규칙
│  │  └─ rules.py                         허락 규칙
│  ├─ engines/                            엔진 연결 (Claude 등). 안전 설정은 바꾸지 않습니다
│  ├─ conversations.py                    대화 기록 저장
│  ├─ custom_loader.py                    custom/ 폴더 읽기
│  ├─ login.py                            터미널 로그인
│  ├─ tests/                              가짜 엔진으로 도는 테스트
│  ├─ workspace/                          엔진이 일하는 폴더. 안의 파일은 올리지 않습니다
│  ├─ README.md                           앱 설명: 준비, 로그인, 구조, API
│  ├─ AGENTS.md                           앱을 고치는 코딩 에이전트용 안내
│  ├─ CLAUDE.md                           AGENTS.md를 읽게 하는 파일
│  ├─ GOTCHAS.md                          예제를 만들며 겪은 문제와 해결
│  └─ .gitignore                          앱에서 올리지 않을 파일
│
│  [설명 페이지]
├─ pages/
│  ├─ index.html                          두 서비스를 합친 소개
│  ├─ 3tier/                              nice_meet 웹 소개, 담당 이시연
│  └─ acp/                                총무 비서 소개, 담당 박유진
│
│  [함께 쓰는 약속과 설정]
├─ contract/
│  ├─ API.md                              주고받는 API와 값의 규칙
│  ├─ meeting-export.json                 nice_meet 웹이 내보내는 예시
│  └─ settlement.json                     총무 비서가 돌려주는 예시
├─ .github/
│  ├─ ISSUE_TEMPLATE/                     이슈 양식 2개
│  └─ pull_request_template.md            PR 양식
├─ README.md                              프로젝트 소개
├─ CONTRIBUTING.md                        브랜치, 커밋, PR 규칙
├─ AGENTS.md                              코딩 에이전트가 읽는 팀 규칙
├─ CLAUDE.md                              AGENTS.md를 읽게 하는 파일
├─ LICENSE                                MIT 라이선스
├─ .gitignore                             올리지 않을 파일 목록
└─ .gitattributes                         줄바꿈 설정
```

`.homes/`(로그인 정보), `conversations/`(대화 기록), `.env`(비밀 설정)는 PC에만 두고 올리지 않습니다.

## 실행

**nice_meet 웹** (Python 3.10 이상)

터미널 두 개를 엽니다. 첫 번째 터미널에서 서버를 켭니다.

```sh
cd 3tier/server
pip install -r requirements.txt
python app.py
```

두 번째 터미널에서 화면을 켭니다.

```sh
cd 3tier/web
python -m http.server 5500
```

브라우저에서 `http://127.0.0.1:5500`을 엽니다. 바꿀 수 있는 설정값은 [3tier/server/.env.example](3tier/server/.env.example)에 있습니다.

**총무 비서** (Python 3.10 이상, Node.js, Claude Code, Claude Pro·Max 구독 필요)

```sh
cd acp
python dashboard.py
```

브라우저에서 `http://127.0.0.1:8765`가 열립니다. 오른쪽 위 "설정"을 열고 claude 카드에서 "로그인"을 누르고 화면에 나온 코드를 넣은 뒤 "연결"을 누릅니다. 끝낼 때는 Ctrl+C를 누릅니다.

배포한 nice_meet 웹과 이어 쓰려면 앱을 켜기 전에 `acp/`에서 서버 주소를 한 번 적어 둡니다. 적지 않으면 내 PC에서 켠 서버를 찾습니다.

```sh
echo "NICE_MEET_API=http://3.86.116.43" >> .env
```

"모임 불러오기"를 누르고 nice_meet 웹의 모임 코드와 총무 PIN을 넣으면 참여자 명단을 가져옵니다(웹 서버가 켜져 있어야 합니다). 쓴 돈을 채팅으로 말하면 옆에 정산표가 나오고, "공지문 보기"로 채팅방에 올릴 글을 복사합니다.

## 팀

| 이름 | 맡은 일 |
| --- | --- |
| 이시연 | nice_meet 웹, 설명 페이지 1 |
| 박유진 | 총무 비서, 설명 페이지 2 |

함께 일하는 규칙은 [CONTRIBUTING.md](CONTRIBUTING.md)에 있습니다.

## 라이선스

[MIT License](LICENSE)
