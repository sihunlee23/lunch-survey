"""Vercel 진입점 — Vercel 의 Flask 기본 설정이 이 파일의 `app` 을 찾아 모든 요청을 넘긴다."""
from lunch import create_app

app = create_app()
