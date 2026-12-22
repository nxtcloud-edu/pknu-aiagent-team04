-- nice_meet 웹 DB 표. 1단계: 모임 만들기, 닉네임 참여.
-- 지금은 SQLite로 돌립니다. MySQL로 옮길 때는 AUTOINCREMENT를 AUTO_INCREMENT로 바꿉니다.
-- 나머지 표(time_slots 등)는 계획/계획서.md의 "DB 테이블"을 보고 다음 단계에서 더합니다.

CREATE TABLE IF NOT EXISTS meetings (
    code        VARCHAR(12) PRIMARY KEY,
    title       VARCHAR(100) NOT NULL,
    pin_hash    VARCHAR(255) NOT NULL,
    organizer   VARCHAR(30) NOT NULL,
    created_at  VARCHAR(19) NOT NULL
);

CREATE TABLE IF NOT EXISTS participants (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_code  VARCHAR(12) NOT NULL,
    nickname      VARCHAR(30) NOT NULL,
    UNIQUE (meeting_code, nickname),
    FOREIGN KEY (meeting_code) REFERENCES meetings (code)
);
