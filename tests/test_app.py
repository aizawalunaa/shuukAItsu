"""Phần không cần trình duyệt: lưu trữ, import Excel, lọc thông tin, gọi AI, adapter, log lỗi."""

import sqlite3
import sys
from datetime import datetime
from urllib.parse import parse_qs, urlsplit

import openpyxl
import pytest
from conftest import LOGIN_ID, SECRET

from shuukatsu import ai, excel_import, ics, news, vault
from shuukatsu.adapters import AXOL, GENERIC, IWEB, SNAR, find_adapter
from shuukatsu.redact import redact, strip_url
from shuukatsu.store import Event, Store
from shuukatsu.ui.dashboard import due_soon, group_events


@pytest.fixture
def excel(tmp_path):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["cty", "account", "pass", "mypage"])
    sheet.append(["dummy A", 12345678, SECRET, "https://a.example.jp/login"])
    sheet.append(["dummy B", LOGIN_ID, "dummy-b", "マイページはこちら"])
    sheet["D3"].hyperlink = "https://b.example.jp/login"
    sheet["D3"].value = "マイページはこちら"
    sheet.append(["dummy C", "dummy-c-id", "dummy-c", None])
    sheet.append([None, "dummy-lac", "dummy-lac", None])
    sheet.append([None, None, None, None])
    path = tmp_path / "dummy.xlsx"
    book.save(path)
    return path


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        (
            "企業名 マイページURL ログインID パスワード",
            {"name": 0, "url": 1, "login_id": 2, "password": 3},
        ),
        ("会社ID 会社名 ログインID PW", {"name": 1, "login_id": 2, "password": 3}),
        ("マイページID マイページ 企業", {"login_id": 0, "url": 1, "name": 2}),
        ("ログインURL ﾛｸﾞｲﾝＩＤ ログインパスワード", {"url": 0, "login_id": 1, "password": 2}),
        ("ID company link pass", {"login_id": 0, "name": 1, "url": 2, "password": 3}),
        ("会員ID ユーザーID", {"login_id": 1}),  # tên rõ hơn thắng, dù đứng sau
        ("user_id video 備考", {"login_id": 0}),
        ("tên_đăng_nhập", {"login_id": 0}),
    ],
)
def test_guess_columns(headers, expected):
    assert excel_import.guess_mapping(headers.split()) == expected


def test_vietnamese_login_column():
    headers = ["Tên đăng nhập", "Tên", "Mật khẩu"]
    assert excel_import.guess_mapping(headers) == {"login_id": 0, "name": 1, "password": 2}


def test_import_excel(store, excel, data):
    headers = excel_import.read_headers(excel)
    mapping = excel_import.guess_mapping(headers)
    assert mapping == {"name": 0, "login_id": 1, "password": 2, "url": 3}
    result = excel_import.import_accounts(store, excel, mapping)
    assert (result.added, result.updated) == (3, 0)
    assert result.without_url == ["dummy C"]
    assert result.skipped_rows == [5]
    a, b, _ = store.accounts()
    assert (a.login_id, a.url) == ("12345678", "https://a.example.jp/login")
    assert b.url == "https://b.example.jp/login"  # lấy từ hyperlink
    assert vault.get_password(a.id) == SECRET
    # Mật khẩu không được nằm trong thư mục dữ liệu
    for path in data.rglob("*"):
        if path.is_file():
            assert b"dummy-b" not in path.read_bytes()


def test_import_again_keeps_app_data(store, excel):
    mapping = excel_import.guess_mapping(excel_import.read_headers(excel))
    excel_import.import_accounts(store, excel, mapping)
    a, _, c = store.accounts()
    store.update(a.id, note="ghi chú", login_fails=2)
    store.update(c.id, url="https://c.example.jp/")
    result = excel_import.import_accounts(store, excel, mapping)
    assert (result.added, result.updated, result.without_url) == (0, 3, [])
    assert store.account(a.id).note == "ghi chú"
    assert store.account(a.id).login_fails == 2  # mật khẩu không đổi thì vẫn chặn
    assert store.account(c.id).url == "https://c.example.jp/"


def test_secrets_are_not_shown_when_printing_objects(store, excel):
    mapping = excel_import.guess_mapping(excel_import.read_headers(excel))
    rows, _ = excel_import.read_rows(excel, mapping)
    assert "12345678" not in repr(rows) and SECRET not in repr(rows)
    account = store.account(store.add("dummy", login_id=LOGIN_ID))
    assert LOGIN_ID not in repr(account)


def test_account_ids_are_never_reused(store):
    first = store.add("dummy 1")
    store.delete(first)
    assert store.add("dummy 2") != first


@pytest.mark.parametrize(
    ("url", "adapter"),
    [
        ("https://axol.jp/zw/s/sample_28/mypage/login", AXOL),
        ("https://axol.jp/zw/s/sample_28/entry/", GENERIC),
        ("https://mypage.1234.i-webs.jp/sample2028/", IWEB),
        ("https://sample.i-web.jpn.com/2028/", IWEB),
        ("https://mypage.1234.i-webs.jp.example.com/sample2028/", GENERIC),
        ("https://sample.snar.jp/login.aspx", SNAR),
        ("https://sample-snar.jp/login.aspx", GENERIC),
        ("https://axol.jp.example.com/zw/s/sample_28/mypage/login", GENERIC),
        ("https://example.com/?u=axol.jp/zw/s/sample_28/mypage/login", GENERIC),
    ],
)
def test_find_adapter(url, adapter):
    assert find_adapter(url) is adapter


def test_redact():
    text = (
        f"ID {LOGIN_ID.upper()} / ＤＵＭＭＹ－ｉｄ－７７ / {SECRET}\n"
        "https://example.jp/top?sid=dummyvalue#x session_id=dummyvalue123 締切 2027/01/31 ①"
    )
    out = redact(text, [LOGIN_ID, SECRET, ""])
    assert "77" not in out and "７７" not in out and "dummyvalue" not in out and SECRET not in out
    assert "https://example.jp/top" in out and "締切 2027/01/31 ①" in out


def test_strip_url_drops_user_info():
    assert strip_url("https://dummy:dummy@example.jp/a?b=c#d") == "https://example.jp/a"


def test_old_database_gets_new_columns(tmp_path):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript(
        """CREATE TABLE accounts (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE,
        url TEXT NOT NULL DEFAULT '', login_id TEXT NOT NULL DEFAULT '',
        note TEXT NOT NULL DEFAULT '', favorite INTEGER NOT NULL DEFAULT 0, last_viewed TEXT,
        login_fails INTEGER NOT NULL DEFAULT 0, terms_ok INTEGER NOT NULL DEFAULT 0);
        INSERT INTO accounts (name, terms_ok) VALUES ('dummy', 1);"""
    )
    old.close()
    for _ in range(2):  # mở lần hai không được lỗi vì cột đã có
        store = Store(path)
        account = store.accounts()[0]
        assert (account.name, account.terms_ok, account.stage) == ("dummy", True, "")
        store.close()


def test_moved_event_is_asked_not_assumed(store):
    account = store.add("dummy")
    talk = Event("event", "2099-01-14", "13:00", "Buổi giới thiệu", "会社説明会 1/14")
    test = Event("deadline", "2099-02-01", "", "Làm test", "適性検査")
    store.add_events(account, [talk, test], find_moves=True)
    # Cả hai ngày cùng có trên trang: là hai buổi, không phải dời
    other = Event("event", "2099-01-18", "13:00", "Buổi giới thiệu", "会社説明会 1/18")
    store.add_events(account, [talk, other], find_moves=True)
    assert not any(e.moved_from for e in store.events())
    # Chỉ còn ngày mới
    moved = Event("deadline", "2099-02-08", "", "Làm bài test", "適性検査")
    store.add_events(account, [moved], find_moves=True)
    new = store.events()[-1]
    old = next(e for e in store.events() if e.day == "2099-02-01")
    assert new.moved_from == old.id
    store.answer_move(new.id, moved=True)
    status = {e.day: (e.status, e.moved_from) for e in store.events()}
    assert status["2099-02-01"] == ("hidden", 0) and status["2099-02-08"] == ("open", 0)


def test_stage_hint_needs_confirmation(store):
    account = store.add("dummy")
    store.suggest_stage(account, "es")
    assert (store.account(account).stage, store.account(account).stage_hint) == ("", "es")
    store.reject_stage_hint(account)
    store.suggest_stage(account, "es")  # đã bác thì không hỏi lại
    assert store.account(account).stage_hint == ""
    store.suggest_stage(account, "interview")
    store.set_stage(account, "interview")
    store.suggest_stage(account, "interview")
    assert (store.account(account).stage, store.account(account).stage_hint) == ("interview", "")


def test_news_ignores_noise():
    first = "お知らせ\n前回ログイン：2027/01/01 10:00\n締切まであと3日\nＥＳ　提出"
    second = "お知らせ\n前回ログイン：2027/01/05 09:00\n締切まであと1日\nES 提出\n面接のご案内"
    known = news.clean_lines(first)
    assert known == ["お知らせ", "ES 提出"]
    assert news.new_lines(known, second) == ["面接のご案内"]
    assert news.fingerprint(first) == news.fingerprint(second.replace("\n面接のご案内", ""))


def test_calendar_file():
    events = [
        Event("deadline", "2027-01-31", "23:59", "Nộp ES; gấp, nhớ", "ES提出締切" * 12, id=1),
        Event("event", "2027-02-01", "", "Tham quan", id=2),
        Event("selection", "2027-02-02", "08:30", "一次面接", id=3),
    ]
    for event in events:
        event.account_id = 5
    text = ics.build(events, {5: "dummy電機"})
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))
    lines = text.replace("\r\n ", "").split("\r\n")
    assert "SUMMARY:Hạn 23:59: Nộp ES\\; gấp\\, nhớ (dummy電機)" in lines
    assert "DTSTART:20270131T142900Z" in lines and "DTEND:20270131T145900Z" in lines  # giờ Nhật
    assert "DTSTART;VALUE=DATE:20270201" in lines and "DTEND;VALUE=DATE:20270202" in lines
    assert "DTSTART:20270201T233000Z" in lines
    assert lines.count("BEGIN:VEVENT") == lines.count("END:VEVENT") == 3


def test_google_calendar_link():
    def fields(event):
        url = urlsplit(ics.google_url(event, "dummy電機 & Co"))
        assert (url.scheme, url.netloc) == ("https", "calendar.google.com")
        return {k: v[0] for k, v in parse_qs(url.query).items()}

    due = fields(Event("deadline", "2027-01-31", "23:59", "Nộp ES + ảnh", "ES提出締切"))
    assert due["text"] == "Hạn 23:59: Nộp ES + ảnh (dummy電機 & Co)"
    assert due["dates"] == "20270131T142900Z/20270131T145900Z"  # giờ Nhật
    assert due["details"] == "Hạn chót\ndummy電機 & Co\nES提出締切"
    assert fields(Event("event", "2027-02-01", "", "Tham quan"))["dates"] == "20270201/20270202"


def test_answers_survive_company_deletion(store):
    account = store.add("dummy")
    store.save_answer(None, account, "志望動機", "bản nháp", 400)
    answer = store.answers()[0]
    store.save_answer(answer.id, account, "志望動機", "bản sửa", 400)
    assert [a.text for a in store.answers()] == ["bản sửa"]
    store.delete(account)
    assert store.answers()[0].account_id is None
    store.delete_answer(answer.id)
    assert store.answers() == []


def test_events_are_not_duplicated_and_keep_status(store):
    account = store.add("dummy")
    es = Event("deadline", "2027-01-31", "23:59", "Nộp ES", "ES提出締切")
    assert len(store.add_events(account, [es])) == 1
    store.set_event_status(store.events()[0].id, "done")
    again = Event("deadline", "2027-01-31", "23:59", "Hạn nộp đơn ES", "エントリー ＥＳ提出締切")
    other = Event("deadline", "2027-01-31", "23:59", "Làm test", "適性検査受検期限")
    assert len(store.add_events(account, [again, other])) == 1
    assert [e.status for e in store.events()] == ["done", "open"]
    store.delete(account)
    assert store.events() == []


def test_dashboard_groups():
    now = datetime(2027, 1, 10, 12, 0)
    events = [
        Event("deadline", "2026-12-01", "", "quá cũ"),
        Event("event", "2027-01-09", "", "sự kiện đã qua"),
        Event("deadline", "2027-01-09", "", "trễ"),
        Event("deadline", "2027-01-10", "", "hôm nay"),
        Event("event", "2027-01-17", "10:00", "tuần này"),
        Event("event", "2027-01-18", "10:00", "sau"),
        Event("event", "2027-01-18", "10:00", "ẩn", status="hidden"),
        Event("event", "2027-01-18", "10:00", "xong", status="done"),
    ]
    groups = {name: [e.title for e in items] for name, items in group_events(events, now)}
    assert groups == {
        "Đã quá hạn": ["trễ"],
        "Hôm nay": ["hôm nay"],
        "7 ngày tới": ["tuần này"],
        "Sau đó": ["sau"],
        "Đã xong": ["xong"],
    }
    assert due_soon(events, now) == 2


def test_runner_uses_utf8_and_reports_errors(tmp_path):
    echo = "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"
    out = ai.Runner().run([sys.executable, "-c", echo], "締切 hạn chót", str(tmp_path))
    assert out == "締切 hạn chót"
    with pytest.raises(ai.AIError, match="mã 3"):
        ai.Runner().run([sys.executable, "-c", "import sys; sys.exit(3)"], "", str(tmp_path))
    cancelled = ai.Runner()
    cancelled.cancel()
    with pytest.raises(ai.AIError, match="hủy"):
        cancelled.run([sys.executable, "-c", ""], "", str(tmp_path))


def test_missing_ai_program(monkeypatch):
    monkeypatch.setattr(ai.shutil, "which", lambda _name: None)
    for name in ("gemini", "claude", "codex"):
        with pytest.raises(ai.AIError, match="Không tìm thấy"):
            ai.make_provider(name).ask("x", ai.Runner())


def test_gemini_answer():
    assert ai.Gemini._parse('{"status": "SUCCESS", "response": " chào "}') == "chào"
    with pytest.raises(ai.AIError):
        ai.Gemini._parse('{"status": "ERROR", "response": ""}')


def test_crash_log_has_no_error_text(data):
    from shuukatsu import diagnostics, errors

    diagnostics.turn(True)
    try:
        raise ValueError(SECRET)
    except ValueError as error:
        errors.hook(type(error), error, error.__traceback__)
    log = (data / "logs" / "events.jsonl").read_text(encoding="utf-8")
    assert "ValueError" in log and "dummy-pw" not in log
