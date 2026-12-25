"""Tự đăng nhập trong trình duyệt nhúng thật, với site giả (xem conftest)."""

from datetime import datetime, timedelta

import pytest
from conftest import AXOL, LOGIN_ID, SECRET, SITE

from shuukatsu import vault


def value_of(session, wait, selector):
    got = []
    session.view.page().runJavaScript(
        f"document.querySelector({selector!r}).value", 0, lambda v: got.append(v)
    )
    wait(lambda: got)
    return got[0]


@pytest.mark.parametrize(
    ("page", "id_field", "password_field", "post_path"),
    [("basic", "f1", "f2", "/login"), ("with_other_buttons", "user_code", "user_pw", "/auth")],
)
def test_generic_login(
    open_site, site, store, wait, settle, page, id_field, password_field, post_path
):
    session = open_site(f"{SITE}/{page}")
    wait(lambda: site.posts and session.flow.logged_in, what="đăng nhập xong")
    settle()
    # Đúng 1 lần gửi, đúng form login: không nút nào khác ở trang login hay mypage bị bấm
    assert [path for path, _ in site.posts] == [post_path]
    assert site.posts[0][1][id_field] == LOGIN_ID
    assert site.posts[0][1][password_field] == SECRET
    assert store.account(session.account_id).login_fails == 0


def test_axol_first_time_leaves_consent_button_to_user(open_site, site, store, wait, settle):
    session = open_site(AXOL)
    wait(lambda: "đồng ý điều khoản" in session.last_message)
    settle()
    assert site.posts == []
    assert value_of(session, wait, "input[name=id]") == LOGIN_ID
    assert value_of(session, wait, "input[name=password]") == SECRET

    # Người dùng tự bấm và vào được mypage: từ đó app được tự bấm
    session.view.page().runJavaScript("document.querySelector('[data-test=login]').click()", 0)
    wait(lambda: session.flow.logged_in)
    assert store.account(session.account_id).terms_ok


def test_axol_clicks_own_login_not_mynavi(open_site, site, wait, settle):
    session = open_site(AXOL, terms_ok=True)
    wait(lambda: session.flow.logged_in)
    settle()
    assert [path for path, _ in site.posts] == ["/zw/s/sample_28/mypage/login"]
    assert site.posts[0][1]["id"] == LOGIN_ID
    assert site.posts[0][1]["submit"] == "規約に同意してログイン"


@pytest.mark.parametrize(
    ("url", "id_field", "password_field", "post_path"),
    [
        (
            "https://mypage.1234.i-webs.jp/iweb",
            "gksid",
            "gkspw",
            "/sample2028/applicant/login/check",
        ),
        ("https://sample.snar.jp/snar", "id", "password", "/mypage/loginCheck.aspx"),
    ],
)
def test_iweb_and_snar_login(
    open_site, site, wait, settle, url, id_field, password_field, post_path
):
    session = open_site(url)
    wait(lambda: session.flow.logged_in)
    settle()
    assert [path for path, _ in site.posts] == [post_path]
    fields = site.posts[0][1]
    assert (fields[id_field], fields[password_field]) == (LOGIN_ID, SECRET)
    assert "keeploginID_check" not in fields  # không tự đánh dấu ô "lưu ID"


@pytest.mark.parametrize(
    ("url", "failed_page", "fields"),
    [(f"{SITE}/basic", "failed", {}), (AXOL, "axol_failed", {"terms_ok": True})],
)
def test_two_failures_then_stop(
    window, open_site, site, store, wait, settle, url, failed_page, fields
):
    site.after_post = failed_page
    session = open_site(url, **fields)
    account_id = session.account_id
    wait(lambda: "không thành công" in session.last_message)
    session.go_home()  # về trang chủ không được làm app thử thêm lần nữa
    settle()
    assert len(site.posts) == 1

    window._close_session(account_id)
    window.open_account(account_id)
    session = window._sessions[account_id]
    wait(lambda: "thất bại 2 lần" in session.last_message)
    assert len(site.posts) == 2

    window._close_session(account_id)
    window.open_account(account_id)
    session = window._sessions[account_id]
    wait(lambda: "thất bại 2 lần" in session.last_message)
    settle()
    assert len(site.posts) == 2
    assert store.account(account_id).login_fails == 2


@pytest.mark.parametrize(
    ("page", "message"),
    [("captcha", "CAPTCHA"), ("one_time_code", "mã xác minh"), ("password_change", "")],
)
def test_pages_that_need_the_user_are_left_alone(open_site, site, wait, settle, page, message):
    session = open_site(f"{SITE}/{page}")
    wait(lambda: message in session.last_message)
    settle()
    assert site.posts == []


def test_code_after_login_is_not_counted_as_failure(open_site, site, store, wait):
    site.after_post = "one_time_code"
    session = open_site(f"{SITE}/basic")
    wait(lambda: "mã xác minh" in session.last_message)
    assert store.account(session.account_id).login_fails == 0


def test_no_password_saved(open_site, site, wait, settle):
    session = open_site(f"{SITE}/basic", secret="")
    wait(lambda: "Chưa có login ID hoặc mật khẩu" in session.last_message)
    settle()
    assert site.posts == []


def test_login_page_on_another_host_gets_nothing(open_site, site, wait, settle):
    from PySide6.QtCore import QUrl

    session = open_site(f"{SITE}/home_after_login")
    wait(lambda: session.visited)
    session.flow.attempted = session.flow.logged_in = False
    session.view.load(QUrl("https://phishing.example.com/basic"))
    wait(lambda: "không cùng địa chỉ" in session.last_message)
    settle()
    assert site.posts == []
    assert value_of(session, wait, "#f2") == ""


def test_after_logout_waits_for_home_button(open_site, site, wait, settle):
    from PySide6.QtCore import QUrl

    session = open_site(f"{SITE}/basic")
    wait(lambda: session.flow.logged_in and session.visited)
    session.view.load(QUrl(f"{SITE}/basic"))
    wait(lambda: "Bấm ⌂" in session.last_message)
    settle()
    assert len(site.posts) == 1
    session.go_home()
    wait(lambda: len(site.posts) == 2)


def test_fill_only_does_not_press(open_site, site, wait, settle):
    session = open_site(f"{SITE}/captcha")
    wait(lambda: "CAPTCHA" in session.last_message)
    session.fill_only()
    wait(lambda: value_of(session, wait, "#f2") == SECRET)
    settle()
    assert site.posts == []


def test_companies_do_not_share_cookies(window, store, wait):
    ids = [store.add(f"dummy {i}", f"{SITE}/home_after_login") for i in range(2)]
    for account_id in ids:
        window.open_account(account_id)
        session = window._sessions[account_id]
        wait(lambda session=session: session.visited)
    first, second = (window._sessions[i] for i in ids)
    assert first.profile.persistentStoragePath() != second.profile.persistentStoragePath()
    done = []
    first.view.page().runJavaScript("document.cookie = 'who=dummy1; max-age=600'", 0, done.append)
    wait(lambda: done)
    for session, expected in ((first, "who=dummy1"), (second, "")):
        got = []
        session.view.page().runJavaScript("document.cookie", 0, got.append)
        wait(lambda got=got: got)
        assert got[0] == expected


def test_summary_is_redacted_and_saved(window, open_site, store, wait, monkeypatch):
    from shuukatsu.ui import ai_job

    prompts = []

    class FakeAI:
        label = "AI giả"

        def ask(self, prompt, _runner):
            prompts.append(prompt)
            if "<cau_hoi>" in prompt.data:
                return '{"trich": [{"goc": "ない文", "nguon": "t1"}], "tra_loi": "Trả lời thử"}'
            return (
                '{"su_kien": [{"loai": "deadline", "ngay": "2099-01-31", "gio": "23:59",'
                ' "viec": "Nộp ES", "goc": "エントリーシート提出締切"}]}'
            )

    monkeypatch.setattr(ai_job, "make_provider", lambda *_: FakeAI())
    session = open_site(f"{SITE}/basic")
    wait(lambda: session.flow.logged_in and session.visited)
    session.view.page().runJavaScript(f"document.body.append(' 会員番号 {LOGIN_ID}')", 0)
    window.ai.summarize()
    wait(lambda: store.summaries(session.account_id))
    assert "エントリーシート提出締切" in prompts[0]
    assert LOGIN_ID not in prompts[0] and SECRET not in prompts[0]
    assert "31/01/2099 23:59" in window.ai.transcript()
    assert "su_kien" not in store.summaries(session.account_id)[0].text

    # Sự kiện lên dashboard, tóm tắt lại không bị trùng
    assert [e.title for e in store.events()] == ["Nộp ES"]
    window.ai.summarize()
    wait(lambda: len(store.summaries(session.account_id)) == 2)
    assert len(store.events()) == 1

    # Câu hỏi sau có kèm phần trao đổi trước
    window.ai.question.setPlainText(f"Khi nào? {LOGIN_ID}")
    window.ai._ask()
    wait(lambda: "Trả lời thử" in window.ai.transcript())
    assert "31/01/2099" in prompts[-1].data and LOGIN_ID not in prompts[-1]
    assert "ない文" in window.ai.transcript()  # câu trích không có trong trang thì phải nói


def test_dashboard(window, store, wait, monkeypatch):
    from PySide6.QtWidgets import QWidget

    from shuukatsu.store import Event
    from shuukatsu.ui.dashboard import EventRow

    first = store.add("dummy A")
    store.add_events(first, [Event("deadline", "2099-01-31", "", "Nộp ES")])
    store.add_events(first, [Event("event", "2099-02-01", "10:00", "説明会")])
    window.show_dashboard()

    def rows():
        return [
            r for r in window.dashboard.findChildren(EventRow) if r.isVisibleTo(window.dashboard)
        ]

    assert window.stack.currentWidget() is window.dashboard
    assert window.sidebar.pages["dashboard"].isChecked()
    wait(lambda: len(rows()) == 2)
    # Dựng lại bảng không được bật mảnh nào thành cửa sổ riêng, dù chỉ thoáng qua
    shown = []
    real = QWidget.setVisible
    monkeypatch.setattr(
        QWidget,
        "setVisible",
        lambda w, on: (shown.append(w) if on and w.isWindow() else 0, real(w, on)),
    )
    window.dashboard.refresh()
    assert shown == []
    window.dashboard._set_topic("seminar")
    wait(lambda: len(rows()) == 1)
    rows()[0].status_changed.emit(store.events()[1].id, "hidden")
    wait(lambda: store.events()[1].status == "hidden" and not rows())
    window.dashboard._set_topic("")
    wait(lambda: len(rows()) == 1)
    rows()[0].clicked.emit()
    assert "chưa có URL" in window.empty.label.text() and window._shown_id == first
    assert not window.sidebar.pages["dashboard"].isChecked()


def test_event_goes_to_google_calendar(window, store, wait, monkeypatch):
    from PySide6.QtWidgets import QToolButton

    from shuukatsu import ics
    from shuukatsu.store import Event
    from shuukatsu.ui import export

    opened = []
    monkeypatch.setattr(
        export.QDesktopServices,
        "openUrl",
        lambda url: opened.append(bytes(url.toEncoded()).decode()) or True,
    )
    account = store.add("dummy & 電機")
    store.add_events(account, [Event("deadline", "2099-01-31", "23:59", "Nộp ES + ảnh")])
    past = (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d")
    store.add_events(account, [Event("deadline", past, "", "việc đã qua")])
    window.show_dashboard()
    window.dashboard.refresh()
    tip = "Thêm vào Google Calendar"

    def buttons():
        found = window.dashboard.findChildren(QToolButton)
        return [b for b in found if b.toolTip() == tip and b.isVisibleTo(window.dashboard)]

    wait(lambda: len(buttons()) == 1)  # việc đã qua không có nút
    buttons()[0].click()
    event = next(e for e in store.events() if e.time)
    assert opened == [ics.google_url(event, "dummy & 電機")]
    assert window.stack.currentWidget() is window.dashboard  # không mở nhầm công ty


def test_layout_is_remembered(qapp, store):
    from shuukatsu.ui.main_window import MainWindow

    window = MainWindow(store)
    window.show()
    window.ai_toggle.setChecked(False)
    window.close()
    again = MainWindow(store)
    assert again.ai.isHidden() and not again.ai_toggle.isChecked()
    again.close()


def test_edit_and_delete_account(window, open_site, store, wait, data):
    session = open_site(f"{SITE}/home_after_login")
    account_id = session.account_id
    wait(lambda: session.visited)
    store.update(account_id, login_fails=2, terms_ok=True)
    fields = {"name": "dummy mới", "url": f"{SITE}/basic", "login_id": LOGIN_ID, "note": "ghi chú"}
    window.accounts.apply_edit(account_id, fields, "dummy-moi")
    account = store.account(account_id)
    assert (account.login_fails, account.terms_ok, account.note) == (0, False, "ghi chú")
    assert vault.get_password(account_id) == "dummy-moi"
    assert window._current is window._sessions[account_id] is not session  # mở lại với URL mới

    window.accounts.delete(account_id)
    assert store.accounts() == [] and vault.get_password(account_id) is None
    assert window.sidebar.list.count() == 0 and window._sessions == {}
    assert window.stack.currentWidget() is window.dashboard
    window.accounts.clean_deleted_profiles()


def test_search_and_company_without_url(window, store):
    store.add("見本サンプル", note="ES 1月")
    second = store.add("dummy điện tử")
    window.reload_list()
    window.sidebar.search.setText("1月")
    assert [window.sidebar.list.item(i).isHidden() for i in range(2)] == [False, True]
    window.open_account(second)
    assert "chưa có URL" in window.empty.label.text()
    assert store.account(second).last_viewed
