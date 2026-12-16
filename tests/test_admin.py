import pytest


@pytest.fixture
def menu_id(staff):
    return staff.post("/api/menus", {"name": "마라탕"}).get_json()["id"]


@pytest.fixture
def sug_id(staff):
    return staff.post("/api/suggestions", {"title": "건의", "body": "내용"}).get_json()["id"]


def state(api):
    return api.get("/api/state").get_json()


def test_staff_cannot_call_admin_api(staff, menu_id, sug_id):
    assert staff.post(f"/api/admin/menus/{menu_id}/select").status_code == 403
    assert staff.post(f"/api/admin/menus/{menu_id}/reject", {"reason": "x"}).status_code == 403
    assert staff.put(f"/api/admin/suggestions/{sug_id}/reply", {"reply": "x"}).status_code == 403
    assert staff.get("/api/admin/logs").status_code == 403


def test_guest_cannot_call_admin_api(guest, menu_id):
    assert guest.post(f"/api/admin/menus/{menu_id}/select").status_code == 401


def test_select(admin, menu_id):
    assert admin.post(f"/api/admin/menus/{menu_id}/select").status_code == 200
    s = state(admin)
    assert s["menus"]["pending"] == []
    assert s["menus"]["selected"][0]["id"] == menu_id
    assert s["summary"]["selected"] == 1 and s["summary"]["requested"] == 1


def test_selected_menu_cannot_be_voted(admin, staff, menu_id):
    admin.post(f"/api/admin/menus/{menu_id}/select")
    assert staff.post(f"/api/menus/{menu_id}/vote").status_code == 400


def test_reject_requires_reason(admin, menu_id):
    r = admin.post(f"/api/admin/menus/{menu_id}/reject", {"reason": "  "})
    assert r.status_code == 400
    assert r.get_json()["error"] == "비선정 사유는 필수입니다"
    r = admin.post(f"/api/admin/menus/{menu_id}/reject", {"reason": "설비 문제"})
    assert r.status_code == 200
    rej = state(admin)["menus"]["rejected"][0]
    assert rej["reason"] == "설비 문제"


def test_revert(admin, menu_id, raw_db):
    admin.post(f"/api/admin/menus/{menu_id}/reject", {"reason": "설비 문제"})
    assert admin.post(f"/api/admin/menus/{menu_id}/revert").status_code == 200
    s = state(admin)
    assert s["menus"]["pending"][0]["id"] == menu_id
    row = raw_db("SELECT reject_reason, decided_at, status FROM menus")[0]
    assert row["reject_reason"] is None and row["decided_at"] is None and row["status"] == "pending"


def test_reply_create_and_update(admin, sug_id):
    assert admin.put(f"/api/admin/suggestions/{sug_id}/reply", {"reply": ""}).status_code == 400
    r = admin.put(f"/api/admin/suggestions/{sug_id}/reply", {"reply": "검토하겠습니다"})
    assert r.get_json()["action"] == "reply_create"
    r = admin.put(f"/api/admin/suggestions/{sug_id}/reply", {"reply": "반영했습니다"})
    assert r.get_json()["action"] == "reply_update"
    s = state(admin)
    assert s["suggestions"][0]["reply"] == "반영했습니다"
    assert s["summary"]["answered"] == 1


def test_admin_logs(admin, menu_id, sug_id):
    admin.post(f"/api/admin/menus/{menu_id}/select")
    admin.post(f"/api/admin/menus/{menu_id}/revert")
    admin.put(f"/api/admin/suggestions/{sug_id}/reply", {"reply": "답변"})
    actions = [l["action"] for l in admin.get("/api/admin/logs").get_json()["logs"]]
    assert actions == ["reply_create", "revert", "select"]


def test_admin_my_votes_empty(admin, staff, menu_id):
    staff.post(f"/api/menus/{menu_id}/vote")
    assert state(admin)["my_votes"] == {"menus": [], "suggestions": []}


def test_csv_export(admin, menu_id, sug_id):
    r = admin.get("/api/admin/export/menus.csv")
    assert r.status_code == 200 and "마라탕" in r.get_data(as_text=True)
    r = admin.get("/api/admin/export/suggestions.csv")
    assert r.status_code == 200 and "건의" in r.get_data(as_text=True)


def test_seed(app):
    from lunch.db import get_db
    from lunch.seed import seed_data
    with app.app_context():
        db = get_db()
        seed_data(db)
        names = [r[0] for r in db.execute("SELECT name FROM menus ORDER BY id")]
        assert names == ["마라탕", "돈까스 카레", "수제 햄버거"]
        assert db.execute("SELECT COUNT(*) FROM suggestions WHERE reply IS NOT NULL").fetchone()[0] == 1
