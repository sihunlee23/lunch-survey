"""로그인/로그아웃/내 정보 API와 권한 데코레이터."""
import hmac
import threading
import time
from collections import defaultdict, deque
from functools import wraps

from flask import Blueprint, current_app, jsonify, request, session
from flask_wtf.csrf import generate_csrf

from .utils import ValidationError, clean_text, get_json, json_error, voter_key

bp = Blueprint("auth", __name__)

SESSION_KEYS = ("role", "name", "dept", "voter_key")

# ---------- 권한 데코레이터 ----------

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if session.get("role") not in ("staff", "admin"):
            return json_error("로그인이 필요합니다. 다시 로그인해 주세요.", 401)
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        role = session.get("role")
        if role not in ("staff", "admin"):
            return json_error("로그인이 필요합니다. 다시 로그인해 주세요.", 401)
        if role != "admin":
            return json_error("관리자만 사용할 수 있는 기능입니다.", 403)
        return view(*args, **kwargs)
    return wrapped


def staff_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        role = session.get("role")
        if role not in ("staff", "admin"):
            return json_error("로그인이 필요합니다. 다시 로그인해 주세요.", 401)
        if role != "staff":
            return json_error("직원 모드에서만 사용할 수 있는 기능입니다.", 403)
        return view(*args, **kwargs)
    return wrapped


def require_me():
    """등록·추천 전에 세션의 이름+부서를 확인한다. 없으면 ValidationError."""
    if not session.get("name") or not session.get("dept") or not session.get("voter_key"):
        raise ValidationError("위의 이름과 소속 부서를 먼저 입력해 주세요.", "name")
    return session["name"], session["dept"], session["voter_key"]


# ---------- 로그인 시도 제한 (메모리 카운터) ----------

_fail_lock = threading.Lock()
_fails = defaultdict(deque)


def _too_many_failures(ip):
    limit = current_app.config["LOGIN_FAIL_LIMIT"]
    window = current_app.config["LOGIN_FAIL_WINDOW"]
    now = time.monotonic()
    with _fail_lock:
        q = _fails[ip]
        while q and now - q[0] > window:
            q.popleft()
        return len(q) >= limit


def _record_failure(ip):
    with _fail_lock:
        _fails[ip].append(time.monotonic())


def _clear_failures(ip):
    with _fail_lock:
        _fails.pop(ip, None)


def _match(given, expected):
    return hmac.compare_digest(given.encode("utf-8"), (expected or "").encode("utf-8"))


# ---------- API ----------

@bp.post("/api/login")
def login():
    ip = request.remote_addr or "?"
    if _too_many_failures(ip):
        return json_error("로그인 시도가 너무 많습니다. 1분 뒤 다시 시도해 주세요.", 429)

    pw = get_json().get("password", "")
    pw = pw.strip() if isinstance(pw, str) else ""
    # 두 비밀번호를 모두 비교해 응답 시간 차이를 줄인다
    is_admin = _match(pw, current_app.config["ADMIN_PASSWORD"])
    is_staff = _match(pw, current_app.config["STAFF_PASSWORD"])
    role = "admin" if is_admin else "staff" if is_staff else None

    if not pw or role is None:
        _record_failure(ip)
        current_app.logger.warning("로그인 실패: ip=%s", ip)
        return json_error("비밀번호가 올바르지 않습니다", 401)

    _clear_failures(ip)
    session["role"] = role
    current_app.logger.info("로그인: role=%s ip=%s", role, ip)
    return jsonify(role=role, csrf_token=generate_csrf())


@bp.post("/api/logout")
@login_required
def logout():
    for k in SESSION_KEYS:
        session.pop(k, None)
    return "", 204


@bp.get("/api/me")
@login_required
def get_me():
    return jsonify(
        role=session["role"],
        name=session.get("name", ""),
        dept=session.get("dept", ""),
        poll_ms=current_app.config["POLL_INTERVAL_SEC"] * 1000,
    )


@bp.put("/api/me")
@staff_required
def put_me():
    data = get_json()
    try:
        name = clean_text(data, "name", label="이름", max_key="name", required=False)
        dept = clean_text(data, "dept", label="소속 부서", max_key="dept", required=False)
    except ValidationError as e:
        return json_error(e.message, 400, field=e.field)

    session["name"] = name
    session["dept"] = dept
    if name and dept:
        session["voter_key"] = voter_key(name, dept)
    else:
        session.pop("voter_key", None)
    return jsonify(role=session["role"], name=name, dept=dept)
