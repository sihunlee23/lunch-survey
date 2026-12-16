"""화면, 상태 조회, 메뉴·건의사항 등록, 추천 API."""
from flask import Blueprint, current_app, jsonify, render_template, request, session

from .auth import login_required, require_me, staff_required
from .db import IntegrityError, get_db, transaction
from .utils import (
    ValidationError,
    author_label,
    clean_bool,
    clean_text,
    current_rev,
    get_json,
    json_error,
    normalize,
)

bp = Blueprint("api", __name__)

DUP_MENU_MSG = "이미 요청된 메뉴입니다. 추천해 주세요!"
DUP_VOTE_MSG = "이미 추천했습니다"


@bp.get("/")
def index():
    return render_template("index.html", poll_ms=current_app.config["POLL_INTERVAL_SEC"] * 1000)


# ---------- 상태 조회 (폴링) ----------

def _menu_dict(row):
    return {
        "id": row["id"],
        "name": row["name"],
        "comment": row["comment"],
        "author": author_label(row),
        "status": row["status"],
        "reason": row["reject_reason"],
        "created_at": row["created_at"],
        "decided_at": row["decided_at"],
        "votes": row["votes"],
    }


def _suggestion_dict(row):
    return {
        "id": row["id"],
        "no": row["seq_no"],
        "title": row["title"],
        "body": row["body"],
        "author": author_label(row),
        "created_at": row["created_at"],
        "votes": row["votes"],
        "reply": row["reply"],
        "replied_at": row["replied_at"],
    }


def build_state(db):
    menu_rows = db.execute(
        """
        SELECT m.*, COUNT(v.id) AS votes
        FROM menus m LEFT JOIN menu_votes v ON v.menu_id = m.id
        WHERE m.is_hidden = 0
        GROUP BY m.id
        """
    ).fetchall()
    menus = [_menu_dict(r) for r in menu_rows]
    pending = sorted(
        (m for m in menus if m["status"] == "pending"),
        key=lambda m: (m["votes"], m["created_at"], m["id"]), reverse=True,
    )
    by_decided = lambda m: (m["decided_at"] or "", m["id"])  # noqa: E731
    selected = sorted((m for m in menus if m["status"] == "selected"), key=by_decided, reverse=True)
    rejected = sorted((m for m in menus if m["status"] == "rejected"), key=by_decided, reverse=True)

    # 번호는 등록 순서(id 오름차순) 기준으로 고정
    sug_rows = db.execute(
        """
        SELECT * FROM (
            SELECT s.*, COUNT(v.id) AS votes,
                   ROW_NUMBER() OVER (ORDER BY s.id) AS seq_no
            FROM suggestions s LEFT JOIN suggestion_votes v ON v.suggestion_id = s.id
            GROUP BY s.id
        ) WHERE is_hidden = 0
        ORDER BY votes DESC, created_at DESC, id DESC
        """
    ).fetchall()
    suggestions = [_suggestion_dict(r) for r in sug_rows]

    my_votes = {"menus": [], "suggestions": []}
    vk = session.get("voter_key")
    if session.get("role") == "staff" and vk:
        my_votes["menus"] = [r[0] for r in db.execute("SELECT menu_id FROM menu_votes WHERE voter_key = ?", (vk,))]
        my_votes["suggestions"] = [
            r[0] for r in db.execute("SELECT suggestion_id FROM suggestion_votes WHERE voter_key = ?", (vk,))
        ]

    return {
        "summary": {
            "requested": len(menus),
            "selected": len(selected),
            "suggestions": len(suggestions),
            "answered": sum(1 for s in suggestions if s["reply"]),
        },
        "menus": {"pending": pending, "selected": selected, "rejected": rejected},
        "suggestions": suggestions,
        "my_votes": my_votes,
    }


@bp.get("/api/state")
@login_required
def state():
    db = get_db()
    # 같은 읽기 트랜잭션 안에서 rev와 데이터를 함께 읽어 일관성을 맞춘다
    db.execute("BEGIN")
    try:
        rev = current_rev(db)
        client_rev = request.args.get("rev", type=int)
        if client_rev is not None and client_rev == rev:
            return jsonify(changed=False, rev=rev)
        data = build_state(db)
    finally:
        db.execute("COMMIT")
    return jsonify(changed=True, rev=rev, **data)


# ---------- 메뉴 요청 ----------

@bp.post("/api/menus")
@staff_required
def create_menu():
    data = get_json()
    try:
        author, dept, _ = require_me()
        name = clean_text(data, "name", label="메뉴명", max_key="menu_name", required_msg="메뉴명을 입력해 주세요.")
        comment = clean_text(data, "comment", label="한 줄 코멘트", max_key="comment", required=False)
    except ValidationError as e:
        return json_error(e.message, 400, field=e.field)
    anon = clean_bool(data, "anonymous")
    key = normalize(name)

    db = get_db()

    def existing_response():
        row = db.execute("SELECT id, status FROM menus WHERE name_key = ?", (key,)).fetchone()
        info = {"id": row["id"], "status": row["status"]} if row else None
        return json_error(DUP_MENU_MSG, 409, existing=info, field="name")

    if db.execute("SELECT 1 FROM menus WHERE name_key = ?", (key,)).fetchone():
        return existing_response()
    try:
        with transaction() as tx:
            cur = tx.execute(
                "INSERT INTO menus (name, name_key, comment, is_anonymous, author_name, author_dept)"
                " VALUES (?, ?, ?, ?, ?, ?) RETURNING id",
                (name, key, comment, int(anon), None if anon else author, None if anon else dept),
            )
            new_id = cur.fetchone()[0]
    except IntegrityError:
        return existing_response()  # 동시에 같은 메뉴가 등록된 경우
    return jsonify(id=new_id), 201


@bp.post("/api/menus/<int:menu_id>/vote")
@staff_required
def vote_menu(menu_id):
    try:
        _, _, vk = require_me()
    except ValidationError as e:
        return json_error(e.message, 400, field=e.field)
    db = get_db()
    row = db.execute("SELECT status FROM menus WHERE id = ? AND is_hidden = 0", (menu_id,)).fetchone()
    if not row:
        return json_error("메뉴를 찾을 수 없습니다.", 404)
    if row["status"] != "pending":
        return json_error("대기 중인 메뉴만 추천할 수 있습니다.", 400)
    try:
        with transaction() as tx:
            tx.execute("INSERT INTO menu_votes (menu_id, voter_key) VALUES (?, ?)", (menu_id, vk))
    except IntegrityError:
        return json_error(DUP_VOTE_MSG, 409)
    votes = db.execute("SELECT COUNT(*) FROM menu_votes WHERE menu_id = ?", (menu_id,)).fetchone()[0]
    return jsonify(votes=votes), 201


# ---------- 건의사항 ----------

@bp.post("/api/suggestions")
@staff_required
def create_suggestion():
    data = get_json()
    try:
        author, dept, _ = require_me()
        title = clean_text(data, "title", label="제목", max_key="title", required_msg="제목을 입력해 주세요.")
        body = clean_text(data, "body", label="내용", max_key="body", required_msg="내용을 입력해 주세요.")
    except ValidationError as e:
        return json_error(e.message, 400, field=e.field)
    anon = clean_bool(data, "anonymous")
    with transaction() as tx:
        cur = tx.execute(
            "INSERT INTO suggestions (title, body, is_anonymous, author_name, author_dept) VALUES (?, ?, ?, ?, ?) RETURNING id",
            (title, body, int(anon), None if anon else author, None if anon else dept),
        )
        new_id = cur.fetchone()[0]
    return jsonify(id=new_id), 201


@bp.post("/api/suggestions/<int:sug_id>/vote")
@staff_required
def vote_suggestion(sug_id):
    try:
        _, _, vk = require_me()
    except ValidationError as e:
        return json_error(e.message, 400, field=e.field)
    db = get_db()
    if not db.execute("SELECT 1 FROM suggestions WHERE id = ? AND is_hidden = 0", (sug_id,)).fetchone():
        return json_error("건의사항을 찾을 수 없습니다.", 404)
    try:
        with transaction() as tx:
            tx.execute("INSERT INTO suggestion_votes (suggestion_id, voter_key) VALUES (?, ?)", (sug_id, vk))
    except IntegrityError:
        return json_error(DUP_VOTE_MSG, 409)
    votes = db.execute("SELECT COUNT(*) FROM suggestion_votes WHERE suggestion_id = ?", (sug_id,)).fetchone()[0]
    return jsonify(votes=votes), 201
