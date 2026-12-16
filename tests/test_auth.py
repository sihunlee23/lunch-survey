def test_staff_login(guest):
    r = guest.login("1234")
    assert r.status_code == 200 and r.get_json()["role"] == "staff"
    assert guest.get("/api/me").get_json()["role"] == "staff"


def test_admin_login(guest):
    r = guest.login("4321")
    assert r.get_json()["role"] == "admin"


def test_wrong_password(guest):
    r = guest.login("0000")
    assert r.status_code == 401
    assert r.get_json()["error"] == "비밀번호가 올바르지 않습니다"


def test_password_not_in_page(guest):
    html = guest.get("/").get_data(as_text=True)
    js = guest.get("/static/js/app.js").get_data(as_text=True)
    assert "4321" not in html and "4321" not in js


def test_api_requires_login(guest):
    assert guest.get("/api/state").status_code == 401
    assert guest.get("/api/me").status_code == 401
    assert guest.post("/api/menus", {"name": "라면"}).status_code == 401


def test_csrf_required(guest):
    r = guest.post("/api/login", {"password": "1234"}, csrf=False)
    assert r.status_code == 400
    assert "error" in r.get_json()


def test_csrf_required_after_login(staff):
    r = staff.post("/api/menus", {"name": "라면"}, csrf=False)
    assert r.status_code == 400


def test_logout(staff):
    assert staff.post("/api/logout").status_code == 204
    assert staff.get("/api/me").status_code == 401


def test_me_saved_in_session(staff):
    me = staff.get("/api/me").get_json()
    assert me["name"] == "김하늘" and me["dept"] == "인사팀"


def test_me_too_long(staff):
    r = staff.set_me("가" * 21, "인사팀")
    assert r.status_code == 400 and r.get_json()["field"] == "name"


def test_login_rate_limit(app, guest):
    for _ in range(app.config["LOGIN_FAIL_LIMIT"]):
        guest.login("bad")
    r = guest.login("1234")
    assert r.status_code == 429


def test_session_cookie_flags(guest):
    r = guest.post("/api/login", {"password": "1234"})
    cookie = r.headers.get("Set-Cookie", "")
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie
