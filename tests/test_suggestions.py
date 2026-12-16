def state(api):
    return api.get("/api/state").get_json()


def test_register_suggestion(staff):
    r = staff.post("/api/suggestions", {"title": "배식 시간", "body": "조정해 주세요"})
    assert r.status_code == 201
    s = state(staff)["suggestions"][0]
    assert s["title"] == "배식 시간" and s["no"] == 1 and s["reply"] is None


def test_suggestion_validation(staff):
    r = staff.post("/api/suggestions", {"title": "", "body": "x"})
    assert r.status_code == 400 and r.get_json()["field"] == "title"
    r = staff.post("/api/suggestions", {"title": "x", "body": " "})
    assert r.status_code == 400 and r.get_json()["field"] == "body"
    r = staff.post("/api/suggestions", {"title": "가" * 61, "body": "x"})
    assert r.status_code == 400
    r = staff.post("/api/suggestions", {"title": "x", "body": "가" * 1501})
    assert r.status_code == 400


def test_anonymous_suggestion(staff, raw_db):
    staff.post("/api/suggestions", {"title": "익명 글", "body": "내용", "anonymous": True})
    assert state(staff)["suggestions"][0]["author"] == "익명"
    row = raw_db("SELECT author_name, author_dept FROM suggestions")[0]
    assert row["author_name"] is None and row["author_dept"] is None


def test_suggestion_vote_once(staff):
    sid = staff.post("/api/suggestions", {"title": "t", "body": "b"}).get_json()["id"]
    assert staff.post(f"/api/suggestions/{sid}/vote").status_code == 201
    assert staff.post(f"/api/suggestions/{sid}/vote").status_code == 409
    assert state(staff)["my_votes"]["suggestions"] == [sid]


def test_board_sort_and_fixed_numbers(staff, make_api):
    ids = [staff.post("/api/suggestions", {"title": f"글{i}", "body": "b"}).get_json()["id"] for i in (1, 2, 3)]
    # 추천 없음 → 최신순
    assert [s["title"] for s in state(staff)["suggestions"]] == ["글3", "글2", "글1"]
    staff.post(f"/api/suggestions/{ids[0]}/vote")
    board = state(staff)["suggestions"]
    assert [s["title"] for s in board] == ["글1", "글3", "글2"]
    # 번호는 등록 순서로 고정
    assert {s["title"]: s["no"] for s in board} == {"글1": 1, "글2": 2, "글3": 3}
