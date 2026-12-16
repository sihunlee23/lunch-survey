"""예시 데이터 (아티팩트의 예시와 같은 구성)."""
from datetime import datetime, timedelta, timezone

from .utils import bump_rev, normalize, voter_key


def _ago(days=0, hours=0):
    t = datetime.now(timezone.utc) - timedelta(days=days, hours=hours)
    return t.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


MENUS = [
    # name, comment, anonymous, author, dept, days ago
    ("마라탕", "덜 맵게 해 주시면 좋겠어요", False, "김하늘", "인사팀", 3),
    ("돈까스 카레", "카레 소스는 넉넉하게 부탁드려요!", True, None, None, 2),
    ("수제 햄버거", "감자튀김도 같이 나오면 최고예요 🍟", False, "이준호", "개발팀", 1),
]

SUGGESTIONS = [
    # title, body, anonymous, author, dept, days ago, reply, reply days ago
    (
        "배식 시간 조정 건의",
        "12시에 사람이 몰려서 줄이 너무 깁니다.\n11시 40분부터 층별로 나눠서 배식하면 좋겠어요.",
        False, "박서연", "재무팀", 4,
        "좋은 의견 감사합니다. 다음 달부터 11시 40분에 배식을 시작하고, 층별 시간표를 따로 안내드리겠습니다.",
        2,
    ),
    (
        "샐러드 바 운영 요청",
        "식단 관리하는 직원이 많아요. 주 2~3회라도 샐러드 바를 운영해 주시면 좋겠습니다.",
        True, None, None, 1, None, None,
    ),
]

VOTERS = [("김하늘", "인사팀"), ("이준호", "개발팀"), ("박서연", "재무팀"), ("최민수", "영업팀")]

# 메뉴 순번 → 추천자 순번 목록
MENU_VOTES = {0: [0, 1, 2], 1: [3], 2: [1, 3]}
SUG_VOTES = {0: [1], 1: [0, 2, 3]}


def seed_data(db):
    keys = [voter_key(n, d) for n, d in VOTERS]
    db.execute("BEGIN IMMEDIATE")
    try:
        menu_ids = []
        for name, comment, anon, author, dept, days in MENUS:
            cur = db.execute(
                "INSERT INTO menus (name, name_key, comment, is_anonymous, author_name, author_dept, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING id",
                (name, normalize(name), comment, int(anon), author, dept, _ago(days)),
            )
            menu_ids.append(cur.fetchone()[0])

        sug_ids = []
        for title, body, anon, author, dept, days, reply, rdays in SUGGESTIONS:
            cur = db.execute(
                "INSERT INTO suggestions (title, body, is_anonymous, author_name, author_dept, reply, replied_at, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
                (title, body, int(anon), author, dept, reply, _ago(rdays) if reply else None, _ago(days)),
            )
            sug_ids.append(cur.fetchone()[0])

        for mi, voters in MENU_VOTES.items():
            for vi in voters:
                db.execute("INSERT INTO menu_votes (menu_id, voter_key) VALUES (?, ?)", (menu_ids[mi], keys[vi]))
        for si, voters in SUG_VOTES.items():
            for vi in voters:
                db.execute("INSERT INTO suggestion_votes (suggestion_id, voter_key) VALUES (?, ?)", (sug_ids[si], keys[vi]))

        bump_rev(db)
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise
