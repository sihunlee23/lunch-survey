import re
import sqlite3

import pytest

from lunch import auth, create_app
from lunch.db import init_db

META_RE = re.compile(r'<meta name="csrf-token" content="([^"]+)"')


@pytest.fixture
def app(tmp_path):
    app = create_app({
        "TESTING": True,
        "DATABASE": str(tmp_path / "test.db"),
        "DATABASE_URL": None,  # 테스트는 항상 SQLite
        "SECRET_KEY": "test-secret",
        "STAFF_PASSWORD": "1234",
        "ADMIN_PASSWORD": "4321",
    })
    with app.app_context():
        init_db()
    auth._fails.clear()  # 로그인 실패 카운터는 프로세스 메모리에 있으므로 테스트마다 비운다
    yield app


class Api:
    """CSRF 토큰을 자동으로 붙여 주는 테스트 클라이언트 래퍼."""

    def __init__(self, client):
        self.c = client
        self.token = META_RE.search(client.get("/").get_data(as_text=True)).group(1)

    def _h(self, csrf=True):
        return {"X-CSRFToken": self.token} if csrf else {}

    def get(self, url):
        return self.c.get(url)

    def post(self, url, json=None, csrf=True):
        return self.c.post(url, json=json if json is not None else {}, headers=self._h(csrf))

    def put(self, url, json=None, csrf=True):
        return self.c.put(url, json=json if json is not None else {}, headers=self._h(csrf))

    def login(self, pw):
        r = self.post("/api/login", {"password": pw})
        if r.status_code == 200:
            self.token = r.get_json()["csrf_token"]
        return r

    def set_me(self, name, dept):
        return self.put("/api/me", {"name": name, "dept": dept})


@pytest.fixture
def make_api(app):
    def _make():
        return Api(app.test_client())
    return _make


@pytest.fixture
def guest(make_api):
    return make_api()


@pytest.fixture
def staff(make_api):
    a = make_api()
    assert a.login("1234").status_code == 200
    assert a.set_me("김하늘", "인사팀").status_code == 200
    return a


@pytest.fixture
def admin(make_api):
    a = make_api()
    assert a.login("4321").status_code == 200
    return a


@pytest.fixture
def raw_db(app):
    def _q(sql, params=()):
        conn = sqlite3.connect(app.config["DATABASE"])
        conn.row_factory = sqlite3.Row
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()
    return _q
