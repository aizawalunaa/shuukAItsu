"""Tin mới, cập nhật tất cả, thu nhỏ trang: chạy trong trình duyệt thật với site giả."""

import pytest
from conftest import AXOL, LOGIN_ID, SECRET, SITE

from shuukatsu import vault
from shuukatsu.ui import ai_job, updater


@pytest.fixture
def fake_ai(monkeypatch):
    monkeypatch.setattr(updater, "STUCK_AFTER", 1)
    prompts = []

    class FakeAI:
        label = "AI giả"

        def ask(self, prompt, _runner):
            prompts.append(prompt)
            return (
                '{"tin_moi": [{"y": "thử", "nguon": "t1", "khoi": "chung"}],'
                ' "buoc": "es", "buoc_goc": "マイページ",'
                ' "su_kien": [{"loai": "deadline", "ngay": "2099-01-31", "gio": "23:59",'
                ' "viec": "Nộp ES", "goc": "ES締切", "khoi": "chung"}],'
                ' "tra_loi": "Trả lời thử"}'
            )

    monkeypatch.setattr(ai_job, "make_provider", lambda *_: FakeAI())
    return prompts


@pytest.fixture
def add(store):
    def add(name, url, secret=SECRET, **fields):
        account_id = store.add(name, url, LOGIN_ID)
        store.update(account_id, **fields) if fields else None
        vault.set_password(account_id, secret) if secret else None
        return account_id

    return add


def update_all(window, store, wait):
    store.set_setting("update_all_mail_ok", "1")
    window._update_all()
    wait(lambda: not window.updater.running, timeout=25, what="cập nhật xong")
    return {o.company: (o.text, o.attention) for o in window.updater.outcomes}


def test_news_since_last_visit(window, open_site, site, store, wait):
    session = open_site(f"{SITE}/basic")
    wait(session.at_top, what="đọc xong trang đầu")
    assert store.unread_news() == {} and "Mới so với" not in window.ai.transcript()
    site.after_post = "home_updated"
    session.go_home()
    wait(session.at_top)
    # Dòng "lần đăng nhập trước" lần nào cũng khác nên không tính là tin mới
    assert window.ai.transcript().endswith("・2027/01/20 一次面接のご案内")
    assert store.unread_news() == {}  # đã hiện ra thì coi như đã xem


def test_news_waits_until_ai_panel_is_open(window, open_site, site, store, wait):
    window.ai_toggle.setChecked(False)
    session = open_site(f"{SITE}/basic")
    wait(session.at_top)
    site.after_post = "home_updated"
    session.go_home()
    wait(session.at_top)
    assert len(store.unread_news()[session.account_id]) == 1
    window.ai_toggle.setChecked(True)
    assert store.unread_news() == {} and "一次面接" in window.ai.transcript()


def test_update_all(window, store, site, wait, fake_ai, add):
    good = add("dummy tốt", f"{SITE}/basic")
    add("dummy captcha", f"{SITE}/captcha")
    add("dummy điều khoản", AXOL)
    add("dummy khóa", f"{SITE}/basic", login_fails=2)
    add("dummy chưa có URL", "")
    result = update_all(window, store, wait)

    assert result["dummy tốt"] == ("1 sự kiện mới. Không tìm thấy hộp thư.", False)
    assert "CAPTCHA" in result["dummy captcha"][0] and result["dummy captcha"][1]
    assert "bạn tự bấm" in result["dummy điều khoản"][0]
    assert "cần kiểm tra" in result["dummy khóa"][0]
    assert "dummy chưa có URL" not in result
    # Chỉ một lần gửi form, là form đăng nhập của công ty chạy được
    assert [path for path, _ in site.posts] == ["/login"]
    assert len(fake_ai) == 1 and LOGIN_ID not in fake_ai[0] and SECRET not in fake_ai[0]
    assert [e.title for e in store.events()] == ["Nộp ES"]
    assert store.account(good).stage_hint == "es" and store.account(good).stage == ""
    assert store.account(good).last_viewed is None
    # Các trang mở ngầm được đóng, người dùng vẫn ở dashboard
    assert window._sessions == {} and window.stack.currentWidget() is window.dashboard

    window.dashboard._close_report()
    window.dashboard.refresh()
    assert window.dashboard._report.isHidden()

    # Lần hai không có gì đổi thì không gọi AI. Có tin mới thì tóm tắt và đánh dấu công ty
    assert update_all(window, store, wait)["dummy tốt"] == (
        "Không có gì mới. Không tìm thấy hộp thư.",
        False,
    )
    assert len(fake_ai) == 1
    site.after_post = "home_updated"
    assert update_all(window, store, wait)["dummy tốt"] == (
        "1 dòng mới. Không tìm thấy hộp thư.",
        False,
    )
    assert len(fake_ai) == 2 and len(store.unread_news()[good]) == 1


def test_update_all_leaves_open_pages_alone(window, open_site, store, wait, fake_ai, site):
    session = open_site(f"{SITE}/basic")
    wait(session.at_top)
    session.view.page().runJavaScript("location.href = '/home_updated?dien-do-dang'", 0)
    wait(lambda: "dien-do-dang" in session.view.url().toString() and not session.at_top())
    before = len(session.loads)
    result = update_all(window, store, wait)
    assert "mở dở" in result["株式会社サンプル"][0] and fake_ai == []
    assert len(session.loads) - before <= 1  # chỉ là lần chuyển trang ở trên
    assert "dien-do-dang" in session.view.url().toString()


def test_update_all_reuses_and_keeps_visible_company(window, open_site, store, wait, fake_ai):
    session = open_site(f"{SITE}/basic")
    wait(session.at_top)
    assert update_all(window, store, wait)["株式会社サンプル"][1] is False
    assert window._current is session and not session.closed
    assert "thử" in window.ai.transcript()


def test_stop_and_delete_while_updating(window, store, wait, fake_ai, add):
    first = add("dummy 1", f"{SITE}/basic")
    add("dummy 2", f"{SITE}/basic")
    store.set_setting("update_all_mail_ok", "1")
    window._update_all()
    window.accounts.delete(first)
    window.updater.stop()
    wait(lambda: not window.updater.running)
    assert window._sessions == {} and fake_ai == []


def test_two_companies_at_once_but_never_on_one_system(window, store, wait, fake_ai, add):
    names = {
        add("dummy a1", f"{SITE}/basic"): "a",
        add("dummy a2", f"{SITE}/basic"): "a",
        add("dummy b1", "https://other.example.jp/basic"): "b",
        add("dummy b2", "https://other.example.jp/basic"): "b",
    }
    together = []

    def look():
        together.append(sorted(names[lane.account.id] for lane in window.updater._lanes))

    window.updater.changed.connect(look)
    result = update_all(window, store, wait)
    assert len(result) == 4 and not any(attention for _text, attention in result.values())
    assert ["a", "b"] in together and ["a", "a"] not in together and ["b", "b"] not in together
    assert max(map(len, together)) == 2
    assert window._sessions == {}


def test_system_of():
    axol = "https://axol.jp/zw/s/{}/mypage/login"
    assert updater.system_of(axol.format("a_28")) == updater.system_of(axol.format("b_28"))
    iweb = updater.system_of("https://mypage.1234.i-webs.jp/a/")
    assert iweb == updater.system_of("https://mypage.5678.i-webs.jp/b/") != "generic"
    assert updater.system_of("https://a.example.jp/x") == updater.system_of(
        "https://a.example.jp/y"
    )
    assert updater.system_of("https://a.example.jp/") != updater.system_of("https://b.example.jp/")


@pytest.mark.parametrize(("page", "shrinks"), [("wide", True), ("stretchy", False)])
def test_page_is_shrunk_to_fit(window, open_site, store, wait, settle, page, shrinks):
    window.resize(1080, 900)
    session = open_site(f"{SITE}/{page}")
    settle(1.2)
    zoom, width = session.view.zoomFactor(), session.view.width()
    if shrinks:
        assert zoom == pytest.approx(width / 960, abs=0.03)
        window.web_bar.fit_button.setChecked(False)
        settle(0.6)
    assert session.view.zoomFactor() == pytest.approx(1.0)
