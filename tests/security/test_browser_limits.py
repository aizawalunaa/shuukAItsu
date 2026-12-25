"""Trang mypage không được lấy thêm thông tin, phủ cửa sổ hay mở app khác."""

import json

import pytest
from conftest import SITE
from PySide6.QtCore import QObject, QPoint, Qt, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtTest import QTest

from shuukatsu import person

WHO = {
    "family": "見本",
    "given": "dummy太郎",
    "email": "dummy@example.jp",
    "mobile": "090-0000-0000",
    "birth": "2003-04-15",
    "zip": "000-0000",
    "pref": "東京都",
    "city": "千代田区",
    "street": "dummy1-2-3",
}
FORM = """<meta charset=utf-8><h1>お問い合わせ</h1><form><table>
<tr><th>氏名（姓）</th><td><input name=a></td></tr>
<tr><th>氏名（名）</th><td><input name=b></td></tr>
<tr><th>メールアドレス</th><td><input name=c></td></tr>
<tr><th>都道府県</th><td><input name=g></td></tr></table>
<div style="{}"><table>
<tr><th>携帯電話</th><td><input name=d></td></tr>
<tr><th>郵便番号</th><td><input name=f></td></tr>
<tr><th>市区町村</th><td><input name=h></td></tr>
<tr><th>町名・番地</th><td><input name=i></td></tr></table></div></form>"""


@pytest.fixture
def filled(site, open_site, wait, settle, store):
    def filled(style: str) -> dict[str, str]:
        person.save(store, WHO)
        site.html["/form"] = FORM.format(style)
        session = open_site(f"{SITE}/form")
        settle(1.5)
        got = []
        code = "JSON.stringify(Object.fromEntries([...document.forms[0]].map(e=>[e.name,e.value])))"
        session.view.page().runJavaScript(code, 0, got.append)
        wait(lambda: got)
        return {name: value for name, value in json.loads(got[0]).items() if value}

    return filled


def test_control_visible_form_is_filled(filled):
    assert set(filled("color:black")) == set("abcdfghi")


@pytest.mark.parametrize(
    "style",
    [
        "opacity:0",
        "opacity:0.01",
        "filter:opacity(0)",
        "position:absolute;left:-9999px",
        "position:absolute;top:-9999px",
        "height:0;overflow:hidden",
        "position:absolute;clip-path:inset(50%)",
    ],
)
def test_fields_the_user_cannot_see_stay_empty(filled, style):
    assert set(filled(style)) == set("abcg")


DRAWN = """<meta charset=utf-8><form><table>
<tr><th>氏名（姓）</th><td><input name=a></td></tr>
<tr><th>氏名（名）</th><td><input name=b></td></tr>
<tr><th>メールアドレス</th><td><input name=c></td></tr>
<tr><th>都道府県</th><td><div style="position:relative;width:200px;height:30px">
<select name=d style="opacity:0;position:absolute;left:0;top:0;width:200px;height:30px">
<option value="">選択<option value=13>東京都<option value=14>神奈川県</select>選択</div></td></tr>
</table></form>"""


def test_select_redrawn_with_css_is_still_filled(filled, monkeypatch):
    """Ô select trong suốt nằm trên hình vẽ là cách trang trí thường gặp, không phải giấu ô."""
    monkeypatch.setitem(globals(), "FORM", DRAWN)
    assert filled("")["d"] == "13"


# --- cửa sổ con ---
def shown(session) -> list:
    return [view for view in session._popups if view.isVisible()]


def test_page_cannot_open_endless_windows(site, open_site, settle):
    site.html["/many"] = f"<script>for (let i = 0; i < 12; i++) open('{SITE}/x?' + i)</script>"
    session = open_site(f"{SITE}/many")
    settle(1.5)
    assert len(shown(session)) <= 5


def test_window_title_starts_with_the_real_host(site, open_site, settle):
    site.html["/one"] = "<script>open('https://other.example.jp/fake')</script>"
    site.html["/fake"] = "<title>mypage.example.jp ログイン</title><p>x</p>"
    session = open_site(f"{SITE}/one")
    settle(1.5)
    assert shown(session)[0].windowTitle().startswith("other.example.jp")


class Catcher(QObject):
    def __init__(self):
        super().__init__()
        self.seen = []

    @Slot("QUrl")
    def got(self, url):
        self.seen.append(url.toString())


def test_closed_windows_do_not_count(site, open_site, settle):
    site.html["/x"] = "<p>x</p>"
    session = open_site(f"{SITE}/x")
    for _ in range(7):
        session.view.page().runJavaScript(f"window.open('{SITE}/x')")
        settle(0.3)
        assert len(shown(session)) == 1
        shown(session)[0].close()


# --- link mở app khác ---
@pytest.mark.parametrize("agree", [False, True])
def test_link_does_not_start_another_app_without_asking(
    site, open_site, settle, monkeypatch, agree
):
    from PySide6.QtWidgets import QMessageBox

    asked = []

    def answer(*args, **_kwargs):
        asked.append(args[2])
        return QMessageBox.StandardButton.Yes if agree else QMessageBox.StandardButton.No

    monkeypatch.setattr(QMessageBox, "question", answer)
    catcher = Catcher()
    QDesktopServices.setUrlHandler("dummyapp", catcher, "got")
    try:
        site.html["/link"] = """<meta charset=utf-8><body style="margin:0">
            <a href="dummyapp:run<img>" style="display:block;height:300px">詳細</a>"""
        session = open_site(f"{SITE}/link")
        settle(1)
        target = session.view.focusProxy() or session.view
        QTest.mouseClick(target, Qt.MouseButton.LeftButton, pos=QPoint(60, 100))
        settle(1.5)
        assert len(asked) == 1 and "dummyapp:run%3Cimg" in asked[0], "phải hỏi người dùng"
        assert len(catcher.seen) == agree
    finally:
        QDesktopServices.unsetUrlHandler("dummyapp")
