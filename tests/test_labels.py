"""Khối, nhóm của sự kiện và bộ lọc của dashboard."""

import json
import sqlite3
from datetime import date, datetime, timedelta

import pytest

from shuukatsu.digest import check, events_of, render
from shuukatsu.labels import guess_topic, guess_track, is_holiday
from shuukatsu.store import Event, Store
from shuukatsu.ui import ai_job
from shuukatsu.ui.dashboard import group_topics
from shuukatsu.view import View

TODAY = date(2026, 12, 25)


def _event(title: str, original: str = "", day: str = "2099-01-21", **labels) -> Event:
    return Event("deadline", day, "23:59", title, original, **labels)


@pytest.mark.parametrize(
    ("text", "track", "topic"),
    [
        ("Nộp ES 【事務系職種】エントリーシート", "bun", "senko"),
        ("Hạn Entry khối Kỹ thuật (技術系総合職)", "ri", "senko"),
        ("Hạn nộp ES thực tập 冬インターンシップ", "", "intern"),
        ("適性検査（SPI）受検 サンプル講座３days", "", "intern"),
        ("【文理不問】会社説明会", "", "seminar"),
        ("理系学生向け 企業説明会", "ri", "seminar"),
        ("文系・理系 合同説明会", "", "seminar"),
        ("選考説明会", "", "seminar"),
        ("書類の提出", "", "other"),
    ],
)
def test_guess(text, track, topic):
    assert (guess_track(text), guess_topic(text)) == (track, topic)


def test_labels_from_ai():
    def read(extra: str) -> Event:
        item = f'{{"loai":"deadline","ngay":"2099-01-21","viec":"ES","goc":"【事務系】ES"{extra}}}'
        found = json.loads(f'{{"su_kien":[{item}]}}')
        return events_of(check(found, {}, TODAY))[0]

    assert (read(',"khoi":"ri","nhom":"intern"').track, read(',"nhom":"intern"').topic) == (
        "ri",
        "intern",
    )
    assert read(',"khoi":"chung"').track == ""  # AI nói là chung thì tin AI
    odd = read(',"khoi":["bun"],"nhom":{"a":1}')  # nhãn hỏng thì đoán theo chữ
    assert (odd.track, odd.topic) == ("bun", "")


def test_summary_follows_the_track():
    found = {
        "su_kien": [],
        "tin_moi": [{"y": name, "khoi": name} for name in ("bun", "ri", "chung")],
        "tinh_trang": {"bun": "nhận bun", "ri": "nhận ri"},
    }
    checked = check(found, {}, TODAY)
    both, only = render(checked), render(checked, "ri")
    assert all(f"- {name}\n" in both for name in ("bun", "ri", "chung"))
    assert "- ri\n- chung\n" in only and "nhận ri" in only
    assert "- bun\n" not in only and "nhận bun" not in only


def test_two_tracks_with_the_same_deadline_stay_apart(store):
    account = store.add("dummy")
    store.add_events(account, [_event("Nộp ES", "ES提出締切", topic="senko")])
    both = [("bun", "senko"), ("ri", "senko")]
    for _ in range(2):  # lần hai không được thêm gì
        store.add_events(
            account, [_event("Nộp ES", "ES提出締切", track=t, topic=p) for t, p in both]
        )
        assert sorted((e.track, e.topic) for e in store.events()) == both


def test_ai_corrects_guesses_but_not_the_user(store):
    account = store.add("dummy")
    store.add_events(account, [_event("Phỏng vấn AI vòng 2")])
    event = store.events()[0]
    assert event.topic == "senko"
    assert store.add_events(account, [_event("Phỏng vấn AI vòng 2", topic="intern")]) == []
    assert store.events()[0].topic == "intern"
    store.set_event_labels(event.id, "bun", "seminar")
    assert (
        store.add_events(account, [_event("Phỏng vấn AI vòng 2", track="ri", topic="intern")]) == []
    )
    assert [(e.track, e.topic) for e in store.events()] == [("bun", "seminar")]


def test_later_steps_follow_the_internship(store):
    """Vòng 2 không ghi chữ intern, nhưng cùng đợt 選考ステップ với vòng 1 của intern."""
    steps = [
        _event("Vòng 1 Winter Internship", "選考ステップ1（ES）締切"),
        _event("Vòng 2 (phỏng vấn AI)", "選考ステップ２（録画面接）締切", day="2099-01-25"),
        _event("Nộp ES", "①エントリーシート", day="2099-01-26"),
    ]
    account, other = store.add("dummy A"), store.add("dummy B")
    store.add_events(account, steps)
    assert [e.topic for e in store.events(account)] == ["intern", "intern", "senko"]
    store.add_events(other, [_event("Vòng 2", "選考ステップ2 締切")])
    assert store.events(other)[0].topic == "senko"  # công ty khác thì không liên quan
    # Trang con chỉ ghi vòng 2 làm AI tưởng là 本選考
    again = _event("Vòng 2", "選考ステップ２（録画面接）締切", day="2099-01-25", topic="senko")
    assert store.add_events(account, [again]) == []
    assert store.events(account)[1].topic == "intern"


def test_wrong_guesses_are_fixed_once(tmp_path):
    path = tmp_path / "old.db"
    store = Store(path)
    account = store.add("dummy")
    for i, topic in enumerate(("intern", "senko", "senko")):
        event = _event(f"Vòng {i}", f"選考ステップ{i} 締切", topic=topic)
        event.sorted_by_user = i == 2
        store.add_events(account, [event])
    store.set_setting("steps_sorted", "")
    store.close()
    store = Store(path)
    assert [e.topic for e in store.events()] == ["intern", "intern", "senko"]
    store.close()


def test_deadline_of_the_other_track_is_not_a_move(store):
    account = store.add("dummy")
    store.add_events(account, [_event("Nộp ES", track="bun")], find_moves=True)
    store.add_events(account, [_event("Nộp ES", track="ri", day="2099-01-25")], find_moves=True)
    assert [e.moved_from for e in store.events()] == [0, 0]


def test_old_events_get_labels(tmp_path):
    path = tmp_path / "old.db"
    store = Store(path)
    store.add_events(store.add("dummy"), [_event("Nộp ES", "【技術系】冬インターンシップ")])
    store.close()
    with sqlite3.connect(path) as db:
        for column in ("track", "topic", "sorted_by_user"):
            db.execute(f"ALTER TABLE events DROP COLUMN {column}")
    db.close()
    store = Store(path)
    assert [(e.track, e.topic) for e in store.events()] == [("ri", "intern")]
    store.close()


def test_view(store):
    common, bun, ri = (Event("event", "2099-01-01", "", "x", track=t) for t in ("", "bun", "ri"))
    ri.account_id = 7
    View("bun", frozenset({7, 8})).save(store)
    view = View.load(store)
    assert view == View("bun", frozenset({7, 8}))
    assert [view.in_track(e) for e in (common, bun, ri)] == [True, True, False]
    assert not View("", frozenset({7})).shows(ri) and View("ri").shows(ri)


def test_groups_by_topic():
    now = datetime.now()

    def at(days: float, topic: str, status: str = "open") -> Event:
        when = now + timedelta(days=days)
        return Event("deadline", f"{when:%Y-%m-%d}", "", topic, topic=topic, status=status)

    late, soon, talk = at(-3, "intern"), at(30, "intern"), at(1, "seminar")
    done, old = at(2, "senko", "done"), at(-40, "senko")
    assert group_topics([old, late, talk, done, soon], now) == [
        ("Intern", [late, soon]),
        ("Seminar", [talk]),
        ("Đã xong", [done]),
    ]


def test_dashboard_filters(window, store, wait):
    from PySide6.QtWidgets import QLabel

    from shuukatsu.ui.dashboard import EventRow

    board = window.dashboard
    first, second = store.add("dummy A"), store.add("dummy & B")
    day = (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%d")
    store.add_events(
        first,
        [
            _event("ES bun", day=day, track="bun", topic="senko"),
            _event("ES ri", day=day, track="ri", topic="senko"),
        ],
    )
    store.add_events(second, [_event("Intern chung", day=day, topic="intern")])
    window.show_dashboard()

    def titles() -> set[str]:
        rows = [r for r in board.findChildren(EventRow) if r.isVisibleTo(board)]
        return {r.findChild(QLabel, "eventTitle").text() for r in rows}

    wait(lambda: len(titles()) == 3)
    assert board.update_button.text() == "Cập nhật tất cả"
    assert "Đang ẩn" not in board.summary.text()

    board.tracks["bun"].click()
    wait(lambda: titles() == {"ES bun", "Intern chung"})
    assert board.update_button.text() == "Cập nhật Bunkei"
    assert "Đang ẩn 1 việc của Rikei." in board.summary.text()
    assert window.sidebar.badge.text() == "2"

    board.companies.boxes[second].click()
    wait(lambda: titles() == {"ES bun"})
    assert board.companies.text() == "1/2 công ty"
    assert "1 việc của Rikei và 1 việc của công ty bỏ chọn" in board.summary.text()
    assert len(board._cards) == 1 and window.sidebar.badge.text() == "1"

    # Người dùng tự xếp lại: đổi sang khối kia thì biến khỏi khối đang xem
    event = next(e for e in store.events() if e.title == "ES bun")
    row = next(r for r in board.findChildren(EventRow) if r.isVisibleTo(board))
    row.labels_changed.emit(event.id, "ri", "senko")
    wait(lambda: titles() == set())
    board.tracks[""].click()
    board.companies._set_all(True)
    wait(lambda: len(titles()) == 3)
    board.topics["intern"].click()
    wait(lambda: titles() == {"Intern chung"})
    assert board.topics["senko"].text() == "Senko 2"


# --- trạng thái công ty ---
def test_company_that_was_entered_is_not_unknown(store):
    account = store.add("dummy")
    assert store.stages() == {account: ""}
    store.record_top_page(account, "マイページ")
    store.suggest_stage(account, "entry")
    assert store.stages() == {account: "entry"} and store.account(account).stage_hint == ""
    store.set_stage(account, "test")
    assert store.stages() == {account: "test"}


def test_status_follows_the_chosen_track(store):
    account = store.add("dummy")
    raw = (
        '{"buoc": "khong_ro", "tinh_trang": {"bun": "Đang nhận ES", "ri": "Đang nhận entry"},'
        ' "su_kien": []}'
    )
    ai_job.save_summary(store, account, "dummy", "dummy", raw, {}, mark="dummy")
    company = store.account(account)
    assert View("ri").status(company) == "Đang nhận entry"
    assert View("bun").status(company) == "Đang nhận ES"
    assert View().status(company) == "Bunkei: Đang nhận ES. Rikei: Đang nhận entry"
    store.update(account, status_bun="Đang nhận entry")
    assert View().status(store.account(account)) == "Đang nhận entry"


def test_odd_status_from_ai_is_ignored():
    for odd in ('"x"', "null", '["bun"]', '{"khác": "x"}'):
        found = check(json.loads(f'{{"tinh_trang": {odd}, "su_kien": []}}'), {}, TODAY)
        assert found["tinh_trang"] == {"bun": "", "ri": ""} and found["su_kien"] == []


def test_same_slot_is_one_event(store):
    account = store.add("dummy")

    def talk(title, original, time="08:30", kind="event"):
        return Event(kind, "2099-02-17", time, title, original, topic="intern")

    store.add_events(account, [talk("Intern 3 ngày", "3daysインターン")], find_moves=True)
    again = [talk("Thực tập online", "オンライン開催"), talk("Buổi khác", "別の回", "13:30")]
    store.add_events(account, again, find_moves=True)
    assert len(store.events()) == 2
    # Nhiều hạn chót khác nhau cùng rơi vào một giờ là chuyện thường
    due = [talk(t, t, "23:59", "deadline") for t in ("ES提出", "適性検査")]
    store.add_events(account, due, find_moves=True)
    assert len(store.events()) == 4


def test_old_holidays_and_duplicates_are_hidden_once(tmp_path):
    path = tmp_path / "dummy.db"
    old = Store(path)
    account = old.add("dummy")
    for title, original in (
        ("Công ty nghỉ lễ", "年末年始休暇"),
        ("Intern A", "インターンA"),
        ("Intern B", "インターンB"),
    ):
        event = Event("event", "2099-02-17", "08:30", title, original, topic="intern")
        old.add_events(account, [event])
    with old._db:
        old._db.execute("UPDATE events SET status = 'open'")
        old._db.execute("DELETE FROM settings WHERE key = 'events_tidied'")
    old.close()
    new = Store(path)
    assert [e.title for e in new.events() if e.status == "open"] == ["Intern A"]
    assert new.get_setting("events_tidied") == "1"
    new.close()


def test_ai_points_at_the_saved_event_it_repeats(store):
    account = store.add("dummy")
    store.add_events(account, [_event("Nộp ES", "【事務系】エントリーシート", topic="senko")])
    (old,) = store.events()
    assert ai_job.already_told(store, account)["su_kien"][0]["so"] == old.id

    def read(**changed):
        """AI đọc lại, viết khác cả tên lẫn câu gốc."""
        item = {
            "loai": "deadline", "ngay": "2099-01-21", "gio": "23:59", "viec": "Gửi 書類",
            "goc": "ご提出 締切日 1月21日", "nhom": "senko", "khoi": "chung", "trung": old.id,
        }  # fmt: skip
        (event,) = events_of(check({"su_kien": [item | changed]}, {}, TODAY))
        return store.add_events(account, [event], find_moves=True)

    assert read() == [] and read(gio="") == []
    # AI chỉ nhầm thì vẫn ghi: loại, giờ khác nhau, số không có thật, không phải số
    wrong = [{"loai": "event"}, {"gio": "10:00"}, {"trung": 999}, {"trung": True}, {"trung": "1"}]
    for n, changed in enumerate(wrong):
        assert len(read(viec=f"Việc {'abcde'[n]}", goc=f"別{'甲乙丙丁戊'[n]}", **changed)) == 1
    # Hai mục trong một lần đọc không cùng nhận một việc cũ
    twins = [_event(name, name, topic="senko") for name in ("Bài P", "Bài Q")]
    for event in twins:
        event.twin = old.id
    assert [e.title for e in store.add_events(account, twins, find_moves=True)] == ["Bài Q"]


def test_ai_points_at_an_event_that_moved(store):
    account = store.add("dummy")
    store.add_events(account, [_event("Nộp ES", "ES締切")])
    (old,) = store.events()
    moved = _event("Hạn gửi 書類", "書類提出", day="2099-01-28")
    moved.twin = old.id
    store.add_events(account, [moved], find_moves=True)
    assert [e.moved_from for e in store.events()] == [0, old.id]  # hỏi người dùng, không tự thay


def test_events_saved_twice_are_hidden_once(tmp_path):
    path = tmp_path / "dummy.db"
    old = Store(path)
    account = old.add("dummy")

    def course(title, original):
        return Event("event", "2099-02-22", "", title, original, topic="intern")

    for event in (
        _event("Nộp ES 事務系", "【事務系】エントリーシート", topic="senko", track="bun"),
        _event("Gửi ES đợt chung", "ご提出 締切", topic="senko", track="bun"),  # trùng
        _event("Nộp ES thực tập", "インターン応募", topic="intern"),
        _event("Làm test SPI", "受検締切", topic="intern"),  # cùng hạn nhưng là bước khác
        course("Khóa A", "A設計コース 日程:2月22日(月)"),
        course("Khóa A (Osaka)", "■ A設計コース (工場向け) 日程:2月22日(月) 場所:大阪"),  # trùng
        course("Khóa B", "■ B設計コース 日程:2月22日(月) 場所:大阪"),
    ):
        old.add_events(account, [event])
    same_quote = [course("Khóa C", "別日程 2月22日"), course("Khóa D", "別日程 2月22日")]
    old.add_events(account, same_quote)
    assert len(old.events()) == 9
    with old._db:
        old._db.execute("DELETE FROM settings WHERE key = 'twins_tidied'")
    old.close()
    new = Store(path)
    hidden = {e.title for e in new.events() if e.status == "hidden"}
    assert hidden == {"Gửi ES đợt chung", "Khóa A (Osaka)"}
    new.close()


def test_mails_read_by_the_old_version_are_read_again_once(tmp_path):
    path = tmp_path / "dummy.db"
    old = Store(path)
    account = old.add("dummy")
    old.mark_mails(account, ["dummy-1", "dummy-2"])
    with old._db:
        old._db.execute("DELETE FROM settings WHERE key = 'mails_reread'")
    old.close()
    new = Store(path)
    assert new.known_mails(account) == set() and new.account(account).name == "dummy"
    new.mark_mails(account, ["dummy-1"])
    new.close()
    again = Store(path)
    assert again.known_mails(account) == {"dummy-1"}
    again.close()


def test_holiday_is_not_work():
    assert is_holiday("冬期休暇のお知らせ", "") and is_holiday("", "Văn phòng nghỉ lễ cuối năm")
    assert not is_holiday("冬期インターンシップ", "Thực tập mùa đông")
