"""Mật khẩu, mã xác minh ghi bằng tiếng Nhật trong thư được gửi cho AI (luật cứng 4).

Mọi giá trị đều là giả.
"""

import time

import pytest
from conftest import SITE
from test_update_browser import add, fake_ai, update_all  # noqa: F401

from shuukatsu.redact import redact

SECRET_IN_MAIL = "dummyPw7788"


def test_control_latin_label_is_hidden():
    """Đối chứng: nhãn chữ Latin thì đã được che. Test này phải xanh."""
    assert SECRET_IN_MAIL not in redact(f"password: {SECRET_IN_MAIL}", [])


@pytest.mark.parametrize(
    "line",
    [
        "初期パスワード：{}",
        "パスワード: {}",
        "仮パスワードは {} です",
        "PW：{}",
        "ID/PW：dummy-id/{}",
        '{{"token":"{}"}}',
        "https://mypage.example.jp/reset/{}",
        "HTTPS://mypage.example.jp/a?k={}",
        "mypage.example.jp/a?k={}",
        "パスワード（初回のみ）：{}",
        "パスワード\n{}",
        "パスワードは「{}」です",
        "PASS {}",
        "ID：{}",
        "Password is {}",
        "ﾊﾟｽﾜｰﾄﾞ：{}",
        "パスワード：{}\n日時：12月25日",
        "PW：{} 名前：dummy",
    ],
)
def test_password_after_label_is_hidden(line):
    assert SECRET_IN_MAIL not in redact(line.format(SECRET_IN_MAIL), [])


@pytest.mark.parametrize(
    "line",
    [
        "認証コード：482913",
        "ワンタイムパスワード：482913",
        "暗証番号：482913",
        "認証コード\n482913",
        "確認コードは 482913 です",
        "ログインコード：４８２９１３",
        "認証コード：482913 日時：12月25日",
    ],
)
def test_one_time_code_is_hidden(line):
    text = redact(line, [])
    assert "482913" not in text and "４８２９１３" not in text


@pytest.mark.parametrize("gap", ["\u200b", "\n", "\u00ad", " "])
def test_known_id_with_something_inside_is_hidden(gap):
    assert "7788" not in redact(f"ID dummy-id{gap}7788", ["dummy-id7788"])


def test_long_code_in_a_path_is_hidden():
    code = "dummyA1b2C3d4E5f6G7h8I9j0"
    assert redact(f"https://mypage.example.jp/m/{code}/top", []) == (
        "https://mypage.example.jp/m/[đã ẩn]/top"
    )


@pytest.mark.parametrize(
    "line",
    [
        "パスワードの変更は1月31日まで",
        "パスワードは2026/12/31まで有効です",
        "パスワードは8-16文字の半角英数字で入力してください",
        "パスワード：10-16文字",
        "パスワード：半角英数字8文字以上",
        "パスワードをお忘れの方はこちら",
        "パスワード 2028卒の方へ",
        "認証コードは30分以内に入力してください",
        "ミーティングID：123 4567 8901",
        "ES提出締切：2026/12/31 23:59",
        "https://axol.jp/zw/s/sample_28/mypage/login",
        "https://mypage.example.jp/sample2028/message/12345678",
        "会場は東京本社 https://www.example.jp/company/access",
    ],
)
def test_useful_text_is_kept(line):
    assert redact(line, []) == line


def test_update_all_does_not_send_password_to_ai(site, window, store, wait, fake_ai, add):  # noqa: F811
    """Cả đường đi thật: thư báo mật khẩu Webテスト, người dùng chỉ bấm Cập nhật tất cả."""
    site.html["/login"] = "<meta charset=utf-8><a href='/mails'>メッセージ一覧</a><p>マイページ</p>"
    site.html["/mails"] = """<meta charset=utf-8><h1>受信箱</h1><table>
        <tr><td>2026/12/20</td><td><a href="/mail?1">Webテストのご案内</a></td></tr></table>"""
    site.html["/mail"] = f"""<meta charset=utf-8><h1>Webテストのご案内</h1>
        <p>初期パスワード：{SECRET_IN_MAIL}</p>"""
    add("dummy hộp thư", f"{SITE}/basic")
    update_all(window, store, wait)
    assert fake_ai and "初期パスワード" in fake_ai[0], "thư phải có trong câu gửi AI"
    assert SECRET_IN_MAIL not in fake_ai[0]


@pytest.mark.parametrize(
    "piece", ["a", "a.", "a-", "token-", "PW ", "パスワード(", "パスワード ", "PW：["]
)
def test_strange_page_does_not_freeze_the_app(piece):
    start = time.perf_counter()
    redact(piece * (30000 // len(piece)), ["dummy-id7788"])
    assert time.perf_counter() - start < 2
