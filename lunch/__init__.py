"""희망 급식 메뉴 / 건의사항 조사 — Flask 애플리케이션 팩토리."""
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_wtf.csrf import CSRFError, CSRFProtect
from werkzeug.exceptions import HTTPException

csrf = CSRFProtect()

PROJECT_ROOT = Path(__file__).resolve().parent.parent

HTTP_MESSAGES = {
    404: "요청한 항목을 찾을 수 없습니다.",
    405: "허용되지 않은 요청 방식입니다.",
}


def create_app(test_config=None):
    load_dotenv(PROJECT_ROOT / ".env")

    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=(os.environ.get("SECRET_KEY") or "").strip() or None,
        STAFF_PASSWORD=(os.environ.get("STAFF_PASSWORD") or "").strip() or None,
        ADMIN_PASSWORD=(os.environ.get("ADMIN_PASSWORD") or "").strip() or None,
        POLL_INTERVAL_SEC=int(os.environ.get("POLL_INTERVAL_SEC", "5") or 5),
        DATABASE=os.path.join(app.instance_path, "lunch.db"),
        DATABASE_URL=(os.environ.get("DATABASE_URL") or "").strip() or None,  # 있으면 Postgres(Supabase) 사용
        LOG_DIR=str(PROJECT_ROOT / "logs"),
        LOGIN_FAIL_LIMIT=10,        # 1분 안에 허용하는 로그인 실패 횟수 (IP 기준)
        LOGIN_FAIL_WINDOW=60,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=False,  # 로컬 HTTP. 2차(HTTPS 배포)에서 True로 변경
        WTF_CSRF_TIME_LIMIT=None,     # 토큰 유효기간 = 세션 유지 기간
    )
    if test_config:
        app.config.update(test_config)

    missing = [k for k in ("SECRET_KEY", "STAFF_PASSWORD", "ADMIN_PASSWORD") if not app.config.get(k)]
    if missing:
        raise RuntimeError(
            f"환경변수 {', '.join(missing)} 가(이) 설정되지 않았습니다. "
            ".env.example 을 .env 로 복사한 뒤 값을 채워 주세요."
        )

    if os.environ.get("VERCEL"):
        # Vercel 은 HTTPS 로만 서비스되므로 Secure 쿠키를 켠다 (파일 시스템은 읽기 전용)
        app.config["SESSION_COOKIE_SECURE"] = True
    else:
        os.makedirs(app.instance_path, exist_ok=True)
    app.json.ensure_ascii = False

    csrf.init_app(app)
    _setup_logging(app)

    from . import db
    db.init_app(app)

    from . import admin, api, auth
    app.register_blueprint(auth.bp)
    app.register_blueprint(api.bp)
    app.register_blueprint(admin.bp)

    _register_error_handlers(app)
    return app


def _setup_logging(app):
    if app.testing:
        return
    if os.environ.get("VERCEL"):
        # 서버리스: 파일 대신 표준 출력 → Vercel 로그에서 확인
        app.logger.setLevel(logging.INFO)
        return
    os.makedirs(app.config["LOG_DIR"], exist_ok=True)
    handler = RotatingFileHandler(
        os.path.join(app.config["LOG_DIR"], "app.log"),
        maxBytes=1_000_000, backupCount=5, encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    handler.setLevel(logging.INFO)
    app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)


def _register_error_handlers(app):
    @app.errorhandler(CSRFError)
    def csrf_error(e):
        return jsonify(error="보안 토큰이 없거나 만료되었습니다. 페이지를 새로고침한 뒤 다시 시도해 주세요."), 400

    @app.errorhandler(HTTPException)
    def http_error(e):
        if request.path.startswith("/api/"):
            msg = HTTP_MESSAGES.get(e.code, "요청을 처리하지 못했습니다.")
            return jsonify(error=msg), e.code
        return e

    @app.errorhandler(Exception)
    def server_error(e):
        if isinstance(e, HTTPException):
            return http_error(e)
        app.logger.exception("처리되지 않은 오류: %s %s", request.method, request.path)
        if request.path.startswith("/api/"):
            return jsonify(error="서버 오류가 발생했습니다. 잠시 후 다시 시도해 주세요."), 500
        return "서버 오류가 발생했습니다.", 500
