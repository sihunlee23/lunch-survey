"""공통 도구: 정규화, 추천자 키, 입력 검증, 변경 버전(rev) 증가."""
import hashlib
import hmac
import re
from datetime import datetime, timezone

from flask import current_app, jsonify, request

# 필드별 최대 길이 (요구사항 2-1-5)
MAX_LEN = {
    "menu_name": 40,
    "comment": 80,
    "title": 60,
    "body": 1500,
    "reason": 300,
    "reply": 1500,
    "name": 20,
    "dept": 30,
}

_WS = re.compile(r"\s+")


def normalize(value):
    """공백 전부 제거 + 소문자."""
    return _WS.sub("", str(value or "")).lower()


def voter_key(name, dept):
    """HMAC-SHA256(SECRET_KEY, 정규화(이름) | 정규화(부서))."""
    msg = f"{normalize(name)}|{normalize(dept)}".encode("utf-8")
    key = current_app.config["SECRET_KEY"].encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def now_iso():
    """UTC ISO 8601 (밀리초, Z) — DB 기본값과 같은 형식."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class ValidationError(Exception):
    def __init__(self, message, field=None):
        super().__init__(message)
        self.message = message
        self.field = field


def json_error(message, status, **extra):
    return jsonify(error=message, **extra), status


def get_json():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def clean_text(data, key, *, label, max_key, required=True, required_msg=None, field=None):
    """문자열 값을 꺼내 앞뒤 공백을 제거하고 필수/길이를 검사한다."""
    field = field or key
    value = data.get(key, "")
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ValidationError(f"{label} 값이 올바르지 않습니다.", field)
    value = value.strip()
    if required and not value:
        raise ValidationError(required_msg or f"{label}을(를) 입력해 주세요.", field)
    limit = MAX_LEN[max_key]
    if len(value) > limit:
        raise ValidationError(f"{label}은(는) {limit}자 이내로 입력해 주세요.", field)
    return value


def clean_bool(data, key):
    value = data.get(key, False)
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return False


def bump_rev(db):
    """모든 쓰기 트랜잭션 안에서 호출 — 폴링 클라이언트가 변경을 감지한다."""
    db.execute("UPDATE app_meta SET value = value + 1 WHERE key = 'rev'")


def current_rev(db):
    row = db.execute("SELECT value FROM app_meta WHERE key = 'rev'").fetchone()
    return row["value"] if row else 0


def author_label(row):
    if row["is_anonymous"]:
        return "익명"
    return f"{row['author_name'] or '?'} · {row['author_dept'] or '?'}"
