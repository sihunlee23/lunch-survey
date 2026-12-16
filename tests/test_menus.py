def state(api):
    return api.get("/api/state").get_json()


def test_register_requires_me(make_api):
    a = make_api()
    a.login("1234")
    r = a.post("/api/menus", {"name": "마라탕"})
    assert r.status_code == 400
    assert "이름과 소속 부서" in r.get_json()["error"]


def test_register_menu(staff):
    r = staff.post("/api/menus", {"name": "  마라탕 ", "comment": "덜 맵게"})
    assert r.status_code == 201
    pending = state(staff)["menus"]["pending"]
    assert pending[0]["name"] == "마라탕"
    assert pending[0]["author"] == "김하늘 · 인사팀"


def test_menu_validation(staff):
    r = staff.post("/api/menus", {"name": "   "})
    assert r.status_code == 400 and r.get_json()["field"] == "name"
    r = staff.post("/api/menus", {"name": "가" * 41})
    assert r.status_code == 400
    r = staff.post("/api/menus", {"name": "라면", "comment": "가" * 81})
    assert r.status_code == 400 and r.get_json()["field"] == "comment"


def test_duplicate_menu_name(staff):
    first = staff.post("/api/menus", {"name": "돈까스 카레"}).get_json()["id"]
    r = staff.post("/api/menus", {"name": "돈까스카레"})
    assert r.status_code == 409
    body = r.get_json()
    assert body["error"] == "이미 요청된 메뉴입니다. 추천해 주세요!"
    assert body["existing"] == {"id": first, "status": "pending"}
    assert staff.post("/api/menus", {"name": "돈 까 스 카 레"}).status_code == 409
    assert staff.post("/api/menus", {"name": "Pizza"}).status_code == 201
    assert staff.post("/api/menus", {"name": "PIZZA"}).status_code == 409


def test_anonymous_menu_stores_no_author(staff, raw_db):
    staff.post("/api/menus", {"name": "수제 햄버거", "anonymous": True})
    assert state(staff)["menus"]["pending"][0]["author"] == "익명"
    row = raw_db("SELECT author_name, author_dept FROM menus")[0]
    assert row["author_name"] is None and row["author_dept"] is None


def test_vote_once(staff, make_api):
    mid = staff.post("/api/menus", {"name": "마라탕"}).get_json()["id"]
    assert staff.post(f"/api/menus/{mid}/vote").status_code == 201
    r = staff.post(f"/api/menus/{mid}/vote")
    assert r.status_code == 409 and r.get_json()["error"] == "이미 추천했습니다"
    s = state(staff)
    assert s["menus"]["pending"][0]["votes"] == 1
    assert s["my_votes"]["menus"] == [mid]

    # 같은 이름+부서(공백·대소문자 차이)는 다른 브라우저에서도 같은 사람
    other = make_api()
    other.login("1234")
    other.set_me("김 하늘", " 인사팀 ")
    assert other.post(f"/api/menus/{mid}/vote").status_code == 409

    # 다른 사람은 추천 가능
    third = make_api()
    third.login("1234")
    third.set_me("이준호", "개발팀")
    assert third.post(f"/api/menus/{mid}/vote").status_code == 201


def test_vote_table_has_no_names(staff, raw_db):
    mid = staff.post("/api/menus", {"name": "마라탕"}).get_json()["id"]
    staff.post(f"/api/menus/{mid}/vote")
    row = raw_db("SELECT * FROM menu_votes")[0]
    assert "김하늘" not in str(dict(row))


def test_vote_missing_menu(staff):
    assert staff.post("/api/menus/999/vote").status_code == 404


def test_admin_cannot_vote_or_register(admin):
    assert admin.post("/api/menus", {"name": "라면"}).status_code == 403


def test_pending_sorted_by_votes(staff, make_api):
    a = staff.post("/api/menus", {"name": "A"}).get_json()["id"]
    b = staff.post("/api/menus", {"name": "B"}).get_json()["id"]
    staff.post(f"/api/menus/{a}/vote")
    names = [m["name"] for m in state(staff)["menus"]["pending"]]
    assert names == ["A", "B"]
    other = make_api(); other.login("1234"); other.set_me("x", "y")
    other.post(f"/api/menus/{b}/vote")
    staff.post(f"/api/menus/{b}/vote")
    names = [m["name"] for m in state(staff)["menus"]["pending"]]
    assert names == ["B", "A"]


def test_xss_text_returned_as_is(staff):
    payload = "<script>alert(1)</script>"
    staff.post("/api/menus", {"name": payload})
    assert state(staff)["menus"]["pending"][0]["name"] == payload  # 저장은 원문, 출력은 프론트 esc()


def test_state_rev_polling(staff, make_api):
    s = state(staff)
    rev = s["rev"]
    r = staff.get(f"/api/state?rev={rev}").get_json()
    assert r == {"changed": False, "rev": rev}

    other = make_api(); other.login("1234"); other.set_me("이준호", "개발팀")
    other.post("/api/menus", {"name": "쌀국수"})
    r = staff.get(f"/api/state?rev={rev}").get_json()
    assert r["changed"] is True and r["rev"] > rev
    assert any(m["name"] == "쌀국수" for m in r["menus"]["pending"])


def test_data_survives_restart(app, staff):
    from lunch import create_app
    staff.post("/api/menus", {"name": "마라탕"})
    app2 = create_app({k: app.config[k] for k in ("TESTING", "DATABASE", "SECRET_KEY", "STAFF_PASSWORD", "ADMIN_PASSWORD")})
    from conftest import Api
    a = Api(app2.test_client()); a.login("1234")
    assert a.get("/api/state").get_json()["summary"]["requested"] == 1
