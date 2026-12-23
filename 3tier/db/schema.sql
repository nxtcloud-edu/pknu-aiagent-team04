-- nice_meet 웹 DB 표
-- 지금은 SQLite로 돌립니다. MySQL로 옮길 때는 AUTOINCREMENT를 AUTO_INCREMENT로 바꿉니다.

CREATE TABLE IF NOT EXISTS meetings (
    code              VARCHAR(12) PRIMARY KEY,
    title             VARCHAR(100) NOT NULL,
    pin_hash          VARCHAR(255) NOT NULL,
    organizer         VARCHAR(30) NOT NULL,
    bank_account      VARCHAR(100),
    confirmed_time    VARCHAR(30),
    confirmed_place   VARCHAR(100),
    pin_fail_count    INTEGER NOT NULL DEFAULT 0,
    pin_locked_until  VARCHAR(19),
    created_at        VARCHAR(19) NOT NULL
);

CREATE TABLE IF NOT EXISTS participants (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_code  VARCHAR(12) NOT NULL,
    nickname      VARCHAR(30) NOT NULL,
    token         VARCHAR(64),
    UNIQUE (meeting_code, nickname),
    UNIQUE (token),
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

CREATE TABLE IF NOT EXISTS places (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_code  VARCHAR(12) NOT NULL,
    place_name    VARCHAR(100) NOT NULL,
    created_at    VARCHAR(19) NOT NULL,
    UNIQUE (meeting_code, place_name),
    FOREIGN KEY (meeting_code) REFERENCES meetings (code)
);

CREATE TABLE IF NOT EXISTS place_votes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    place_id        INTEGER NOT NULL,
    participant_id  INTEGER NOT NULL,
    updated_at      VARCHAR(19) NOT NULL,
    UNIQUE (place_id, participant_id),
    FOREIGN KEY (place_id) REFERENCES places (id) ON DELETE CASCADE,
    FOREIGN KEY (participant_id) REFERENCES participants (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS settlements (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_code  VARCHAR(12) NOT NULL UNIQUE,
    received_at   VARCHAR(19) NOT NULL,
    FOREIGN KEY (meeting_code) REFERENCES meetings (code)
);

CREATE TABLE IF NOT EXISTS settlement_items (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_code       VARCHAR(12) NOT NULL,
    item               VARCHAR(100) NOT NULL,
    total_amount       INTEGER NOT NULL,
    targets_json       TEXT NOT NULL,
    per_person_amount  INTEGER NOT NULL,
    FOREIGN KEY (meeting_code) REFERENCES meetings (code)
);

CREATE TABLE IF NOT EXISTS settlement_members (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_code  VARCHAR(12) NOT NULL,
    name          VARCHAR(30) NOT NULL,
    total_due     INTEGER NOT NULL,
    paid          INTEGER NOT NULL DEFAULT 0 CHECK (paid IN (0, 1)),
    UNIQUE (meeting_code, name),
    FOREIGN KEY (meeting_code) REFERENCES meetings (code)
);
