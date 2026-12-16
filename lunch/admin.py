"""관리자 API: 선정 / 비선정 / 되돌리기 / 답변, 처리 이력, CSV 내보내기."""
import csv
import io
from datetime import datetime

from flask import Blueprint, Response, current_app, jsonify

from .auth import admin_required
from .db import get_db, transaction
from .utils import ValidationError, author_label, clean_text, get_json, json_error, now_iso

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


def _log(tx, action, target_type, target_id, detail=None):
    tx.execute(
        "INSERT INTO admin_logs (action, target_type, target_id, detail) VALUES (?, ?, ?, ?)",
        (action, target_type, target_id, detail),
    )
    current_app.logger.info("관리자 처리: %s %s#%s %s", action, target_type, target_id, detail or "")


def _menu_or_404(menu_id):
    row = get_db().execute("SELECT id, name, status FROM menus WHERE id = ?", (menu_id,)).fetchone()
    return row


@bp.post("/menus/<int:menu_id>/select")
@admin_required
def select_menu(menu_id):
    m = _menu_or_404(menu_id)
    if not m:
        return json_error("메뉴를 찾을 수 없습니다.", 404)
    with transaction() as tx:
        tx.execute(
            "UPDATE menus SET status = 'selected', reject_reason = NULL, decided_at = ? WHERE id = ?",
            (now_iso(), menu_id),
        )
        _log(tx, "select", "menu", menu_id, m["name"])
    return jsonify(ok=True)


@bp.post("/menus/<int:menu_id>/reject")
@admin_required
def reject_menu(menu_id):
    try:
        reason = clean_text(get_json(), "reason", label="비선정 사유", max_key="reason",
                            required_msg="비선정 사유는 필수입니다")
    except ValidationError as e:
        return json_error(e.message, 400, field=e.field)
    m = _menu_or_404(menu_id)
    if not m:
        return json_error("메뉴를 찾을 수 없습니다.", 404)
    with transaction() as tx:
        tx.execute(
            "UPDATE menus SET status = 'rejected', reject_reason = ?, decided_at = ? WHERE id = ?",
            (reason, now_iso(), menu_id),
        )
        _log(tx, "reject", "menu", menu_id, f"{m['name']} / 사유: {reason}")
    return jsonify(ok=True)


@bp.post("/menus/<int:menu_id>/revert")
@admin_required
def revert_menu(menu_id):
    m = _menu_or_404(menu_id)
    if not m:
        return json_error("메뉴를 찾을 수 없습니다.", 404)
    with transaction() as tx:
        tx.execute(
            "UPDATE menus SET status = 'pending', reject_reason = NULL, decided_at = NULL WHERE id = ?",
            (menu_id,),
        )
        _log(tx, "revert", "menu", menu_id, f"{m['name']} ({m['status']} → pending)")
    return jsonify(ok=True)


@bp.put("/suggestions/<int:sug_id>/reply")
@admin_required
def reply_suggestion(sug_id):
    try:
        reply = clean_text(get_json(), "reply", label="답변", max_key="reply",
                           required_msg="답변 내용을 입력해 주세요.")
    except ValidationError as e:
        return json_error(e.message, 400, field=e.field)
    row = get_db().execute("SELECT reply FROM suggestions WHERE id = ?", (sug_id,)).fetchone()
    if not row:
        return json_error("건의사항을 찾을 수 없습니다.", 404)
    action = "reply_update" if row["reply"] else "reply_create"
    with transaction() as tx:
        tx.execute("UPDATE suggestions SET reply = ?, replied_at = ? WHERE id = ?", (reply, now_iso(), sug_id))
        _log(tx, action, "suggestion", sug_id)
    return jsonify(ok=True, action=action)


@bp.get("/logs")
@admin_required
def logs():
    rows = get_db().execute("SELECT * FROM admin_logs ORDER BY id DESC LIMIT 200").fetchall()
    return jsonify(logs=[dict(r) for r in rows])


# ---------- CSV 내보내기 ----------

STATUS_KO = {"pending": "대기", "selected": "선정", "rejected": "비선정"}


def _csv_response(filename, header, rows):
    buf = io.StringIO()
    buf.write("﻿")  # 엑셀에서 한글이 깨지지 않도록 BOM
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(rows)
    stamp = datetime.now().strftime("%Y%m%d")
    return Response(
        buf.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}-{stamp}.csv"'},
    )


@bp.get("/export/menus.csv")
@admin_required
def export_menus():
    rows = get_db().execute(
        """SELECT m.*, COUNT(v.id) AS votes FROM menus m
           LEFT JOIN menu_votes v ON v.menu_id = m.id GROUP BY m.id ORDER BY m.id"""
    ).fetchall()
    return _csv_response(
        "menus",
        ["번호", "메뉴명", "코멘트", "작성자", "추천", "상태", "비선정 사유", "처리일", "등록일"],
        [[r["id"], r["name"], r["comment"], author_label(r), r["votes"], STATUS_KO.get(r["status"], r["status"]),
          r["reject_reason"] or "", r["decided_at"] or "", r["created_at"]] for r in rows],
    )


@bp.get("/export/suggestions.csv")
@admin_required
def export_suggestions():
    rows = get_db().execute(
        """SELECT s.*, COUNT(v.id) AS votes FROM suggestions s
           LEFT JOIN suggestion_votes v ON v.suggestion_id = s.id GROUP BY s.id ORDER BY s.id"""
    ).fetchall()
    return _csv_response(
        "suggestions",
        ["번호", "제목", "내용", "작성자", "추천", "답변", "답변일", "등록일"],
        [[r["id"], r["title"], r["body"], author_label(r), r["votes"], r["reply"] or "",
          r["replied_at"] or "", r["created_at"]] for r in rows],
    )
