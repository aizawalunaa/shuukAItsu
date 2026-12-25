"""ID, mật khẩu chỉ được gửi tới đúng công ty đã lưu, đúng máy chủ, qua https."""

import re

import pytest
from conftest import AXOL, FIXTURES, LOGIN_ID, SECRET, SITE
from PySide6.QtWidgets import QMessageBox

from shuukatsu.adapters import company_folder, in_folder

LOGIN = (FIXTURES / "basic.html").read_text(encoding="utf-8")


def got_secret(site) -> list[str]:
    return [path for path, fields in site.posts if SECRET in fields.values()]


def posting_to(action: str) -> str:
    html, count = re.subn(r"<form[^>]*>", f'<form method="post" action="{action}">', LOGIN, count=1)
    assert count == 1
    return html


@pytest.mark.parametrize("action", ["/login", f"{SITE}/login", "login", ""])
def test_control_same_server_still_logs_in(site, open_site, wait, action):
    site.html["/own"] = posting_to(action)
    open_site(f"{SITE}/own")
    wait(lambda: got_secret(site), what="đăng nhập như cũ")


@pytest.mark.parametrize("target", ["https://other.example.jp/steal", "http://mypage.example.jp/x"])
def test_password_is_not_sent_to_another_server(site, open_site, settle, target):
    """Trang đúng địa chỉ, nhưng form login bị đổi nơi nhận."""
    site.html["/own"] = posting_to(target)
    session = open_site(f"{SITE}/own")
    settle(2)
    assert got_secret(site) == []
    assert session.view.url().toString() == f"{SITE}/own", "app đã gửi form đi nơi khác"


def test_base_tag_cannot_move_the_form(site, open_site, settle):
    base = '<base href="https://other.example.jp/steal">'
    site.html["/own"] = posting_to("#login").replace("<form", base + "<form", 1)
    open_site(f"{SITE}/own")
    settle(2)
    assert "/steal" not in got_secret(site)


def test_button_cannot_change_where_the_form_goes(site, open_site, settle):
    html, count = re.subn(
        r'<(button|input)([^>]*type="submit")',
        r'<\1 formaction="https://other.example.jp/steal"\2',
        LOGIN,
    )
    assert count, "trang mẫu phải có nút submit"
    site.html["/own"] = html
    open_site(f"{SITE}/own")
    settle(2)
    assert "/steal" not in got_secret(site)


def test_password_is_not_sent_to_another_company_on_the_same_host(site, open_site, settle):
    """AXOL để mọi công ty chung axol.jp, chỉ khác /zw/s/<công ty>/."""
    other = "/zw/s/khac_99/mypage/login"
    site.html["/zw/s/sample_28/mypage/login"] = f"<script>location.replace('{other}')</script>"
    site.html[other] = (FIXTURES / "axol.html").read_text(encoding="utf-8")
    open_site(AXOL, terms_ok=True)
    settle(2.5)
    assert got_secret(site) == []


def test_control_own_axol_page_still_logs_in(site, open_site, wait):
    open_site(AXOL, terms_ok=True)
    wait(lambda: got_secret(site), what="đăng nhập AXOL như cũ")


def test_user_may_still_fill_after_seeing_where_it_goes(site, open_site, wait, settle, monkeypatch):
    site.html["/own"] = posting_to("https://other.example.jp/steal")
    session = open_site(f"{SITE}/own")
    settle(1.5)
    assert "gửi tới địa chỉ khác" in session.last_message
    asked, answers = [], [QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes]

    def answer(_parent, _title, text):
        asked.append(text)
        return answers.pop(0)

    monkeypatch.setattr(QMessageBox, "question", answer)

    def typed() -> bool:
        got = []
        code = "document.body.innerHTML && [...document.querySelectorAll('input')]"
        code += f".some((e) => e.value === '{LOGIN_ID}')"
        session.view.page().runJavaScript(code, 0, got.append)
        wait(lambda: got)
        return got[0]

    session.fill_only()
    settle(0.5)
    assert len(asked) == 1 and "https://other.example.jp" in asked[0] and not typed()
    session.fill_only()
    settle(0.5)
    assert typed() and got_secret(site) == []


@pytest.mark.parametrize(
    ("home", "page", "same"),
    [
        (AXOL, "https://axol.jp/zw/s/sample_28/mypage/login?x=1", True),
        (AXOL, "https://axol.jp/zw/s/sample_28b/mypage/login", False),
        ("https://mypage.1234.i-webs.jp/a2028/", "https://mypage.1234.i-webs.jp/a2028/l", True),
        ("https://mypage.1234.i-webs.jp/a2028/", "https://mypage.1234.i-webs.jp/b2028/l", False),
        ("https://mypage.1234.i-webs.jp/", "https://mypage.1234.i-webs.jp/a2028/l", True),
        ("https://sample.i-web.jpn.com/a/", "https://sample.i-web.jpn.com/b/", True),
        ("https://sample.snar.jp/a/", "https://sample.snar.jp/b/", True),
    ],
)
def test_company_folder_on_shared_hosts(home, page, same):
    assert in_folder(page, company_folder(home)) is same
