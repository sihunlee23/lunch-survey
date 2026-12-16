"""DB 연결 관리와 CLI 명령 (init-db / seed / backup).

- 로컬 개발·테스트: SQLite (instance/lunch.db)
- 배포(Vercel): 환경변수 DATABASE_URL 이 있으면 Supabase Postgres 에 연결
SQL 은 '?' 자리표시자로 작성하고, Postgres 에서는 '%s' 로 바꿔 실행한다.
"""
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime

import click
from flask import current_app, g

from .utils import bump_rev

try:
    import psycopg
    _PG_INTEGRITY = (psycopg.errors.IntegrityError,)
except ImportError:  # 로컬에서 psycopg 없이도 SQLite 로 동작
    psycopg = None
    _PG_INTEGRITY = ()

# UNIQUE 위반 등 무결성 오류 (두 DB 공통으로 잡는다)
IntegrityError = (sqlite3.IntegrityError, *_PG_INTEGRITY)


def is_postgres():
    return bool(current_app.config.get("DATABASE_URL"))


# ---------- Postgres 어댑터 ----------

class Row:
    """sqlite3.Row 처럼 row["col"] 과 row[0] 을 모두 지원한다."""
    __slots__ = ("_names", "_values")

    def __init__(self, names, values):
        self._names = names
        self._values = values

    def __getitem__(self, key):
        if isinstance(key, (int, slice)):
            return self._values[key]
        return self._values[self._names.index(key)]

    def keys(self):
        return list(self._names)

    def __iter__(self):
        return iter(self._values)

    def __len__(self):
        return len(self._values)


def _row_factory(cursor):
    names = [c.name for c in cursor.description] if cursor.description else []
    return lambda values: Row(names, values)


class PgConnection:
    """sqlite3.Connection 과 같은 모양(execute/executescript/close)으로 감싼다."""

    def __init__(self, url):
        # Supabase 트랜잭션 풀러(6543)는 prepared statement 를 지원하지 않으므로 끈다
        self.conn = psycopg.connect(url, autocommit=True, prepare_threshold=None, row_factory=_row_factory)

    def execute(self, sql, params=()):
        if sql.strip().upper() == "BEGIN IMMEDIATE":
            sql = "BEGIN"
        return self.conn.execute(sql.replace("?", "%s"), params or None)

    def executescript(self, sql):
        self.conn.execute(sql)

    def close(self):
        self.conn.close()


# ---------- 연결 ----------

def get_db():
    if "db" not in g:
        if is_postgres():
            if psycopg is None:
                raise RuntimeError("DATABASE_URL 이 설정됐지만 psycopg 가 설치되지 않았습니다. pip install -r requirements.txt")
            g.db = PgConnection(current_app.config["DATABASE_URL"])
        else:
            conn = sqlite3.connect(
                current_app.config["DATABASE"],
                isolation_level=None,  # 자동 커밋 모드 — 트랜잭션은 transaction()에서 명시적으로 연다
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA busy_timeout=5000")
            g.db = conn
    return g.db


def close_db(e=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


@contextmanager
def transaction():
    """쓰기 작업 하나 = 트랜잭션 하나. 성공하면 rev +1 후 커밋, 실패하면 롤백."""
    db = get_db()
    db.execute("BEGIN IMMEDIATE")
    try:
        yield db
        bump_rev(db)
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise


def init_db():
    db = get_db()
    name = "schema_pg.sql" if is_postgres() else "schema.sql"
    with current_app.open_resource(name) as f:
        db.executescript(f.read().decode("utf-8"))


@click.command("init-db")
def init_db_command():
    """스키마를 새로 만든다 (기존 데이터는 삭제됨)."""
    init_db()
    where = "Postgres(DATABASE_URL)" if is_postgres() else current_app.config["DATABASE"]
    click.echo(f"DB를 초기화했습니다: {where}")


@click.command("seed")
def seed_command():
    """예시 메뉴 3개, 건의사항 2개, 추천 몇 건을 넣는다."""
    from .seed import seed_data

    db = get_db()
    try:
        has_data = db.execute(
            "SELECT (EXISTS(SELECT 1 FROM menus) OR EXISTS(SELECT 1 FROM suggestions))"
        ).fetchone()[0]
    except Exception:
        raise click.ClickException("테이블이 없습니다. 먼저 스키마를 만들어 주세요 (init-db 또는 supabase db push).")
    if has_data:
        raise click.ClickException("이미 데이터가 있습니다. 처음부터 다시 넣으려면 init-db 후 seed를 실행하세요.")
    seed_data(db)
    click.echo("예시 데이터를 넣었습니다.")


@click.command("backup")
@click.option("--dest", default=None, help="백업 폴더 (기본: instance/backups)")
def backup_command(dest):
    """SQLite DB를 날짜별 파일로 백업한다 (Postgres 는 Supabase 대시보드 백업 사용)."""
    if is_postgres():
        raise click.ClickException("Postgres(Supabase)는 Supabase 대시보드의 백업 기능 또는 'supabase db dump'를 사용하세요.")
    dest = dest or os.path.join(current_app.instance_path, "backups")
    os.makedirs(dest, exist_ok=True)
    path = os.path.join(dest, f"lunch-{datetime.now():%Y%m%d-%H%M%S}.db")
    src = get_db()
    out = sqlite3.connect(path)
    try:
        src.backup(out)
    finally:
        out.close()
    click.echo(f"백업 완료: {path}")


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    app.cli.add_command(seed_command)
    app.cli.add_command(backup_command)
