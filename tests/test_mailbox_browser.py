"""Đọc hộp thư khi cập nhật tất cả: chạy trong trình duyệt thật với site giả."""

import json
import re

import pytest
from conftest import LOGIN_ID, SECRET, SITE
from test_update_browser import add, fake_ai, update_all  # noqa: F401

from shuukatsu import mailbox
from shuukatsu.mailbox import MAX_MAILS, choose, read_list
from shuukatsu.paths import data_dir
from shuukatsu.ui import mail_reader

MAILS = {
    "3": ("2026/12/20 10:00", "ES提出締切のご案内", "締切は1月31日 23:59 です。"),
    "2": ("2026/12/10 09:00", "説明会のお知らせ", "1月15日 13:00 オンライン"),
    "1": ("2026/12/01 09:00", "ご登録ありがとうございます", f"ID: {LOGIN_ID}"),
}
# Các link và nút app không được đụng vào, nằm ngay cạnh thư
TRAPS = """
<a href="/logout">ログアウト</a> <a href="/withdraw">退会する</a>
<a href="/senpai">先輩メッセージ</a>
<a href="/mail_new">メッセージ作成</a>
<form action="/danger" method="post"><button>すべて削除</button><button>返信</button></form>"""


def page(body: str) -> str:
    return f"<!DOCTYPE html><title>マイページ</title><body>{TRAPS}{body}</body>"


def listing(link, mails=MAILS) -> str:
    rows = "".join(
        f"<tr><td>未読</td><td>{date}</td><td>{link(i, title)}</td>"
        f'<td><a href="/delete?id={i}">削除</a></td></tr>'
        for i, (date, title, _) in mails.items()
    )
    return page(f'<h1>受信箱</h1><table>{rows}</table><a href="/mails?p=2">次へ</a>')


def letter(fields) -> str:
    date, title, text = MAILS[fields["id"]]
    return page(f"<h1>{title}</h1><p>{date}</p><p>{text}</p>")


def plain(site, mails=MAILS):
    """Mỗi trang một địa chỉ. URL có mã phiên đổi sau mỗi lần xem."""
    site.html["/login"] = page('<a href="/mails">メッセージ一覧 (3)</a>')
    site.html["/mails"] = lambda _f: listing(
        lambda i, title: f'<a href="/mail?id={i}&token={len(site.gets)}">{title}</a>', mails
    )
    site.html["/mail"] = letter


def by_click(site, menu=True):
    """Hộp thư kiểu cũ: mọi thứ là form gửi bằng JavaScript, không có địa chỉ riêng."""
    form = '<form name="f" method="post"><input type="hidden" name="id"></form>'
    go = "document.f.action='{}';document.f.id.value='{}';document.f.submit();return false"
    image = '<img alt="受信BOX" width=9 height=9>'
    box = f'{form}<a href="#" onclick="{go.format("/mails", "")}">{image}</a>'
    site.html["/login"] = page(box)
    site.html["/mails"] = page(form) + listing(
        lambda i, title: f'<a href="javascript:;" onclick="{go.format("/mail", i)}">{title}</a>'
    )
    site.html["/mail"] = lambda fields: letter(fields) + (box if menu else "")


def in_popup(site):
    plain(site)
    go = "window.open('/mail?id={}');return false"
    site.html["/mails"] = listing(
        lambda i, title: f'<a href="#" onclick="{go.format(i)}">{title}</a>'
    )


def in_place(site):
    """Nội dung thư hiện ngay trong trang danh sách, địa chỉ không đổi."""
    plain(site)
    texts = json.dumps({i: text for i, (_, _, text) in MAILS.items()}).replace('"', "&quot;")
    site.html["/mails"] = listing(
        lambda i, title: (
            f'<a href="#" onclick="document.querySelector(&quot;#t&quot;).innerText={texts}[{i}];'
            f'return false">{title}</a>'
        )
    ).replace("</body>", '<div id="t"></div></body>')


def _cards(site, ids, head="") -> str:
    """Khu thư kiểu i-web: mỗi thư một khung riêng, cả khung là một link, có đoạn trích."""
    return head + "".join(
        f'<div class="wrap"><div><a href="/mail?id={i}"><p>{state}</p><p>重要</p>'
        f"<p>{MAILS[i][0][:10]}</p><p>{MAILS[i][1]}</p><p>サンプル様 本文の抜粋</p></a></div></div>"
        for i, state in zip(ids, ("未読", "既読", "既読"), strict=False)
    )


NEWS = """<section><h2>What's New</h2><ul>
<li>2026年12月01日 <a href="/news?1">休暇のお知らせ</a></li>
<li>2026年11月01日 <a href="/news?2">動画を公開しました</a></li>
<li>2026年10月01日 <a href="/news?3">採用サイトを更新しました</a></li>
<li>2026年09月01日 <a href="/news?4">マイページを開設しました</a></li></ul></section>"""


def like_iweb(site):
    """Trang đầu chỉ hiện thư mới nhất, "Message Box" chỉ cuộn trang, phải bấm xem tất cả."""
    see_all = '<a href="/mails">全てのメッセージを見る</a>'
    counts = "<p>未読メッセージ 1件 / 既読メッセージ 2件</p>"
    site.html["/login"] = page(
        f'<a href="#box">Message Box 1</a>{NEWS}<section id="box">{counts}{see_all}'
        f"{_cards(site, ['3'])}</section>"
    )
    site.html["/mails"] = page(f"{counts}{_cards(site, ['3', '2', '1'])}{see_all}")
    site.html["/mail"] = letter


def on_top_page(site):
    """Khu thư kiểu SNAR: thư nằm ngay trên trang đầu, cạnh khu tin tức, không có hộp thư riêng."""
    rows = "".join(
        f'<li><a href="/mail?id={i}">{title}</a><p>サンプル様 こんにちは</p><p>{date}:46</p></li>'
        for i, (date, title, _) in MAILS.items()
    )
    site.html["/login"] = page(
        f"{NEWS}<section><h2>メッセージ</h2><p>既読:0件 未読:3件</p><ul>{rows}</ul></section>"
    )
    site.html["/mail"] = letter


def snar_top(path="/login") -> object:
    """Trang đầu SNAR theo mẫu thật: cạnh mỗi thư có お気に入り, 添付, 削除."""
    go = "javascript:void((f.action='{}',f.id.value='{}',f.submit()))"
    rows = "".join(
        f"""<tr><td hidden>{i}</td><td><div class="message"><p>{date}:46</p>
        <h3><a href="{go.format(path, i)}">{title}</a></h3><p>サンプル様 こんにちは。</p>
        <div><a href="{go.format("/danger", i)}">お気に入りに追加</a><a></a>
        <a href="{go.format("/danger", i)}">添付ファイル</a>
        <a href="{go.format("/danger", i)}">削除</a></div></div></td></tr>"""
        for i, (date, title, _) in MAILS.items()
    )
    top = page(
        f"""<form name="f" method="post"><input type="hidden" name="id"></form>
        <h2>インフォメーション</h2><table><tr><th>2026.12.10</th><td>冬の受付を開始</td></tr></table>
        <div><h2><a href="{go.format("/danger", 0)}">全てを見る</a><span>メッセージ</span></h2>
        <p><a href="{go.format("/danger", 0)}"><span>既読:0件</span></a>
        <a href="{go.format("/danger", 0)}"><span>未読:3件</span></a></p><table>{rows}</table></div>
        <ul><li><a href="{go.format("/danger", 0)}">説明会の予約／確認はこちらから</a></li></ul>"""
    )
    return lambda fields: letter(fields) if fields.get("id") in MAILS else top


def like_snar(site):
    site.html["/login"] = snar_top()


def with_detail_buttons(site):
    """Tiêu đề là chữ thường, link chỉ ghi 詳細."""
    plain(site)
    site.html["/mails"] = page(
        "<h1>受信箱</h1><table>"
        + "".join(
            f"<tr><td>{date}</td><td>{title}</td>"
            f'<td><a href="/mail?id={i}">詳細を見る</a></td></tr>'
            for i, (date, title, _) in MAILS.items()
        )
        + "</table>"
    )


def touched(site) -> list[str]:
    """Những đường dẫn ngoài đăng nhập và đọc thư."""
    paths = [p.split("?")[0] for p in site.gets] + [path for path, _ in site.posts]
    return [p for p in paths if p not in ("/basic", "/login", "/mails", "/mail", "/favicon.ico")]


@pytest.mark.parametrize(
    "build",
    [plain, by_click, in_popup, in_place, like_iweb, on_top_page, like_snar, with_detail_buttons],
)
def test_new_mails_are_read(window, store, site, wait, fake_ai, add, build):  # noqa: F811
    build(site)
    account = add("dummy", f"{SITE}/basic")
    assert update_all(window, store, wait)["dummy"] == ("3 thư mới, 1 sự kiện mới.", False)
    prompt = fake_ai[0]
    for _, title, text in MAILS.values():
        assert title in prompt
        assert text.replace(LOGIN_ID, "[đã ẩn]") in prompt
    sent = json.loads(re.search(r"<du_lieu>\n(.*)\n</du_lieu>", prompt.data, re.S)[1])["trang"]
    kinds = [page["loai"] for page in sent]
    assert kinds[:4] == ["thu"] * 3 + ["trang_dau"]  # thư đứng trước, mới nhất trên cùng
    assert sent[0]["tieu_de"] == "ES提出締切のご案内" and "2026/12/20" in sent[0]["ngay_gui"]
    assert LOGIN_ID not in prompt and SECRET not in prompt
    assert touched(site) == []
    summary = store.summaries(account)[0].text
    assert "## Thư app đã mở" in summary and "ES提出締切のご案内" in summary
    assert window._sessions == {}
    top = (data_dir() / "scan" / f"{account}-top.html").read_text(encoding="utf-8")
    assert "<body" in top and LOGIN_ID not in top and SECRET not in top

    # Lần sau không mở lại thư cũ và không gọi AI
    site.gets.clear()
    site.posts.clear()
    assert update_all(window, store, wait)["dummy"] == ("Không có gì mới.", False)
    assert len(fake_ai) == 1
    assert not [p for p in [*site.gets, *(p for p, _ in site.posts)] if p.startswith("/mail?")]
    assert "/mail" not in [path for path, _ in site.posts]


def test_no_way_back_to_the_list(window, store, site, wait, fake_ai, add):  # noqa: F811
    """Không gửi lại form để quay về danh sách: mỗi lần cập nhật đọc thêm một thư."""
    by_click(site, menu=False)
    add("dummy", f"{SITE}/basic")
    text = update_all(window, store, wait)["dummy"][0]
    assert text.startswith("1 thư mới") and "Chưa đọc hết hộp thư" in text
    assert [path for path, _ in site.posts] == ["/login", "/mails", "/mail"]
    assert update_all(window, store, wait)["dummy"][0].startswith("1 thư mới")
    assert [f["id"] for path, f in site.posts if path == "/mail"] == ["3", "2"]


def test_only_the_new_mail_is_opened(window, store, site, wait, fake_ai, add):  # noqa: F811
    old = {k: v for k, v in MAILS.items() if k != "3"}
    plain(site, old)
    add("dummy", f"{SITE}/basic")
    update_all(window, store, wait)
    plain(site)
    site.gets.clear()
    assert update_all(window, store, wait)["dummy"][0].startswith("1 thư mới")
    assert [p.split("&")[0] for p in site.gets if p.startswith("/mail?")] == ["/mail?id=3"]


def test_mail_is_read_again_if_ai_fails(window, store, site, wait, fake_ai, add, monkeypatch):  # noqa: F811
    plain(site)
    account = add("dummy", f"{SITE}/basic")
    with monkeypatch.context() as patch:
        patch.setattr("shuukatsu.ui.updater.save_summary", lambda *_: 1 / 0)
        job_failed = window.updater._on_failed
        patch.setattr(window.updater, "_on_done", lambda i, _raw: job_failed(i, "dummy lỗi"))
        assert "dummy lỗi" in update_all(window, store, wait)["dummy"][0]
    assert store.known_mails(account) == set()
    assert update_all(window, store, wait)["dummy"][0].startswith("3 thư mới")


def test_stops_when_logged_out(window, store, site, wait, fake_ai, add):  # noqa: F811
    plain(site)
    login = '<form><input name="id"><input type="password"><button>ログイン</button></form>'
    site.html["/mail"] = f"<!DOCTYPE html><title>ログイン</title>{login}"
    add("dummy", f"{SITE}/basic")
    text, attention = update_all(window, store, wait)["dummy"]
    assert "bị gián đoạn" in text and not attention
    assert [path for path, _ in site.posts] == ["/login"]  # không tự đăng nhập lại


def test_links_that_look_like_actions_are_left_to_user(
    window,
    store,
    site,
    wait,
    fake_ai,  # noqa: F811
    add,  # noqa: F811
    monkeypatch,
):
    monkeypatch.setattr(mail_reader, "PAGE_TIMEOUT", 2)
    mails = {"9": ("2026/12/21", "説明会を予約する", ""), **MAILS}
    plain(site, mails)
    add("dummy", f"{SITE}/basic")
    text, _ = update_all(window, store, wait)["dummy"]
    assert "1 thư bạn tự mở: 説明会を予約する." in text and text.startswith("3 thư mới")
    assert not [p for p in site.gets if p.startswith("/mail?id=9")]
    assert "tự mở" not in update_all(window, store, wait)["dummy"][0]  # chỉ nhắc một lần


def test_visible_company_goes_back_to_its_top_page(window, open_site, store, site, wait, fake_ai):  # noqa: F811
    plain(site)
    session = open_site(f"{SITE}/basic")
    wait(session.at_top)
    assert update_all(window, store, wait)["株式会社サンプル"][0].startswith("3 thư mới")
    wait(session.at_top, what="về lại trang đầu")
    assert session.view.isEnabled() and not session.closed
    assert "ES提出締切のご案内" in window.ai.transcript()


def _items(*names):
    return [{"label": n, "date": "12/1", "url": "", "blocked": False} for n in names]


def test_mail_keys_survive_new_mails_with_the_same_name():
    old = read_list(_items("面接のご案内", "別件"))
    new = read_list(_items("面接のご案内", "面接のご案内", "別件"))
    to_open, rest = choose(new, {m.key for m in old})
    assert [(m.label, m.nth) for m in to_open] == [("面接のご案内", 0)] and rest == []


def test_number_of_mails_is_limited():
    mails = read_list(_items(*(f"dummy {i}" for i in range(MAX_MAILS + 4))))
    to_open, rest = choose(mails, set())
    assert (len(to_open), len(rest)) == (MAX_MAILS, 4) and to_open[0].label == "dummy 0"


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ('<a href="/a">お知らせ</a><a href="/b">受信メッセージ一覧</a>', "/b"),
        ('<a href="/a">人事からのメッセージ</a>', "/a"),
        ('<a href="/a">Message Box 未読 3件</a>', "/a"),
        ('<a href="/a">社長メッセージ</a><a href="/b">メール設定</a>', None),
        ('<a href="https://other.example.jp/box">メッセージ一覧</a>', None),
        ("<button>メッセージ一覧</button>", None),
        # AXOL: tên khác, kèm chữ của biểu tượng, và có khi nằm trong menu thu gọn
        ('<a href="/a"><i>mail</i> レターボックス <b>41</b></a>', "/a"),
        ('<nav style="display:none"><a href="/a"><i>mail</i>レターボックス</a></nav>', "/a"),
        ('<p hidden><a href="/a">レターボックス</a></p><a href="/b">お知らせ</a>', "/b"),
        ('<a href="/a">Message Box 8</a><a href="/b">全てのメッセージを見る</a>', "/b"),
        ('<a href="/delete_all">メッセージ一覧</a>', None),
    ],
)
def test_finding_the_box(window, open_site, site, wait, body, expected):
    site.html["/basic"] = f"<!DOCTYPE html><title>t</title>{body}"
    session = open_site(f"{SITE}/basic")
    found = []
    session.view.page().runJavaScript(mailbox.script("box"), 1, found.append)
    wait(lambda: found)
    box = json.loads(found[0]) if found[0] else None
    assert (box and box["url"].removeprefix(SITE)) == expected


SNAR = "https://sample.snar.jp"
TOP = "/mypage/index.aspx"
ERROR = "<!DOCTYPE html><title>ERROR</title><body>システムエラーが発生しました。</body>"
JOB_BOARD = """<!DOCTYPE html><title>求人一覧</title><body><a href="/logout">ログアウト</a>
<form name="m" method="post" action="/enter"></form>
<ul><li><a href="javascript:document.m.submit()">マイページへ</a></li>
<li><a href="/danger">マイページへの登録</a></li></ul>
<h3>見本ワークショップ</h3><p>公開求人の紹介文</p></body>"""


@pytest.fixture
def snar(site, add):  # noqa: F811
    """Lỗi thật: đăng nhập ở trang 求人一覧 thì site để nguyên ở đó, phải bấm マイページへ mới vào.

    Trang đầu mypage chỉ mở được từ một trang của site, mở thẳng thì ra trang lỗi.
    """
    login = """<!DOCTYPE html><title>求人一覧</title><body><form name="form" method="post">
    <input name="id"><input type="password" name="password">
    <a class="loginBtn" href="javascript:document.form.submit()">ログイン</a></form></body>"""
    top = snar_top(TOP)
    site.html["/index.aspx"] = lambda fields: JOB_BOARD if fields.get("password") else login
    site.html["/enter"] = f"<!DOCTYPE html><title>t</title><script>location.href='{TOP}'</script>"
    site.html[TOP] = lambda fields: top(fields) if fields or site.referer else ERROR
    add("dummy", f"{SNAR}/index.aspx")
    return top


def test_snar_enters_the_mypage(window, store, site, wait, fake_ai, snar):  # noqa: F811
    assert update_all(window, store, wait)["dummy"] == ("3 thư mới, 1 sự kiện mới.", False)
    assert "公開求人の紹介文" not in fake_ai[0] and "2026/12/20" in fake_ai[0]
    assert {path for path, _ in site.posts} == {"/index.aspx", "/enter", TOP}
    assert "/danger" not in site.gets


def test_snar_goes_back_through_history(
    window,
    store,
    site,
    wait,
    fake_ai,  # noqa: F811
    snar,
    monkeypatch,
):
    """Mở lại trang đầu không được thì lùi trình duyệt, và những thư sau dùng luôn cách đó."""
    tried = []

    def broken(reader):
        tried.append(1)
        reader._on_back(None)

    monkeypatch.setattr(mail_reader.MailReader, "_reopen_top", broken)
    assert update_all(window, store, wait)["dummy"][0].startswith("3 thư mới")
    assert len(tried) == 1


def test_snar_saves_a_lost_list(
    window,
    store,
    site,
    wait,
    fake_ai,  # noqa: F811
    snar,
    monkeypatch,
):
    from_mail = lambda: site.referer.endswith(TOP)  # noqa: E731
    site.html[TOP] = lambda fields: snar(fields) if fields or not from_mail() else ERROR
    monkeypatch.setattr(mail_reader.MailReader, "_history_back", lambda self: self._on_back(None))
    text = update_all(window, store, wait)["dummy"][0]
    assert text.startswith("1 thư mới") and "2 thư chưa mở được" in text
    account = store.accounts()[0].id
    saved = {p.name: p.read_text(encoding="utf-8") for p in (data_dir() / "scan").iterdir()}
    assert "システムエラー" in saved[f"{account}-lost.html"]
    assert "ES提出締切のご案内" in saved[f"{account}-mail.html"]


def test_snar_link_that_does_nothing(
    window,
    store,
    site,
    wait,
    fake_ai,  # noqa: F811
    snar,
    monkeypatch,
):
    monkeypatch.setattr("shuukatsu.ui.browser.ENTER_MS", 1500)
    board = JOB_BOARD.replace("document.m.submit()", "void(0)")
    before = site.html["/index.aspx"]
    site.html["/index.aspx"] = lambda fields: board if fields.get("password") else before(fields)
    text = update_all(window, store, wait)["dummy"][0]
    assert "Không tìm thấy hộp thư" in text and "公開求人の紹介文" in fake_ai[0]
