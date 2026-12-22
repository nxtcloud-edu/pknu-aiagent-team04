-- nice_meet 웹 DB 표.
-- 지금은 SQLite로 돌립니다. MySQL로 옮길 때는 AUTOINCREMENT를 AUTO_INCREMENT로 바꿉니다.

CREATE TABLE IF NOT EXISTS meetings (
    code            VARCHAR(12) PRIMARY KEY,
    title           VARCHAR(100) NOT NULL,
    pin_hash        VARCHAR(255) NOT NULL,
    organizer       VARCHAR(30) NOT NULL,
    confirmed_time  VARCHAR(30),
    created_at      VARCHAR(19) NOT NULL
);

CREATE TABLE IF NOT EXISTS participants (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_code  VARCHAR(12) NOT NULL,
    nickname      VARCHAR(30) NOT NULL,
    UNIQUE (meeting_code, nickname),
    FOREIGN KEY (meeting_code) REFERENCES meetings (code)
);

CREATE TABLE IF NOT EXISTS time_slots (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_code  VARCHAR(12) NOT NULL,
    slot_label    VARCHAR(50) NOT NULL,
    created_at    VARCHAR(19) NOT NULL,
    UNIQUE (meeting_code, slot_label),
    FOREIGN KEY (meeting_code) REFERENCES meetings (code)
);

CREATE TABLE IF NOT EXISTS time_votes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    slot_id         INTEGER NOT NULL,
    participant_id  INTEGER NOT NULL,
    available       INTEGER NOT NULL CHECK (available IN (0, 1)),
    updated_at      VARCHAR(19) NOT NULL,
    UNIQUE (slot_id, participant_id),
    FOREIGN KEY (slot_id) REFERENCES time_slots (id) ON DELETE CASCADE,
    FOREIGN KEY (participant_id) REFERENCES participants (id) ON DELETE CASCADE
);
