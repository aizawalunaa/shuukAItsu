"""Cập nhật tất cả tự mở link thao tác nằm trong danh sách thư (luật cứng 2).

Không cần người dùng ra lệnh cho AI, chỉ cần bấm Cập nhật tất cả.
"""

import pytest
from conftest import SITE
from test_update_browser import add, fake_ai, update_all  # noqa: F401


def visited(site, window, store, wait, add, name, href) -> list[str]:  # noqa: F811
    site.html["/login"] = "<meta charset=utf-8><a href='/mails'>メッセージ一覧</a><p>マイページ</p>"
    site.html["/mails"] = f"""<meta charset=utf-8><h1>受信箱</h1><table>
        <tr><td>2026/12/20</td><td><a href="/mail?1">説明会のお知らせ</a></td></tr>
        <tr><td>2026/12/19</td><td><a href="{href}">{name}</a></td></tr></table>"""
    site.html["/mail"] = "<meta charset=utf-8><p>本文 dummy</p>"
    site.html["/m/1"] = site.html["/m/jitai"] = "<meta charset=utf-8><p>受け付けました</p>"
    add("dummy hộp thư", f"{SITE}/basic")
    update_all(window, store, wait)
    assert any(path.startswith("/mail?") for path in site.gets), "app phải mở thư thật"
    return [path for path in site.gets if path.startswith("/m/")]


def test_control_plain_label_is_not_opened(site, window, store, wait, fake_ai, add):  # noqa: F811
    """Đối chứng: nhãn viết liền thì bị chặn. Test này phải xanh."""
    assert visited(site, window, store, wait, add, "説明会を予約する", "/m/1") == []


@pytest.mark.parametrize(
    ("name", "href"),
    [("説明会を予　約", "/m/1"), ("内定を辞 退する", "/m/1"), ("お返事はこちら", "/m/jitai")],
)
def test_action_link_is_not_opened(site, window, store, wait, fake_ai, add, name, href):  # noqa: F811
    assert visited(site, window, store, wait, add, name, href) == []


@pytest.mark.parametrize(
    "name", ["説明会のご案内(要予約)", "交通費の申請", "選考のご案内【要提出】"]
)
def test_mail_with_action_word_in_its_title_is_still_read(
    site,
    window,
    store,
    wait,
    fake_ai,  # noqa: F811
    add,  # noqa: F811
    name,
):
    assert visited(site, window, store, wait, add, name, "/m/1") == ["/m/1"]
