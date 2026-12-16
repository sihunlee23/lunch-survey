PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS menu_votes;
DROP TABLE IF EXISTS suggestion_votes;
DROP TABLE IF EXISTS admin_logs;
DROP TABLE IF EXISTS menus;
DROP TABLE IF EXISTS suggestions;
DROP TABLE IF EXISTS app_meta;

-- 메뉴 요청
CREATE TABLE menus (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT    NOT NULL CHECK (length(name) BETWEEN 1 AND 40),
    name_key       TEXT    NOT NULL UNIQUE,            -- 공백 제거 + 소문자 (중복 판정용)
    comment        TEXT    NOT NULL DEFAULT '' CHECK (length(comment) <= 80),
    is_anonymous   INTEGER NOT NULL DEFAULT 0 CHECK (is_anonymous IN (0,1)),
    author_name    TEXT,                               -- 익명이면 NULL
    author_dept    TEXT,                               -- 익명이면 NULL
    status         TEXT    NOT NULL DEFAULT 'pending'
                   CHECK (status IN ('pending','selected','rejected')),
    reject_reason  TEXT,                               -- status='rejected'일 때 필수 (앱에서 검증)
    decided_at     TEXT,
    is_hidden      INTEGER NOT NULL DEFAULT 0,         -- 권장 기능
    created_at     TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

-- 건의사항
CREATE TABLE suggestions (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    title          TEXT    NOT NULL CHECK (length(title) BETWEEN 1 AND 60),
    body           TEXT    NOT NULL CHECK (length(body) BETWEEN 1 AND 1500),
    is_anonymous   INTEGER NOT NULL DEFAULT 0 CHECK (is_anonymous IN (0,1)),
    author_name    TEXT,
    author_dept    TEXT,
    reply          TEXT,                               -- NULL이면 '답변 대기'
    replied_at     TEXT,
    is_hidden      INTEGER NOT NULL DEFAULT 0,
    created_at     TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

-- 메뉴 추천 (1인 1메뉴 1회)
CREATE TABLE menu_votes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    menu_id     INTEGER NOT NULL REFERENCES menus(id) ON DELETE CASCADE,
    voter_key   TEXT    NOT NULL,
    created_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    UNIQUE (menu_id, voter_key)
);

-- 건의사항 추천 (1인 1글 1회)
CREATE TABLE suggestion_votes (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    suggestion_id  INTEGER NOT NULL REFERENCES suggestions(id) ON DELETE CASCADE,
    voter_key      TEXT    NOT NULL,
    created_at     TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    UNIQUE (suggestion_id, voter_key)
);

-- 관리자 처리 이력
CREATE TABLE admin_logs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    action       TEXT NOT NULL,   -- select / reject / revert / reply_create / reply_update / hide
    target_type  TEXT NOT NULL CHECK (target_type IN ('menu','suggestion')),
    target_id    INTEGER NOT NULL,
    detail       TEXT,
    created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

-- 변경 버전 (폴링용)
CREATE TABLE app_meta (
    key    TEXT PRIMARY KEY,
    value  INTEGER NOT NULL
);
INSERT INTO app_meta (key, value) VALUES ('rev', 0);

CREATE INDEX idx_menus_status       ON menus(status);
CREATE INDEX idx_menu_votes_menu    ON menu_votes(menu_id);
CREATE INDEX idx_sug_votes_sug      ON suggestion_votes(suggestion_id);
